"""HTTP routes for Common Time."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.db import Database
from app.repo import (
    FormError,
    SlotRejected,
    create_event,
    get_event,
    get_participant,
    join_event,
    overlap,
    set_slots,
    update_timezone,
    validate_event_fields,
)
from app.security import COOKIE_NAME, dump_session, load_session
from app.settings import Settings
from app.slots import HOUR_ZONES, parse_iso_date, timezone_label, valid_timezone

ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(ROOT / "templates"))


class SlotBody(BaseModel):
    slots: list[str]
    selected: bool


def timezone_choices(selected: str | None = None) -> list[dict[str, str]]:
    """One fixed offset per hour, from UTC-12 through UTC+14."""
    choices = [{"value": value, "label": timezone_label(value)} for value, _city in HOUR_ZONES]
    chosen = (selected or "").strip()
    if chosen and chosen not in {item["value"] for item in choices} and valid_timezone(chosen):
        choices.append({"value": chosen, "label": timezone_label(chosen)})
    return choices


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database.open(settings)
    database.apply_schema()

    app = FastAPI(title="Common Time")
    app.state.settings = settings
    app.state.db = database
    app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")

    @app.get("/")
    def home(request: Request):
        return templates.TemplateResponse(request, "index.html", _form_context())

    @app.post("/events")
    def post_event(request: Request, title: str = Form("")):
        try:
            fields = validate_event_fields(title)
        except FormError as exc:
            context = _form_context()
            context["errors"] = exc.errors
            context["values"] = {"title": title}
            return templates.TemplateResponse(request, "index.html", context, status_code=400)
        event = create_event(database, fields)
        return RedirectResponse(f"/e/{event['id']}", status_code=303)

    @app.get("/e/{event_id}")
    def event_page(request: Request, event_id: str):
        event = get_event(database, event_id)
        if event is None:
            return templates.TemplateResponse(
                request,
                "not_found.html",
                {"title": "Event not found"},
                status_code=404,
            )
        return _event_response(request, event)

    @app.post("/e/{event_id}/join")
    def post_join(
        request: Request,
        event_id: str,
        username: str = Form(""),
        password: str = Form(""),
        timezone_name: str = Form(""),
        view: str = Form("week"),
        cursor: str = Form(""),
    ):
        event = get_event(database, event_id)
        if event is None:
            return templates.TemplateResponse(
                request,
                "not_found.html",
                {"title": "Event not found"},
                status_code=404,
            )
        try:
            participant = join_event(database, event_id, username, timezone_name, password)
        except FormError as exc:
            return _event_response(
                request,
                event,
                errors=exc.errors,
                status_code=400,
                join_values={"username": username, "timezone_name": timezone_name, "view": view, "cursor": cursor},
            )
        response = RedirectResponse(_event_path(event, view, cursor), status_code=303)
        _set_cookie(response, settings, participant["id"], event_id)
        return response

    @app.post("/e/{event_id}/timezone")
    def post_timezone(
        request: Request,
        event_id: str,
        timezone_name: str = Form(""),
        view: str = Form("week"),
        cursor: str = Form(""),
    ):
        event = get_event(database, event_id)
        if event is None:
            return templates.TemplateResponse(
                request,
                "not_found.html",
                {"title": "Event not found"},
                status_code=404,
            )
        participant = _participant_for(request, event_id)
        if participant is None:
            return _event_response(
                request,
                event,
                errors=["Join with your name before changing timezone."],
                status_code=401,
            )
        try:
            update_timezone(database, participant["id"], timezone_name)
        except FormError as exc:
            return _event_response(request, event, errors=exc.errors, status_code=400)
        response = RedirectResponse(_event_path(event, view, cursor), status_code=303)
        _set_cookie(response, settings, participant["id"], event_id)
        return response

    @app.get("/e/{event_id}/slots")
    def get_slots(request: Request, event_id: str, start: str, end: str):
        event = get_event(database, event_id)
        if event is None:
            return JSONResponse({"detail": "Event not found"}, status_code=404)
        participant = _participant_for(request, event_id)
        try:
            payload = overlap(
                database,
                event,
                start,
                end,
                participant["id"] if participant else None,
            )
        except SlotRejected as exc:
            return JSONResponse({"detail": exc.message}, status_code=400)
        return payload

    @app.put("/e/{event_id}/slots")
    def put_slots(request: Request, event_id: str, body: SlotBody):
        event = get_event(database, event_id)
        if event is None:
            return JSONResponse({"detail": "Event not found"}, status_code=404)
        participant = _participant_for(request, event_id)
        if participant is None:
            return JSONResponse({"detail": "Join with your name before selecting times."}, status_code=401)
        try:
            set_slots(database, event, participant["id"], body.slots, body.selected)
        except SlotRejected as exc:
            return JSONResponse({"detail": exc.message}, status_code=400)
        return {"ok": True}

    return app


def _form_context() -> dict:
    return {"errors": [], "values": {"title": ""}}


def _event_path(event: dict, view: str, cursor: str) -> str:
    if view not in {"day", "week", "month", "year"}:
        view = "month"
    parsed = parse_iso_date(cursor) or date.today()
    return f"/e/{event['id']}?view={view}&date={parsed.isoformat()}"


def _participant_for(request: Request, event_id: str) -> dict | None:
    loaded = load_session(request.app.state.settings.session_secret, request.cookies.get(COOKIE_NAME))
    if loaded is None:
        return None
    participant_id, cookie_event = loaded
    if cookie_event != event_id:
        return None
    participant = get_participant(request.app.state.db, participant_id)
    if participant is None or participant["event_id"] != event_id:
        return None
    return participant


def _set_cookie(response: RedirectResponse, settings: Settings, participant_id: str, event_id: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        dump_session(settings.session_secret, participant_id, event_id),
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 400,
        path="/",
    )


def _event_response(
    request: Request,
    event: dict,
    errors: list[str] | None = None,
    status_code: int = 200,
    join_values: dict | None = None,
) -> object:
    participant = _participant_for(request, event["id"])
    count_row = request.app.state.db.query_one(
        "SELECT COUNT(*) AS n FROM participants WHERE event_id = ?",
        (event["id"],),
    )
    share_url = f"{str(request.base_url).rstrip('/')}/e/{event['id']}"
    zone = participant["timezone"] if participant else None
    boot = {
        "id": event["id"],
        "viewerTimezone": zone,
        "viewerTimezoneLabel": timezone_label(zone) if zone else None,
        "joined": participant is not None,
        "username": participant["username"] if participant else None,
    }
    return templates.TemplateResponse(
        request,
        "event.html",
        {
            "event": event,
            "today": date.today().isoformat(),
            "share_url": share_url,
            "participant": participant,
            "participant_count": int(count_row["n"]) if count_row else 0,
            "errors": errors or [],
            "timezones": timezone_choices(
                participant["timezone"] if participant else (join_values or {}).get("timezone_name", "")
            ),
            "boot": boot,
            "join_values": join_values
            or {
                "username": "",
                "timezone_name": participant["timezone"] if participant else "",
                "view": "month",
                "cursor": "",
            },
        },
        status_code=status_code,
    )


app = create_app()
