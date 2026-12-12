## Context

The repository has no application code yet. The product is a small web app in the style of When2meet: one person starts an event, shares a link, and everyone marks the 30-minute slots they can attend. Turso (remote libSQL) is the database. Participants live in different timezones, so a slot is an absolute instant, not a clock time on a wall.

The organizer bounds the event with a date range and a daily time window in a reference timezone. Participants browse that window by year, month, week, or day, and paint availability on the day and week views. Color, counts, and name lists show where the group overlaps.

## Goals / Non-Goals

**Goals:**

- One Python process serves the HTML UI and the JSON used by the calendar.
- Creating an event returns a stable, unguessable URL that is the only way to find the event.
- A participant is a username on that event, plus an IANA timezone. A password is optional and only protects later edits of that username.
- Availability is stored as UTC instants on a 30-minute grid and rendered in the viewer's timezone.
- Every visible slot shows a color, a count, and the usernames behind the count. Year and month views summarize the same data.

**Non-Goals:**

- Accounts, email, OAuth, or a user who exists across events.
- An event-level password, private invites, or expiring links.
- Google Calendar, Outlook, notifications, chat, or voting on a final time.
- Slots shorter or longer than 30 minutes, recurring events, or events with no end date.
- A native mobile app. The UI is a responsive browser page.
- Hosting Turso itself. The app expects a Turso database URL and auth token.

## Decisions

### Single FastAPI app, server-rendered shell, browser grid

The app is FastAPI with Jinja2 templates and static CSS/JS. The first HTML response renders the page chrome (title, share link, identity bar, view switcher). Slot reads and writes are JSON so click-and-drag painting does not round-trip a full page.

Alternatives considered:

- A separate React/Vite frontend doubles the build and deploy surface for a single grid page.
- HTMX-only updates make drag-painting a grid of hundreds of cells awkward, because each cell would be its own request or a coarse HTML swap.

### Turso is the system of record

Runtime persistence uses the libSQL Python client against a remote Turso database (`TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`). The schema is applied idempotently on startup. Tests use a local libSQL file or in-memory database and the same SQL, so the suite does not call Turso.

Tables:

- `events`: `id` (URL token), `title`, `reference_timezone`, `date_start`, `date_end` (inclusive `YYYY-MM-DD` in the reference timezone), `day_start_minutes`, `day_end_minutes` (minutes from local midnight, end exclusive, both multiples of 30), `created_at`.
- `participants`: `id`, `event_id`, `username`, `username_key` (trimmed, case-folded, unique per event), `password_hash` nullable, `timezone`, `created_at`.
- `selections`: `(participant_id, slot_start_utc)` primary key. `slot_start_utc` is an ISO-8601 UTC timestamp at a 30-minute boundary.

The legal slot set for an event is computed, not stored: for each reference-timezone calendar date in the inclusive range, every 30-minute start from `day_start_minutes` inclusive to `day_end_minutes` exclusive, converted to UTC. Writes outside that set are rejected.

Alternatives considered:

- Storing local clock times (`Monday 09:00`) breaks as soon as two timezones are involved.
- Storing one row per event slot and a bitmap of participants makes name lists and timezone conversion harder than a thin selections table.

### Identity is per event, held in a signed cookie

Joining submits username, optional password, and timezone.

- New `username_key`: create the participant. If a password was sent, store a password hash (Argon2id). Set an `HttpOnly`, `SameSite=Lax` cookie signed with a server secret. The cookie binds `participant_id` and `event_id`.
- Existing username with no password: resume that participant and refresh the cookie. This matches optional passwords: the name is the identity unless the person chose to lock it.
- Existing username with a password: require the password. On success, refresh the cookie. On failure, change nothing.
- A later timezone update or slot write requires the cookie. If the participant has a password and the cookie is missing, the client must submit the password again.

The browser may suggest a timezone from `Intl.DateTimeFormat().resolvedOptions().timeZone`; the participant can override it with any IANA name the server accepts via `zoneinfo`.

Changing timezone re-labels instants. It does not move or delete selections.

### Views share one slot model

| View | Role |
| --- | --- |
| Day | One local date in the participant timezone. Rows are 30-minute local starts. Cells that map to an in-window UTC instant can be toggled. |
| Week | Seven local dates, same row scale. Painting writes the same UTC instants as the day view. |
| Month | Days of the cursor month. A day cell summarizes in-window slots whose local date (viewer timezone) is that day: max simultaneous count, and how many slots the current participant selected. Choosing a day opens the day view. |
| Year | Twelve months. A month cell summarizes the same way and opens the month view. |

Navigation (previous/next and a date jump) moves a cursor date and clamps it to the event range. Empty leading/trailing cells outside the event window are visible but not selectable, so the calendar still looks like a month or week.

Group color and the viewer's own mark are both visible: background color encodes `count / participant_count`, and a separate marker shows that the current participant selected the slot. Counts of zero use a neutral color. The focused slot, and a short list of highest-count slots in the current view, show the count and the usernames.

### Routes

- `GET /` — create-event form.
- `POST /events` — validate and insert the event, redirect to `/e/{id}`.
- `GET /e/{id}` — event page, or not found.
- `POST /e/{id}/join` — username, optional password, timezone.
- `POST /e/{id}/timezone` — update the cookie participant's timezone.
- `GET /e/{id}/slots?start=&end=` — overlap for UTC instants in the range: `{ slot_start_utc, count, usernames[] }`, plus the caller's selected set when a cookie is present.
- `PUT /e/{id}/slots` — `{ slots: [utc...], selected: true|false }` for the cookie participant. Unknown or out-of-window slots fail the request; nothing partial is written.

## Risks / Trade-offs

- [Optional password means an unlocked username can be edited by anyone with the link] → The join form states that leaving the password blank does not lock the name. A set password is stored only as a hash.
- [A long date range makes a year of 30-minute slots large] → The client requests only the visible range. The selections table is keyed by participant and instant, not a dense grid. Event length is capped (366 days) at creation.
- [DST gaps and overlaps] → Slot generation uses timezone-aware datetimes in the reference zone. A local time that does not exist is skipped; a repeated local time produces two distinct UTC instants. The UI labels them with the UTC offset so they are not identical.
- [Turso is unreachable] → The app fails the request with a clear error. There is no second database. Local tests do not depend on the network.
- [Guessable sequential ids would leak events] → Event ids are unguessable tokens (`secrets.token_urlsafe`). Participant ids are never put in the URL.

## Migration Plan

This is the first deploy of the app.

1. Create a Turso database and set `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, and `SESSION_SECRET` in the environment.
2. Start the app. Startup runs the schema statements if the tables are absent.
3. Rollback is stopping the process. Dropping tables is a manual Turso step and is only for discarding a failed first deploy, because there is no prior data to preserve.

## Open Questions

None that block implementation. Event length cap (366 days) and the neutral-to-full color scale are defaults chosen here; they can change without a schema migration.
