## ADDED Requirements

### Requirement: Concrete helper failure diagnostics
Operator-facing diagnostics for current and future dispatch and reconciliation helpers SHALL name the failed operation and give the observed reason for failure or incompleteness. They SHALL distinguish unavailable evidence from an observed failure and SHALL NOT infer an underlying cause, external cleanup success, or a complete result from incomplete observations.

#### Scenario: Unsuccessful helper exit
- **WHEN** a Docker, Git, or cleanup helper's exit makes an operation fail
- **THEN** the diagnostic identifies the operation and reports the observed exit code or signal, or explicitly says status is unavailable

#### Scenario: Incomplete helper observation
- **WHEN** helper work is rejected because of a timeout, an unsettled local lifecycle, or incomplete stream collection
- **THEN** the diagnostic identifies which conditions were observed, including which required streams did not reach EOF and their terminal state if known

#### Scenario: Docker reconciliation query fails at startup
- **WHEN** startup reconciliation cannot use a Docker listing
- **THEN** the warning identifies the query and its observed failure, and includes a bounded excerpt of available Docker stderr identified as an excerpt
- **AND** embedded line breaks or control characters from that excerpt do not introduce extra log lines or masquerade as service records

#### Scenario: Diagnostic does not alter the outcome
- **WHEN** reporting a helper failure with an available underlying exception or retained infrastructure evidence
- **THEN** the diagnostic preserves the specific cause or points to that evidence without replacing an authoritative failure or interruption, initiating additional work, or changing resource retention decisions
