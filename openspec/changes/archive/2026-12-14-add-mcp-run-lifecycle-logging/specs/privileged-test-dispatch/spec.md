# Privileged test dispatch delta

## ADDED Requirements

### Requirement: Server log record timestamps
Each record emitted by the Footman service stderr logging handler SHALL begin with an ISO 8601 UTC timestamp, regardless of severity or originating logger. This requirement applies to logging records, not raw subprocess streams, MCP messages, or direct writes outside the logging handler.

#### Scenario: Timestamp every emitted log level
- **WHEN** Footman or a server library emits a record handled by service stderr logging at any enabled level
- **THEN** the emitted record starts with its UTC timestamp and retains its level and message, without enabling previously filtered levels

#### Scenario: Multiline diagnostics preserve record boundaries
- **WHEN** one log record contains a multiline message or traceback
- **THEN** its first line carries the record timestamp, continuation lines remain legible, and no physical line occupies the reserved test-bootstrap provenance namespace

### Requirement: Accepted MCP call lifecycle logging
Footman SHALL emit one `call_started` and, when server-side processing terminates under its control, one `call_finished` INFO record on host stderr for each accepted MCP call. Both records SHALL carry a UTC timestamp and the same reserved run ID. Logging SHALL NOT change dispatch, cleanup, retained results or MCP behavior.

#### Scenario: Start records the configured command
- **WHEN** a valid call reserves its results directory
- **THEN** Footman logs `call_started` before progress, admission or dispatch, including the supplied phase or null and the full configured `command_argv` as a JSON array with unchanged strings and ordering, without redaction or shell expansion
- **AND** JSON escaping keeps the event on one physical stderr line and preserves the reserved test-bootstrap diagnostic namespace

#### Scenario: Finish reflects the server-side outcome
- **WHEN** processing of an accepted call finishes, including admission expiry, dispatch or publication failure, or after client disconnect
- **THEN** Footman logs `call_finished` with elapsed monotonic duration, outcome, available command exit code (otherwise null), and observed cleanup state
- **AND** missing outcome or unknown or unresolved cleanup is explicit, and the record does not imply client receipt or delay the result for late cleanup

#### Scenario: Refusal or interruption does not fabricate an outcome
- **WHEN** a request is refused before reservation, or an accepted call unwinds without a normal result
- **THEN** refusal before reservation emits neither lifecycle event; controlled unwind emits a finish record with no invented outcome or cleanup confirmation and preserves the original interruption or error

#### Scenario: Operator handles sensitive logs
- **WHEN** documenting the lifecycle records
- **THEN** the operator instructions warn that stderr contains unredacted command arguments, advise restricting log access and avoiding secrets in argv, and distinguish server-side events from client-observed timing
