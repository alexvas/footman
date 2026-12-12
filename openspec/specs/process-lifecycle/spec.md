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

### Requirement: Bounded output draining after child exit

In a child-waiting stage with draining enabled, `OwnedProcess` SHALL keep reading stdout and stderr and delivering queued output after child exit, until drain completion or the original stage deadline. An earlier reader cutoff SHALL NOT end an active drain. Draining SHALL NOT renew deadlines or consume the local cleanup reserve.

#### Scenario: Output remains after child exit
- **WHEN** the child exits during a draining stage that waits for the child and the readers or active streaming collector still have output to deliver
- **THEN** the stage allows that work to finish within the same deadline, and an active collector receives each stream's pending chunks before its terminal notification

#### Scenario: A descendant writes after the earlier post-exit cutoff
- **WHEN** shutdown requests draining after child exit while the reader is still active, and a descendant holding the pipe's write end writes after the earlier reader cutoff but closes the pipe before the active drain stage deadline
- **THEN** the active collector receives the late bytes followed by EOF, not ABORTED. Draining does not resume a reader already marked ABORTED

#### Scenario: A reader has not reached a terminal outcome at the end of draining
- **WHEN** the stop policy finishes its stages and hands off to local cleanup with a stream still pending, such as when another process holds its write end open
- **THEN** pending reading is cancelled and that stream is reported as `ABORTED`, not `EOF`, without renewing the allowance or revising a sibling's terminal outcome

#### Scenario: Draining is disabled
- **WHEN** the selected stop policy does not enable draining
- **THEN** the stop does not wait additionally for post-exit output delivery

#### Scenario: No active streaming collector
- **WHEN** a draining stage runs without an active streaming collector
- **THEN** draining does not wait for a consumer, and caller-visible capture is limited to the configured bounded tails. Chunks may also occupy a bounded internal spool; they do not extend the capture guarantee or imply replay
