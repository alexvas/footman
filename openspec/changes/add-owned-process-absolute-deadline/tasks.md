# Execution plan

EPHEMERAL_DIR: `/tmp/gorshochek/ephemeral/footman.git`

- **Tracer:** A caller launches a live fixture child with an absolute cutoff. Acquisition advances the clock; the existing supervisor initiates one stop at the original cutoff and the owner reports a timeout and settles cleanup.

## Contract and storage

[Design](design.md) defines the interface and links the authoritative lifecycle delta. Deliver absolute cutoff supervision without changing relative or unset behavior, acquisition interruptibility, stop policy, stream draining, or release authority. MCP Phase 1 adoption and hard wrapper cutoff enforcement are separate. Existing relative supervision and the separate drain change are baseline behavior, not work to reopen; historical results are not evidence for this candidate.

- **Repository:** maintain contracts, implementation, reusable tests and fixtures, and reproducible check commands.
- **EPHEMERAL_DIR:** keep research transcripts, environment observations, run evidence, full logs, counts and before/after inventories under `<change>/<phase>/<stage>/<run>/`. Use a fresh run directory for every attempt. Do not store secrets. Promote enduring conclusions, not transcripts, into design. Future runs must not depend on old records.

| Phase | Deliverable | Earlier deliverable consumed |
|---|---|---|
| 1 | Caller-selected absolute automatic stop on the existing owner | None; uses existing launch factory, supervisor, stop policy and cleanup APIs |

| Outcome | Phase / public seam | Behavioral assertion | Final check |
|---|---|---|---|
| Original absolute cutoff | 1 / `launch`, stop action, `capture` | Stop is neither premature nor rebased after acquisition; due-at-start cases time out via the same owner | Focused process slice and G |
| Validated options | 1 / `launch` | Invalid absolute values and conflicting modes fail before factory invocation | Focused process slice and G |
| Existing lifecycle preserved | 1 / `launch`, `shutdown`, `wait_cleanup` | Relative and unset modes retain semantics; timeout and subsequent shutdown share one continuation and budget | Focused process slice and G |

## Stage protocol

1. **SEAMS:** Write neither code nor tests. Confirm caller, invocation, independent expected values, required and prohibited effects, and ownership. Trace each assertion through existing prerequisites; identify permissible invocation-only scaffolding. Exit only when each violation has a reachable observation within delegated authority.
2. **RED:** Use real internal paths; permit only invocation scaffolding and external boundary fixtures. A missing keyword proves API shape only. Record exact command, complete output, actual nonzero status, observation and causal explanation per attempt, then map each independently missing obligation to its evidence. Run assertions separately if one failure masks another. Passing controls are regressions; never break them to manufacture RED. Incidental, masked and blocked failures establish nothing. Exit when all independently missing obligations have causal evidence; freeze behavior, interface, constraints and acceptance criteria, not test mechanics.
3. **GREEN:** Deliver minimum general behavior. Run the slice and applicable regressions; explain why it generalizes. A candidate presented as GREEN must also pass G. Exit only with all obligations and regressions satisfied.
4. **INTROSPECT:** Review contract, oracles, failures, ownership, cleanup, compatibility and complexity. Record dispositions; do not refactor for activity. Fix current obligations through GREEN, rerun affected checks, and require applicable G. New behavior needs a separate cycle.
5. **VALIDATE:** Follow `docs/testing.md` and `docs/python-checks.md`. Capture exact commands, revision, local changes, relevant environment, statuses, reported counts, warnings and limitations with full stdout/stderr and applicable cleanup records. Preserve every status. Exit only when the final candidate meets acceptance criteria and all required checks pass. RED does not count as verification. Earlier checks remain applicable only if changes do not affect them; counts are observations, never gates.

**Decision authority.** The agent may change current-phase implementation or observation mechanics within delegated scope if the same violation remains distinguishable and no approved guarantee changes. Record the old violation and how its replacement exposes it. Reject weaker checks. For a changed public commitment, policy or operator-owned decision, identify its authority and request approval unless explicitly delegated. If authority is unclear, pause the affected work. Record rationale and authority for any revision and repeat invalidated gates.

**Recovery.** Return only the affected slice to the earliest unsupported gate, then repeat affected downstream gates. Reuse prior RED observations only with a rationale that scenario, invocation, observation and cause remain applicable.

| Finding | Next action |
|---|---|
| Unreachable or nondiscriminating observation | SEAMS; fix observation or supply a genuine prerequisite in an earlier validated slice, not in RED scaffolding |
| Sound observation but missing causal failure | RED for the missing obligation |
| Sound contract and evidence expose implementation error | GREEN; fix and rerun affected checks |
| Defective obligation or acceptance criterion | Resolve authority, then SEAMS and affected RED |
| Review-only finding or validation-only prerequisite failure | Stay in INTROSPECT or VALIDATE respectively unless an earlier exit is invalidated; unavailable is not a pass |

```mermaid
flowchart LR
    S[SEAMS] --> R[RED] --> G[GREEN] --> I[INTROSPECT] --> V[VALIDATE] --> D[Phase complete]
    R -.-> F{Earliest unsupported gate}
    G -.-> F
    I -.-> F
    V -.-> F
    F -.-> S
    F -.-> R
    F -.-> G
    F -.-> I
    F -.-> V
```

Solid edges require a passing exit. Dotted edges affect only the slice whose evidence failed and cannot advance that slice or authorize changed requirements.

## 1. Absolute automatic-stop supervision

**Outcome:** The tracer and compatibility outcomes above. **Boundary:** `OwnedProcess.launch()` as defined in design, configured stop action, and public result/cleanup observations. **Scope:** Validating and honoring the absolute option under existing supervision. **Exclusions:** MCP migration, acquisition cancellation, hard cleanup deadline, and new resource owners. **Prerequisites:** Existing factory injection and fixture child in `tests/test_process_stop_policy.py`, its controlled process clock, existing stop actions, output capture and cleanup observation. These supply the invocation and oracle before the new deadline behavior exists.

### Seams and discriminating observations

Use the existing fixture factory to model slow acquisition by advancing the same manual clock used by supervision. It substitutes for the OS child only, not deadline logic; the fixture child remains live until the configured action releases it, and its pipes remain sole-owned by `OwnedProcess`. Use bounded event waits and independent teardown even when the expected automatic stop is absent. Record the action's clock and context through the configured stop action, not a mocked internal deadline or a sleep. Handshake at the supervisor's request-event wait boundary, independently of clock reads. Gate idle waits so that after launch returns with supervision armed, the test can release one wait with its normal timeout result. Entry into the next idle wait acknowledges that the real loop body completed without requesting stop. Require that acknowledgement below cutoff before advancing the manual clock to equality. Release exactly one wait at equality: a stop request must let the real signaled wait proceed to the configured action, while entry into another idle wait without a request proves the eligible poll missed the cutoff. Do not release that next idle iteration. Use the same one-poll observation for cutoffs already due when supervision starts. Signature-only scaffolding still reaches the idle-wait acknowledgement even if the loop never reads the clock. Preserve real event signaling, allow requested shutdown to proceed, and release all gates on every exit. Call `capture()` only after observing the automatic action, so collection or teardown does not supply the stop being tested.

| Obligation | Invocation and existing prerequisite | Observation and violation |
|---|---|---|
| API shape | Call the real `launch()` with the new keyword; existing factory is the acquisition witness | An unexpected-keyword error establishes missing shape only |
| Future cutoff and elapsed acquisition | Set cutoff from the fixture clock before launch; advance it in the real factory boundary, then probe below and at cutoff with the existing live child and supervisor | No stop below cutoff; the first eligible check at cutoff starts the action and capture reports timeout. Missing stop or a shifted start exposes ignored or rebased timestamp |
| Already due and becomes due | Supply equality at call entry and separately cross the cutoff inside the factory; keep child live on return | Successful acquisition is followed by automatic stop on the first eligible check without advancing to a fresh cutoff. Rejection or missing stop distinguishes treating a timestamp as an invalid duration or ignoring it |
| Invalid options | Supply a conflicting pair or invalid absolute value through real launch, including `Decimal("1")` as a numeric non-`int`/`float`, `int(sys.float_info.max) + 1` as an out-of-range integer that rounds to a finite float, and `±10**1000` as conversion overflow controls; the factory records any invocation | `ValueError` before factory invocation, including for the overflow controls; `OverflowError` and unexpected-keyword rejection do not satisfy value validation |
| Compatibility and continuation | Use existing relative/no-deadline launches as controls, then observe shutdown repeatedly after the absolute timeout | Relative window starts at supervision. With both options omitted or `None`, observe no deadline-triggered stop, then explicitly call `shutdown()` and observe the normal stop policy. Repeated shutdown/cleanup does not start another action or release, or renew the original cleanup budget. Legacy passing controls are not RED; absolute continuation is checked once automatic stop is delivered, not claimed from a masked RED |

### Tasks

- [ ] 1.1 **SEAMS:** Record the reachability and ownership checklist from the table, including how the manual-clock fixture gives supervision a bounded scheduling opportunity and what releases the fake child on assertion failure. Exit when the existing path supplies every stated prerequisite and every oracle distinguishes the named violation without internal mocks.
- [ ] 1.2 **RED:** Add boundary checks in `tests/test_process_stop_policy.py`. Establish shape on the current entry point, then allow only the named keyword to bind in the real launch signature without implementing validation or deadline behavior. This scaffolding leaves real acquisition and supervision intact. Use the request-event poll handshake above to reach equality even when deadline handling short-circuits before reading the clock; record a completed eligible poll without a stop request as timing RED. Run `python -m pytest -q tests/test_process_stop_policy.py` with node selections as needed for separate causal evidence; record exact selections and run relative/unset controls. Exit with shape, timing and validation obligations mapped independently to causal failures or existing controls.
- [ ] 1.3 **GREEN:** Implement design in `src/footman/process.py` and document the caller contract in `docs/process-lifecycle.md`. Run the focused slice and G below. Exit with the absolute timing, invalid input, ownership and compatibility assertions passing on the same candidate.
- [ ] 1.4 **INTROSPECT:** Audit the clock origin, before-acquisition validation, one-stop ownership, timeout versus explicit stop, failure/cleanup paths and test independence. Record findings and dispositions, or confirm none. Exit with affected checks and applicable G passing; return any product fixes to GREEN.
- [ ] 1.5 **VALIDATE:** Run the focused slice, strict OpenSpec validation and G below on the final candidate, reusing applicable records only for unchanged inputs. Exit with the outcome map satisfied and logs recorded; do not advance MCP tasks here.

### Checks

Run from repository root with the documented prerequisites and repository virtual environment. The focused slice is:

```sh
.venv/bin/python -m pytest -q tests/test_process_stop_policy.py tests/test_process_stop_policy_faults.py tests/test_process_single_collection.py tests/test_process_lifecycle.py
```

After Python changes, format separately before G. G is the unscoped `scripts/check-green`: it runs all four fast checks, then the mandated pytest groups sequentially only if the fast block passes, stopping at the first failed group. Require no skips, xfails or xpasses; do not narrow or fix through the gate.

```sh
.venv/bin/ruff format src tests host_tests scripts
scripts/check-green
openspec validate add-owned-process-absolute-deadline --strict
```

## Remaining blockers

None identified in planning. The documented local tooling is required when executing checks; if unavailable, gate only the dependent work and report the exact missing prerequisite.
