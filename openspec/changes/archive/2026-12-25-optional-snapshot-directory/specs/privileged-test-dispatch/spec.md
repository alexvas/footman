## ADDED Requirements

### Requirement: Optional host snapshot directory
Version 1 configuration SHALL accept an omitted `snapshot_directory`. The running application SHALL then exclusively create a private root under `/tmp` and use it for all its requests. An explicit value SHALL retain existing path validation and retention behavior. Either root SHALL be disjoint from the repository and output storage root.

#### Scenario: Start without an explicit snapshot directory
- **WHEN** an otherwise valid configuration omits `snapshot_directory`
- **THEN** startup creates a unique root accessible only to the service user, independent of the installation directory, and accepted runs reserve `<root>/<run_id>` as before

#### Scenario: Temporary root cannot be used
- **WHEN** the default root cannot be safely allocated or overlaps another storage root
- **THEN** startup fails with a diagnostic and does not serve requests or launch a container

#### Scenario: Automatic root disappears or is replaced during service operation
- **WHEN** the application-owned automatic root is moved, removed or replaced before a subsequent request
- **THEN** the application refuses to use the missing or replacement root, reports the failure, and neither recreates the root nor modifies or deletes unrelated storage

#### Scenario: Successful run and orderly exit
- **WHEN** a run completes with confirmed container cleanup and the application subsequently exits normally or through its orderly shutdown path
- **THEN** per-run snapshot cleanup is unchanged, and the application removes its temporary root once it is empty and no work still owns it; a removal failure is reported

#### Scenario: Unresolved run during shutdown
- **WHEN** shutdown leaves container cleanup unconfirmed or snapshot ownership unsettled
- **THEN** the application retains the affected snapshot and reports its path; it does not recursively delete the root as a fallback

#### Scenario: Explicit path for debugging
- **WHEN** the operator supplies `snapshot_directory`
- **THEN** no default root is created, the configured root is never removed by application shutdown, and run-level cleanup and retention rules remain unchanged
