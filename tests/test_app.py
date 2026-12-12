"""Behavior tests against a local libSQL file."""

import libsql
import pytest
from fastapi.testclient import TestClient

from app.db import Database
from app.main import create_app
from app.settings import Settings
from app.slots import half_hour_stamps


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        session_secret="test-secret",
        turso_database_url=None,
        turso_auth_token=None,
        database_path=str(tmp_path / "test.db"),
    )
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client


def _event_count(client: TestClient) -> int:
    return client.app.state.db.query_one("SELECT COUNT(*) AS n FROM events")["n"]


def _create(client: TestClient, **overrides) -> str:
    payload = {"title": "Planning"}
    payload.update(overrides)
    response = client.post("/events", data=payload, follow_redirects=False)
    assert response.status_code == 303, response.text
    return response.headers["location"].rsplit("/", 1)[-1]


def _join(client: TestClient, event_id: str, username: str, timezone_name: str = "UTC", password: str = ""):
    return client.post(
        f"/e/{event_id}/join",
        data={"username": username, "password": password, "timezone_name": timezone_name},
        follow_redirects=False,
    )


def _slots(client: TestClient, event_id: str):
    response = client.get(
        f"/e/{event_id}/slots",
        params={"start": "2026-04-06T00:00:00Z", "end": "2026-04-07T00:00:00Z"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_invalid_event_is_rejected_without_a_row(client: TestClient):
    before = _event_count(client)
    for title in ("   ", "x" * 121):
        response = client.post("/events", data={"title": title})
        assert response.status_code == 400
        assert _event_count(client) == before


def test_create_event_asks_only_for_a_name(client: TestClient):
    page = client.get("/")
    assert page.status_code == 200
    assert "Event name" in page.text
    assert "First day" not in page.text
    assert "Timezone for those hours" not in page.text
    response = client.post("/events", data={"title": "  Offsite  "}, follow_redirects=False)
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith("/e/")
    page = client.get(location)
    assert page.status_code == 200
    assert "Offsite" in page.text
    assert "Share this link" in page.text
    assert f"http://testserver{location}" in page.text
    missing = client.get("/e/does-not-exist")
    assert missing.status_code == 404
    assert "not found" in missing.text.lower()


def test_any_half_hour_can_be_selected(client: TestClient):
    event_id = _create(client)
    _join(client, event_id, "Ada", "UTC")
    far = "2031-08-15T23:30:00Z"
    early = "2019-01-01T00:00:00Z"
    saved = client.put(f"/e/{event_id}/slots", json={"slots": [far, early], "selected": True})
    assert saved.status_code == 200
    payload = client.get(
        f"/e/{event_id}/slots",
        params={"start": "2031-08-15T00:00:00Z", "end": "2031-08-16T00:00:00Z"},
    ).json()
    assert far in payload["me"]
    assert len(payload["slots"]) == 48


def test_join_requires_username_and_timezone_and_is_case_insensitive(client: TestClient):
    event_id = _create(client)
    blank = _join(client, event_id, "   ", "UTC")
    assert blank.status_code == 400
    assert "username" in blank.text.lower()
    bad_zone = _join(client, event_id, "Ada", "Mars/Olympus")
    assert bad_zone.status_code == 400
    assert client.app.state.db.query_one("SELECT COUNT(*) AS n FROM participants")["n"] == 0

    created = _join(client, event_id, " Ada ", "America/New_York")
    assert created.status_code == 303
    cookie = created.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    again = _join(client, event_id, "ada", "America/New_York")
    assert again.status_code == 303
    assert client.app.state.db.query_one("SELECT COUNT(*) AS n FROM participants")["n"] == 1


def test_password_locks_edits_and_blank_password_resumes(client: TestClient):
    event_id = _create(client)
    locked = TestClient(client.app)
    open_name = TestClient(client.app)

    assert _join(locked, event_id, "Ada", "UTC", "secret").status_code == 303
    stored = client.app.state.db.query_one("SELECT password_hash FROM participants WHERE username = 'Ada'")
    assert stored["password_hash"]
    assert stored["password_hash"] != "secret"
    assert "argon2id" in stored["password_hash"]

    slots = _slots(locked, event_id)
    target = slots["slots"][0]["slot_start_utc"]
    saved = locked.put(f"/e/{event_id}/slots", json={"slots": [target], "selected": True})
    assert saved.status_code == 200

    locked.cookies.clear()
    wrong = _join(locked, event_id, "Ada", "Asia/Tokyo", "nope")
    assert wrong.status_code == 400
    row = client.app.state.db.query_one("SELECT timezone FROM participants WHERE username = 'Ada'")
    assert row["timezone"] == "UTC"
    assert _slots(client, event_id)["slots"][0]["count"] == 1
    denied = locked.put(f"/e/{event_id}/slots", json={"slots": [target], "selected": False})
    assert denied.status_code == 401
    assert _slots(client, event_id)["slots"][0]["count"] == 1

    assert _join(open_name, event_id, "Bea", "UTC").status_code == 303
    open_name.cookies.clear()
    resumed = _join(open_name, event_id, "Bea", "Asia/Tokyo")
    assert resumed.status_code == 303
    assert client.app.state.db.query_one("SELECT COUNT(*) AS n FROM participants WHERE username_key = 'bea'")["n"] == 1
    assert client.app.state.db.query_one("SELECT timezone FROM participants WHERE username = 'Bea'")["timezone"] == "Asia/Tokyo"


def test_timezone_change_keeps_the_same_instants(client: TestClient):
    event_id = _create(client)
    _join(client, event_id, "Ada", "America/New_York")
    target = _slots(client, event_id)["slots"][0]["slot_start_utc"]
    assert client.put(f"/e/{event_id}/slots", json={"slots": [target], "selected": True}).status_code == 200
    changed = client.post(
        f"/e/{event_id}/timezone",
        data={"timezone_name": "Asia/Tokyo"},
        follow_redirects=False,
    )
    assert changed.status_code == 303
    payload = _slots(client, event_id)
    assert target in payload["me"]
    matched = next(slot for slot in payload["slots"] if slot["slot_start_utc"] == target)
    assert matched["count"] == 1
    assert matched["usernames"] == ["Ada"]

    rejected = client.post(f"/e/{event_id}/timezone", data={"timezone_name": "Not/AZone"})
    assert rejected.status_code == 400
    assert client.app.state.db.query_one("SELECT timezone FROM participants")["timezone"] == "Asia/Tokyo"

    stranger = TestClient(client.app)
    assert stranger.post(f"/e/{event_id}/timezone", data={"timezone_name": "UTC"}).status_code == 401


def test_slots_reject_partial_writes_and_require_a_session(client: TestClient):
    event_id = _create(client)
    outsider = TestClient(client.app)
    legal = _slots(outsider, event_id)["slots"][0]["slot_start_utc"]
    denied = outsider.put(f"/e/{event_id}/slots", json={"slots": [legal], "selected": True})
    assert denied.status_code == 401

    _join(client, event_id, "Ada", "UTC")
    outside = "2026-04-06T09:15:00Z"
    rejected = client.put(
        f"/e/{event_id}/slots",
        json={"slots": [legal, outside], "selected": True},
    )
    assert rejected.status_code == 400
    assert _slots(client, event_id)["me"] == []

    assert client.put(f"/e/{event_id}/slots", json={"slots": [legal], "selected": True}).status_code == 200
    assert client.put(f"/e/{event_id}/slots", json={"slots": [legal], "selected": True}).status_code == 200
    payload = _slots(client, event_id)
    assert payload["me"] == [legal]
    assert next(slot for slot in payload["slots"] if slot["slot_start_utc"] == legal)["count"] == 1

    assert client.put(f"/e/{event_id}/slots", json={"slots": [legal], "selected": False}).status_code == 200
    assert _slots(client, event_id)["me"] == []
    assert client.put(f"/e/{event_id}/slots", json={"slots": ["not-a-time"], "selected": False}).status_code == 400


def test_overlap_counts_names_across_timezones(client: TestClient):
    event_id = _create(client)
    people = [("Ada", "America/New_York"), ("Bea", "Asia/Tokyo"), ("Cam", "Europe/London")]
    clients = []
    for username, zone in people:
        person = TestClient(client.app)
        assert _join(person, event_id, username, zone).status_code == 303
        clients.append(person)
    shared = _slots(clients[0], event_id)["slots"][0]["slot_start_utc"]
    only_ada = _slots(clients[0], event_id)["slots"][1]["slot_start_utc"]
    for person in clients:
        assert person.put(f"/e/{event_id}/slots", json={"slots": [shared], "selected": True}).status_code == 200
    assert clients[0].put(f"/e/{event_id}/slots", json={"slots": [only_ada], "selected": True}).status_code == 200

    payload = _slots(TestClient(client.app), event_id)
    shared_slot = next(slot for slot in payload["slots"] if slot["slot_start_utc"] == shared)
    ada_slot = next(slot for slot in payload["slots"] if slot["slot_start_utc"] == only_ada)
    empty = next(slot for slot in payload["slots"] if slot["count"] == 0)
    assert payload["participant_count"] == 3
    assert shared_slot["count"] == 3
    assert shared_slot["usernames"] == ["Ada", "Bea", "Cam"]
    assert ada_slot["count"] == 1
    assert ada_slot["usernames"] == ["Ada"]
    assert empty["usernames"] == []


def test_half_hours_cover_an_open_range():
    stamps = half_hour_stamps("2026-03-08T06:00:00Z", "2026-03-08T08:00:00Z")
    assert stamps == [
        "2026-03-08T06:00:00Z",
        "2026-03-08T06:30:00Z",
        "2026-03-08T07:00:00Z",
        "2026-03-08T07:30:00Z",
    ]


def test_old_events_keep_their_name(tmp_path):
    path = tmp_path / "legacy.db"
    conn = libsql.connect(str(path))
    conn.executescript(
        """
        CREATE TABLE events (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            reference_timezone TEXT NOT NULL,
            date_start TEXT NOT NULL,
            date_end TEXT NOT NULL,
            day_start_minutes INTEGER NOT NULL,
            day_end_minutes INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        INSERT INTO events VALUES (
            'legacy', 'Spring', 'UTC', '2026-03-15', '2026-04-20', 540, 720, '2026-01-01T00:00:00Z'
        );
        """
    )
    conn.commit()
    conn.close()
    settings = Settings(
        session_secret="test-secret",
        turso_database_url=None,
        turso_auth_token=None,
        database_path=str(path),
    )
    database = Database.open(settings)
    database.apply_schema()
    event = database.query_one("SELECT * FROM events WHERE id = 'legacy'")
    assert event == {"id": "legacy", "title": "Spring", "created_at": "2026-01-01T00:00:00Z"}
