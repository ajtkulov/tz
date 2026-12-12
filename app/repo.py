"""Event, participant, and selection queries."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from app.db import Database
from app.security import hash_password, password_matches
from app.slots import (
    half_hour_stamps,
    is_half_hour,
    parse_utc_stamp,
    valid_timezone,
)


class FormError(Exception):
    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("; ".join(errors))


class SlotRejected(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_event_fields(title: str) -> dict:
    errors: list[str] = []
    clean_title = (title or "").strip()
    if not clean_title:
        errors.append("A title is required.")
    elif len(clean_title) > 120:
        errors.append("The title must be 120 characters or fewer.")
    if errors:
        raise FormError(errors)
    return {"title": clean_title}


def create_event(db: Database, fields: dict) -> dict:
    event_id = secrets.token_urlsafe(12)
    created_at = _now()
    db.execute(
        "INSERT INTO events (id, title, created_at) VALUES (?, ?, ?)",
        (event_id, fields["title"], created_at),
    )
    event = get_event(db, event_id)
    assert event is not None
    return event


def get_event(db: Database, event_id: str) -> dict | None:
    return db.query_one("SELECT * FROM events WHERE id = ?", (event_id,))


def get_participant(db: Database, participant_id: str) -> dict | None:
    return db.query_one("SELECT * FROM participants WHERE id = ?", (participant_id,))


def get_participant_by_name(db: Database, event_id: str, username: str) -> dict | None:
    return db.query_one(
        "SELECT * FROM participants WHERE event_id = ? AND username_key = ?",
        (event_id, username.strip().casefold()),
    )


def validate_identity(username: str, timezone_name: str, password: str = "") -> dict:
    errors: list[str] = []
    clean_name = (username or "").strip()
    if not clean_name:
        errors.append("A username is required.")
    elif len(clean_name) > 40:
        errors.append("Usernames must be 40 characters or fewer.")
    zone = (timezone_name or "").strip()
    if not valid_timezone(zone):
        errors.append("Choose a valid IANA timezone.")
    clean_password = (password or "").strip()
    if len(clean_password) > 200:
        errors.append("Passwords must be 200 characters or fewer.")
    if errors:
        raise FormError(errors)
    return {"username": clean_name, "timezone": zone, "password": clean_password}


def join_event(db: Database, event_id: str, username: str, timezone_name: str, password: str) -> dict:
    """Create or resume a participant. A wrong password changes nothing."""
    fields = validate_identity(username, timezone_name, password)
    existing = get_participant_by_name(db, event_id, fields["username"])
    if existing is None:
        participant_id = secrets.token_urlsafe(12)
        password_hash = hash_password(fields["password"]) if fields["password"] else None
        try:
            with db.transaction() as conn:
                conn.execute(
                    """
                    INSERT INTO participants (
                        id, event_id, username, username_key, password_hash, timezone, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        participant_id,
                        event_id,
                        fields["username"],
                        fields["username"].casefold(),
                        password_hash,
                        fields["timezone"],
                        _now(),
                    ),
                )
        except Exception:
            existing = get_participant_by_name(db, event_id, fields["username"])
            if existing is None:
                raise
        else:
            created = get_participant(db, participant_id)
            assert created is not None
            return created

    if existing["password_hash"]:
        if not fields["password"] or not password_matches(existing["password_hash"], fields["password"]):
            raise FormError(["That password does not match this name."])
        return _retarget_timezone(db, existing, fields["timezone"])

    return _retarget_timezone(db, existing, fields["timezone"])


def _retarget_timezone(db: Database, participant: dict, timezone_name: str) -> dict:
    if participant["timezone"] == timezone_name:
        return participant
    db.execute(
        "UPDATE participants SET timezone = ? WHERE id = ?",
        (timezone_name, participant["id"]),
    )
    refreshed = get_participant(db, participant["id"])
    assert refreshed is not None
    return refreshed


def update_timezone(db: Database, participant_id: str, timezone_name: str) -> dict:
    zone = (timezone_name or "").strip()
    if not valid_timezone(zone):
        raise FormError(["Choose a valid IANA timezone."])
    before = db.query(
        "SELECT slot_start_utc FROM selections WHERE participant_id = ? ORDER BY slot_start_utc",
        (participant_id,),
    )
    db.execute(
        "UPDATE participants SET timezone = ? WHERE id = ?",
        (zone, participant_id),
    )
    after = db.query(
        "SELECT slot_start_utc FROM selections WHERE participant_id = ? ORDER BY slot_start_utc",
        (participant_id,),
    )
    if before != after:
        raise RuntimeError("Timezone update changed selections")
    participant = get_participant(db, participant_id)
    assert participant is not None
    return participant


def set_slots(db: Database, event: dict, participant_id: str, slots: list[str], selected: bool) -> None:
    del event
    unique: list[str] = []
    seen: set[str] = set()
    for slot in slots:
        if not is_half_hour(slot):
            raise SlotRejected("Times must be real 30-minute slots.")
        if slot not in seen:
            seen.add(slot)
            unique.append(slot)
    if not unique:
        return
    with db.transaction() as conn:
        for slot in unique:
            if selected:
                conn.execute(
                    "INSERT OR IGNORE INTO selections (participant_id, slot_start_utc) VALUES (?, ?)",
                    (participant_id, slot),
                )
            else:
                conn.execute(
                    "DELETE FROM selections WHERE participant_id = ? AND slot_start_utc = ?",
                    (participant_id, slot),
                )


def overlap(db: Database, event: dict, start: str, end: str, participant_id: str | None) -> dict:
    if parse_utc_stamp(start) is None or parse_utc_stamp(end) is None or start >= end:
        raise SlotRejected("The time range is invalid.")
    legal = half_hour_stamps(start, end)
    if len(legal) > 48 * 70:
        raise SlotRejected("Ask for a shorter stretch of the calendar.")
    rows = db.query(
        """
        SELECT s.slot_start_utc, p.username
        FROM selections s
        JOIN participants p ON p.id = s.participant_id
        WHERE p.event_id = ? AND s.slot_start_utc >= ? AND s.slot_start_utc < ?
        ORDER BY p.username
        """,
        (event["id"], start, end),
    )
    names_by_slot: dict[str, list[str]] = {}
    for row in rows:
        names_by_slot.setdefault(row["slot_start_utc"], []).append(row["username"])
    slots = []
    for stamp in legal:
        names = names_by_slot.get(stamp, [])
        slots.append(
            {
                "slot_start_utc": stamp,
                "count": len(names),
                "usernames": names,
            }
        )
    participant_count = db.query_one(
        "SELECT COUNT(*) AS n FROM participants WHERE event_id = ?",
        (event["id"],),
    )
    me: list[str] = []
    if participant_id:
        mine = db.query(
            """
            SELECT slot_start_utc FROM selections
            WHERE participant_id = ? AND slot_start_utc >= ? AND slot_start_utc < ?
            ORDER BY slot_start_utc
            """,
            (participant_id, start, end),
        )
        me = [row["slot_start_utc"] for row in mine]
    return {
        "participant_count": int(participant_count["n"]) if participant_count else 0,
        "me": me,
        "slots": slots,
    }
