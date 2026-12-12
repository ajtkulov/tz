# overlap-visualization Specification

## Purpose
TBD - created by archiving change group-availability-scheduler. Update Purpose after archive.

## Requirements

### Requirement: Slot color and count
For each visible 30-minute slot, the system SHALL show how many distinct participants selected it and SHALL color the slot from an empty state, when the count is zero, toward a full state, when the count equals the number of participants on the event. The current participant's own selection SHALL remain visually distinct from the group color. Counts SHALL include every participant who selected that UTC instant, including participants whose timezones differ from the viewer.

#### Scenario: Shared slot shows the count
- **WHEN** three participants have selected the same instant and the event has five participants
- **THEN** that slot shows a count of 3 and a color for three out of five

#### Scenario: Empty slot
- **WHEN** no participant has selected a visible slot
- **THEN** that slot shows a count of 0 and the empty color

#### Scenario: Own selection stays marked
- **WHEN** the current participant has selected a slot that others have also selected
- **THEN** the slot shows both the group count color and a mark that this participant selected it

### Requirement: Usernames for a slot
The system SHALL list the usernames of the participants who selected a given slot. The list SHALL be available while viewing the calendar, without requiring the viewer to be that participant.

#### Scenario: Names match the count
- **WHEN** a visitor inspects a slot that two participants selected
- **THEN** the system lists those two usernames and no others

#### Scenario: Empty slot lists nobody
- **WHEN** a visitor inspects a slot with a count of 0
- **THEN** the system shows an empty name list

### Requirement: Summaries use the same selections
Month and year summaries SHALL be derived from the same stored instants as the day and week cells. A summary for a local day or month SHALL use the viewer's timezone to decide which slots fall in that period, and SHALL expose a count of how many participants overlap there.

#### Scenario: Month cell matches the day
- **WHEN** a viewer's local day contains slots selected by participants
- **THEN** the month cell for that day shows a count derived from those slots

#### Scenario: Highest overlap is listed
- **WHEN** a visitor is looking at a day, week, month, or year
- **THEN** the system lists the highest-overlap slots in that view with their counts and usernames
