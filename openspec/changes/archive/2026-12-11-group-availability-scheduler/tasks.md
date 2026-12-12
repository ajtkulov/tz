## 1. Application skeleton

- [x] 1.1 Add a Python project (FastAPI, Jinja2, libSQL client, Argon2, and a server secret helper) with env settings for `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`, and `SESSION_SECRET`
- [x] 1.2 Create the app package: settings, database connection, Jinja templates, and static CSS/JS directories, with a local libSQL database path for tests
- [x] 1.3 Apply the `events`, `participants`, and `selections` schema on startup, including the unique `(event_id, username_key)` constraint and the selections primary key

## 2. Event sharing

- [x] 2.1 Implement event creation: non-empty title, inclusive dates spanning at most 366 days, daily window on 30-minute boundaries with end after start, and a valid IANA reference timezone; reject invalid input without writing a row
- [x] 2.2 Add `GET /` create form and `POST /events` that stores an unguessable id and redirects to `/e/{id}`
- [x] 2.3 Add `GET /e/{id}` to render the event title, date range, daily window, and calendar shell, and return not-found for an unknown id
- [x] 2.4 Show the event URL on the event page so a visitor can copy and share it

## 3. Participant identity

- [x] 3.1 Add `POST /e/{id}/join`: trim the username, require it to be non-empty, unique per event case-insensitively, and require a valid IANA timezone
- [x] 3.2 Hash an optional password with Argon2id; when no password is stored, resuming that username continues the same participant; a wrong password changes nothing
- [x] 3.3 Issue an HttpOnly SameSite=Lax signed cookie binding participant and event, and require that cookie (or a fresh correct password) for later edits
- [x] 3.4 Add `POST /e/{id}/timezone` to update the participant timezone without adding or removing selections, and reject unknown timezone names

## 4. Availability grid

- [x] 4.1 Generate the event's legal UTC instants from the reference timezone, inclusive dates, and the half-open daily window, skipping DST gaps and keeping both instants when a local time repeats
- [x] 4.2 Add `PUT /e/{id}/slots` to select or clear one or more 30-minute instants for the session participant; reject the whole request when any instant is outside the window or there is no session; selecting an existing slot and clearing a missing slot are no-ops
- [x] 4.3 Add `GET /e/{id}/slots` for a UTC range, returning each instant's count and usernames plus the caller's own selections when a session exists
- [x] 4.4 Build day and week views in the viewer's timezone with 30-minute cells, click and drag to select or clear, and previous/next/date jump clamped to the event range
- [x] 4.5 Build month and year views that summarize the same instants and drill down (year to month, month to day) without painting slots directly

## 5. Overlap visualization

- [x] 5.1 Color each day and week cell from empty (count 0) to full (count equals participant total), show the numeric count, and mark the current participant's own selection separately from the group color
- [x] 5.2 Let any visitor inspect a slot and see exactly the usernames that selected it, including an empty list when the count is 0
- [x] 5.3 List the highest-overlap slots in the current year, month, week, or day view with their counts and usernames
- [x] 5.4 Derive month and year counts in the viewer's timezone so a day's summary matches the slots shown on that day

## 6. Verification

- [x] 6.1 Cover event validation, unknown URLs, join and password rules, timezone relabeling, slot bounds, and overlap counts with tests against local libSQL
- [x] 6.2 Exercise the create, share, join, paint, and year/month/week/day flows in the browser and confirm colors, counts, and name lists match the stored selections
