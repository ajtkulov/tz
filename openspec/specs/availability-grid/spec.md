# availability-grid Specification

## Purpose
TBD - created by archiving change group-availability-scheduler. Update Purpose after archive.

## Requirements

### Requirement: Thirty-minute availability slots
The system SHALL record availability as 30-minute slots identified by their UTC start instant. A participant with a session SHALL be able to select and clear any slot inside the event window, including more than one slot in a single action. The event window SHALL be every 30-minute instant from the daily start inclusive to the daily end exclusive, on each inclusive date, interpreted in the event's reference timezone. Slots outside that window SHALL NOT be stored. Selecting an already selected slot SHALL leave it selected, and clearing a slot that is not selected SHALL leave it unselected.

#### Scenario: Select slots inside the window
- **WHEN** a participant with a session selects one or more 30-minute slots that fall inside the event window
- **THEN** the system records each of those slots for that participant

#### Scenario: Clear a selected slot
- **WHEN** a participant with a session clears a slot they previously selected
- **THEN** the system removes that slot for that participant and leaves their other slots unchanged

#### Scenario: Outside the window is rejected
- **WHEN** a participant attempts to select a slot outside the event date range or daily time window
- **THEN** the system does not record that slot

#### Scenario: No session cannot write
- **WHEN** a visitor without a participant session attempts to select or clear slots
- **THEN** the system does not change any availability

### Requirement: Year, month, week, and day navigation
The system SHALL let a visitor browse the event as a year, a month, a week, or a day, in the viewer's timezone. Day and week views SHALL present each in-window 30-minute slot as a cell that a participant with a session can select or clear. Month and year views SHALL summarize those same slots and SHALL open a finer view: a month opens from the year, and a day opens from the month. Moving previous, next, or jumping to a date SHALL keep the cursor inside the event's date range.

#### Scenario: Switch calendar view
- **WHEN** a visitor chooses year, month, week, or day
- **THEN** the system shows the event in that view, using the viewer's timezone for dates and times

#### Scenario: Week selection appears on the day
- **WHEN** a participant selects slots in the week view
- **THEN** those slots appear selected in the day view for the matching local dates

#### Scenario: Month opens a day
- **WHEN** a visitor chooses a day cell in the month view
- **THEN** the system shows that local day in the day view

#### Scenario: Year opens a month
- **WHEN** a visitor chooses a month cell in the year view
- **THEN** the system shows that month in the month view

#### Scenario: Navigation stays in range
- **WHEN** a visitor moves previous or next past the event start or end
- **THEN** the system shows the cursor clamped to the event date range and does not offer selectable slots outside the window
