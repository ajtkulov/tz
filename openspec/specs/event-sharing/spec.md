# event-sharing Specification

## Purpose
TBD - created by archiving change group-availability-scheduler. Update Purpose after archive.

## Requirements

### Requirement: Create a bounded event
The system SHALL allow a visitor to create an event by submitting a non-empty title, an inclusive start date, an inclusive end date, a daily start time, a daily end time, and a reference IANA timezone. The daily window SHALL be expressed in that timezone. Both edges SHALL fall on a 30-minute boundary, and the end time SHALL be after the start time. The end date SHALL be on or after the start date, and the inclusive span SHALL be at most 366 days.

#### Scenario: Event is created
- **WHEN** a visitor submits a title, a start date on or before the end date within the span limit, a daily window on 30-minute boundaries with the end after the start, and a valid IANA timezone
- **THEN** the system stores the event and opens its share URL

#### Scenario: Invalid window is rejected
- **WHEN** a visitor submits an end date before the start date, a span longer than 366 days, a daily end time that is not after the start time, a time that is not on a 30-minute boundary, an empty title, or an unknown timezone
- **THEN** the system does not store an event and tells the visitor what is invalid

### Requirement: Shareable event URL
The system SHALL assign every event an unguessable URL that identifies only that event. Anyone who opens a valid event URL SHALL see that event's title, date range, daily window, and availability calendar without creating an account.

#### Scenario: Link opens the event
- **WHEN** a visitor opens a URL for a stored event
- **THEN** the system shows that event's title, date range, daily window, and availability calendar

#### Scenario: Unknown link
- **WHEN** a visitor opens an event URL that does not match a stored event
- **THEN** the system reports that the event was not found and does not create an event

#### Scenario: Link can be copied
- **WHEN** a visitor is viewing an event
- **THEN** the system shows the event URL so it can be copied and shared
