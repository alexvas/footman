# Spec Delta

## Purpose

Define the bounded process-owner contract for collecting child output during shutdown, independently of any application protocol.

## ADDED Requirements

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
