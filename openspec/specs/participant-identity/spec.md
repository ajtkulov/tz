# participant-identity Specification

## Purpose
TBD - created by archiving change group-availability-scheduler. Update Purpose after archive.

## Requirements

### Requirement: Username is required
The system SHALL require a username before a visitor can record availability on an event. The username SHALL be non-empty after trimming. Uniqueness SHALL be per event and case-insensitive. The system SHALL also require a valid IANA timezone at join time.

#### Scenario: Join with a new username
- **WHEN** a visitor submits a username that no participant on that event already uses, with or without a password, and a valid IANA timezone
- **THEN** the system creates a participant for that event and treats this browser as that participant

#### Scenario: Empty username is rejected
- **WHEN** a visitor submits a blank username
- **THEN** the system does not create a participant and does not record availability

#### Scenario: Duplicate username is not created twice
- **WHEN** a visitor submits a username that matches an existing participant on the event except for letter case
- **THEN** the system does not create a second participant

### Requirement: Optional password protects later edits
The system SHALL allow the password to be omitted. When a password is provided at join, the system SHALL store only a hash and SHALL require that password for any later edit of that participant's availability or timezone made without an existing session. When no password is stored, submitting that username SHALL resume the same participant. A failed password check SHALL NOT change availability, timezone, or the stored hash.

#### Scenario: Password locks the username
- **WHEN** a visitor joins with a new username and a password
- **THEN** the system stores a hash of the password and allows this browser to edit that participant

#### Scenario: Wrong password blocks edits
- **WHEN** a visitor submits an existing username with a password that does not match the stored hash
- **THEN** the system does not change that participant's availability or timezone

#### Scenario: Unlocked username can be resumed
- **WHEN** a visitor submits an existing username that has no password
- **THEN** the system resumes that participant without creating another one

#### Scenario: Returning browser keeps the session
- **WHEN** a participant has already joined in this browser and then selects or clears a slot
- **THEN** the system applies the change to that participant without asking for the username again

### Requirement: Local timezone display
The system SHALL render day columns and time-of-day labels in the participant's selected IANA timezone. Changing the timezone SHALL relabel existing selections and SHALL NOT add or remove them.

#### Scenario: Grid follows the chosen timezone
- **WHEN** a participant sets a timezone
- **THEN** the calendar labels slot times and groups them into days in that timezone

#### Scenario: Timezone change preserves selections
- **WHEN** a participant changes timezone after selecting slots
- **THEN** the same instants remain selected and are shown at the corresponding local times in the new timezone

#### Scenario: Unknown timezone is rejected
- **WHEN** a visitor submits a timezone the system does not recognize as an IANA name
- **THEN** the system does not update the participant timezone
