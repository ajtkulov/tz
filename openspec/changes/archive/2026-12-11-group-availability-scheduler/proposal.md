## Why

Groups trying to pick a meeting time still bounce between chats, calendars, and spreadsheets. A shareable page where each person marks 30-minute slots, in their own timezone, makes the overlap visible immediately so the group can agree without a coordinator collecting replies.

## What Changes

- Add a Python web app with a browser UI for creating a group event and collecting availability.
- An organizer starts an event and receives a unique URL that can be shared with the group. Anyone with the link can open the event; there is no separate account signup.
- A participant must enter a username. A password is optional and, when set, is required later to change that participant's availability.
- Each participant chooses a local timezone. Availability is painted in 30-minute steps and stored so people in different timezones line up on the same instants.
- The calendar can be browsed by year, month, week, or day. Selecting slots on any view updates the same availability.
- Each slot shows how many people selected it: a color scale, a count, and the list of usernames. The best overlapping windows are readable at a glance.

## Capabilities

### New Capabilities

- `event-sharing`: Create a named event and issue a stable, shareable URL that opens that event for the group.
- `participant-identity`: Identify a participant by a required username, an optional password that gates later edits, and a chosen local timezone.
- `availability-grid`: Mark and clear 30-minute slots on a calendar that can be navigated by year, month, week, and day.
- `overlap-visualization`: Show, for each slot, how many participants selected it, using color, a count, and the list of usernames.

### Modified Capabilities

- None. This is a new application; there are no existing specs.

## Impact

- New codebase: a Python web application (HTTP server, HTML/CSS/JS UI) and a Turso (libSQL) database as the only persistence backend.
- New public routes for creating an event and for opening an event by its share link. No authentication provider, email, or user directory.
- Availability is timezone-aware. Slot storage and overlap math must not depend on the viewer's local clock being the same as the organizer's.
- No existing APIs, schemas, or deployed services are modified.
