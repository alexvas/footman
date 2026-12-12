# process-lifecycle Specification

## Purpose

Define the process owner's guarantees for supervising child processes and managing their shutdown.

## Requirements

### Requirement: Absolute automatic-stop deadline

`OwnedProcess.launch()` SHALL accept an optional keyword-only `deadline_monotonic` on the local `time.monotonic()` clock. It SHALL use that original timestamp to trigger automatic stop without rebasing it after acquisition. The existing stop policy and cleanup allowance SHALL apply unchanged.

#### Scenario: Acquisition consumes time before the deadline
- **WHEN** a caller supplies a future absolute deadline and process acquisition takes nonzero time
- **THEN** the acquired live child is supervised against the original cutoff, with no automatic stop before it and no renewed interval after acquisition

#### Scenario: Deadline has elapsed when supervision begins
- **WHEN** the deadline is already due or becomes due during acquisition and a live child is successfully acquired
- **THEN** the first supervision check requests automatic stop through the existing owner and reports the normal timeout outcome; the deadline does not interrupt acquisition itself

#### Scenario: Invalid deadline options
- **WHEN** a caller supplies non-`None` values for both deadline options, or supplies a non-`None` `deadline_monotonic` value other than a finite `float` or an `int` within the inclusive range from `-int(sys.float_info.max)` to `int(sys.float_info.max)`, excluding `bool`
- **THEN** launch raises `ValueError` before acquiring resources

#### Scenario: Legacy modes remain available
- **WHEN** the absolute deadline is omitted or `None`
- **THEN** a supplied relative deadline still starts at the existing supervision boundary

#### Scenario: Both deadline options are unset
- **WHEN** both deadline options are omitted or `None`, in any combination
- **THEN** no automatic stop is triggered by a deadline, and an explicit `shutdown()` still initiates the normal stop policy

#### Scenario: Shutdown remains single-owner and bounded
- **WHEN** automatic stop is triggered and the caller subsequently calls `shutdown()` or observes cleanup
- **THEN** the same shutdown and cleanup continuation is used without a second stop or renewed allowance; the absolute deadline is not a cleanup-completion guarantee
