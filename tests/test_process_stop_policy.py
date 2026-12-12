"""Domain-neutral stop-policy contracts (upstream Jigbox 6BB.14–6BB.17)."""

from __future__ import annotations

import importlib
import queue
import sys
import threading
import time
from collections.abc import Callable, Hashable
from contextlib import ExitStack
from decimal import Decimal
from types import ModuleType
from typing import Never, TypedDict, Unpack
from unittest import mock

import pytest

from footman.process import (
    ActionResult,
    LifecycleResult,
    OwnedProcess,
    StopContext,
    StopPolicy,
)
from tests.clock_support import ManualClock, module_clock, owner_waits, stage_pause
from tests.test_process_lifecycle import Child, secondary, workers

pytestmark = pytest.mark.process_time


@pytest.fixture
def api() -> ModuleType:
    return importlib.import_module("footman.process")


class Action:
    """Nonblocking action with distinct request and owned-resource settlement."""

    def __init__(
        self,
        api: ModuleType,
        *,
        error: BaseException | None = None,
        pending: bool = False,
        prepare_error: BaseException | None = None,
    ) -> None:
        self.api = api
        self.error = error
        self.pending = pending
        self.prepare_error = prepare_error
        self.calls = []
        self.contexts = []
        self.started = threading.Event()
        self.release = threading.Event()

    def prepare(self) -> None:
        self.calls.append("prepare")
        if self.prepare_error:
            raise self.prepare_error

    def start(self, context: StopContext) -> None:
        self.calls.append("start")
        self.contexts.append(context)
        self.started.set()

    def observe(self) -> ActionResult:
        settled = not self.pending or self.release.is_set()
        failures = ()
        if self.error is not None:
            # This fixture synthesizes a failure at its own action boundary.
            kind = (
                self.api.FailureKind.INTERRUPTION
                if not isinstance(self.error, Exception)
                else self.api.FailureKind.ORDINARY
                if isinstance(self.error, OSError)
                else self.api.FailureKind.UNEXPECTED
            )
            failures = (
                self.api.FailureInfo(self.error, kind, self.api.FailurePhase.ACTION),
            )
        return self.api.ActionResult(settled, settled, failures)

    def cancel(self, deadline: float) -> None:
        self.calls.append("cancel")


def plan(
    api: ModuleType,
    action: Action | None = None,
    *,
    cap: float = 0.015,
    reserve: float = 0.025,
    drain: bool = False,
    wait: bool = False,
    normal: bool = False,
    local: bool = False,
) -> StopPolicy:
    return api.StopPolicy(
        (api.StopStage(cap, action, wait, normal, local),), reserve, drain
    )


class LaunchOptions(TypedDict, total=False):
    deadline_seconds: float | None
    on_launched: Callable[[], None] | None
    reporter: Callable[..., None] | None
    capture_limit: int
    stdin_mode: str


def launch(
    api: ModuleType,
    policy: StopPolicy | None,
    child: Child | None = None,
    **kwargs: Unpack[LaunchOptions],
) -> OwnedProcess:
    child = child or Child()
    return api.OwnedProcess.launch(
        ["child"],
        grace_seconds=0.08,
        stop_policy=policy,
        factory=lambda *a, **k: child,
        **kwargs,
    )


@pytest.mark.parametrize(
    ("options", "acquisition", "remaining", "reason"),
    [
        ({"deadline_monotonic": 108}, 2, 6, "deadline"),
        ({"deadline_monotonic": 100}, 0, 0, "deadline"),
        ({"deadline_monotonic": 101}, 2, 0, "deadline"),
        ({"deadline_seconds": 8, "deadline_monotonic": None}, 2, 8, "deadline"),
        ({}, 2, 0, "cancel"),
        ({"deadline_seconds": None, "deadline_monotonic": None}, 2, 0, "cancel"),
    ],
    ids=["future", "equal", "elapsed", "relative", "omitted", "unset"],
)
def test_launch_deadline_cutoff(
    api: ModuleType,
    options: dict[str, float | None],
    acquisition: int,
    remaining: int,
    reason: str,
    process_clock: ManualClock,
) -> None:
    clock = process_clock
    clock.advance(100, label="test origin")
    child = Child()
    observed: queue.Queue[str] = queue.Queue()
    permit = threading.Semaphore(0)
    free = threading.Event()
    real_wait = threading.Event.wait

    class ReleaseChild(Action):
        def start(self, context: StopContext) -> None:
            super().start(context)
            child.returncode = 0
            observed.put("action")

    action = ReleaseChild(api)

    def wait(event: threading.Event, timeout: float | None = None) -> bool:
        if (
            threading.current_thread().name == "owned-process-cleanup"
            and timeout == 0.01
            and not event.is_set()
            and not free.is_set()
        ):
            observed.put("idle")
            if not permit.acquire(timeout=2):
                observed.put("gate expired")
                free.set()
            return real_wait(event, 0)
        return real_wait(event, timeout)

    def acquire(*args: object, **kwargs: object) -> Child:
        clock.advance(acquisition, label="acquisition")
        return child

    with mock.patch.object(threading.Event, "wait", wait):
        owner = None
        try:
            owner = api.OwnedProcess.launch(
                ["child"], stop_policy=plan(api, action), factory=acquire, **options
            )
            assert observed.get(timeout=2) == "idle"
            if remaining or reason == "cancel":
                if remaining:
                    clock.advance(remaining - 1, label="below cutoff")
                permit.release()
                assert observed.get(timeout=2) == "idle", "stop before cutoff"
            if reason == "cancel":
                free.set()
                permit.release()
                owner.shutdown()
            else:
                if remaining:
                    clock.advance(1, label="at cutoff")
                permit.release()
            assert observed.get(timeout=2) == "action", "eligible poll missed cutoff"
            budget = action.contexts[0].deadline
            assert action.contexts[0].reason == reason
            assert owner.capture().timed_out is (reason == "deadline")
            owner.shutdown()
            assert owner.wait_cleanup(1).complete
            assert [context.deadline for context in action.contexts] == [budget]
            assert child.stdout.attempts == child.stderr.attempts == 1
        finally:
            free.set()
            permit.release()
            if owner is not None:
                owner.shutdown()
                assert owner.wait_cleanup(1).complete


@pytest.mark.parametrize(
    ("relative", "absolute"),
    [
        (1, 100),
        (None, True),
        (None, "100"),
        (None, Decimal("1")),
        (None, float("nan")),
        (None, float("inf")),
        (None, float("-inf")),
        (None, int(sys.float_info.max) + 1),
        (None, -(int(sys.float_info.max) + 1)),
        (None, 10**1000),
        (None, -(10**1000)),
    ],
    ids=[
        "conflict",
        "bool",
        "string",
        "decimal",
        "nan",
        "inf",
        "negative-inf",
        "rounding",
        "negative-rounding",
        "overflow",
        "negative-overflow",
    ],
)
def test_invalid_absolute_deadline_precedes_acquisition(
    api: ModuleType, relative: float | None, absolute: object
) -> None:
    factory = mock.Mock(side_effect=AssertionError("invalid deadline reached factory"))
    with pytest.raises(ValueError):
        api.OwnedProcess.launch(
            ["child"],
            deadline_seconds=relative,
            deadline_monotonic=absolute,
            factory=factory,
        )
    factory.assert_not_called()


@pytest.mark.parametrize("bad", [0, -1, float("inf"), float("nan")])
@pytest.mark.parametrize("field", ["cap", "reserve"])
def test_invalid_budgets_precede_factory(
    api: ModuleType, bad: float, field: str
) -> None:
    factory = mock.Mock()
    with pytest.raises(ValueError):
        api.OwnedProcess.launch(
            ["child"],
            grace_seconds=0.08,
            stop_policy=plan(api, cap=bad)
            if field == "cap"
            else plan(api, reserve=bad),
            factory=factory,
        )
    factory.assert_not_called()
    assert not workers()


@pytest.mark.parametrize("policy", [object(), "policy", 1])
def test_invalid_policy_never_acquires(api: ModuleType, policy: Hashable) -> None:
    factory = mock.Mock()
    with pytest.raises(TypeError):
        api.OwnedProcess.launch(["child"], stop_policy=policy, factory=factory)
    factory.assert_not_called()


def test_over_total_and_invalid_action_precede_preparation(api: ModuleType) -> None:
    action = Action(api)
    # The second policy intentionally contains an invalid action.
    invalid = plan(api, object())  # ty: ignore[invalid-argument-type]
    for policy in (plan(api, action, cap=0.07, reserve=0.02), invalid):
        factory = mock.Mock()
        with pytest.raises((ValueError, TypeError)):
            api.OwnedProcess.launch(
                ["child"], grace_seconds=0.08, stop_policy=policy, factory=factory
            )
        factory.assert_not_called()
    assert action.calls == []


@pytest.mark.parametrize("position", [0, 1])
def test_prepare_failure_cleans_each_prepared_slot_and_idle_worker(
    api: ModuleType, position: int
) -> None:
    failure = OSError("readiness")
    actions = [Action(api), Action(api)]
    actions[position].prepare_error = failure
    policy = api.StopPolicy(tuple(api.StopStage(0.01, a) for a in actions), 0.02)
    factory = mock.Mock()
    with pytest.raises(OSError) as caught:
        api.OwnedProcess.launch(
            ["child"], grace_seconds=0.08, stop_policy=policy, factory=factory
        )
    assert caught.value is failure
    factory.assert_not_called()
    assert all(a.calls.count("cancel") == 1 for a in actions[: position + 1])
    assert all("start" not in a.calls for a in actions)
    assert not workers()


def test_factory_failure_cleans_policy_preparation(api: ModuleType) -> None:
    action = Action(api)
    error = OSError("factory")
    owner = api.OwnedProcess.launch(
        ["child"],
        grace_seconds=0.08,
        stop_policy=plan(api, action),
        factory=mock.Mock(side_effect=error),
    )
    result = owner.capture()
    assert result.lifecycle.complete and result.lifecycle.failures[0].error is error
    assert action.calls == ["prepare", "cancel"]
    assert not workers()


@pytest.mark.parametrize(
    "trigger", ["explicit", "deadline", "context", "setup", "reader"]
)
def test_all_triggers_use_prepared_policy_without_main_authority(
    api: ModuleType, trigger: str, process_clock: ManualClock
) -> None:
    action = Action(api)
    child = Child()
    options: LaunchOptions = {}
    error = OSError("trigger")
    if trigger == "deadline":
        options["deadline_seconds"] = 0.01
    if trigger == "setup":
        options["on_launched"] = mock.Mock(side_effect=error)
    patches = (
        mock.patch.object(api.OwnedProcess, "_read_chunk", side_effect=error)
        if trigger == "reader"
        else mock.patch.object(time, "perf_counter", wraps=time.perf_counter)
    )
    with patches:
        if trigger == "setup":
            owner = launch(api, plan(api, action), child, **options)
            assert owner.capture().lifecycle.failures[0].error is error
            assert owner.wait_cleanup(1).complete
        else:
            owner = launch(api, plan(api, action), child, **options)
            if trigger == "deadline":
                process_clock.advance(0.01, label="deadline-trigger")
            if trigger in ("deadline", "reader"):
                assert action.started.wait(1)
            if trigger == "context":
                owner.__exit__(None, None, None)
            else:
                owner.shutdown()
            assert owner.wait_cleanup(1).complete
    assert (
        action.calls.count("prepare")
        == action.calls.count("start")
        == action.calls.count("cancel")
        == 1
    )
    context = action.contexts[0]
    assert context.reason == trigger or (
        trigger == "explicit" and context.reason == "cancel"
    )
    assert set(context.__dataclass_fields__) == {"reason", "returncode", "deadline"}
    assert not hasattr(context, "process") and not hasattr(context, "stdout")
    assert child.stdout.attempts == child.stderr.attempts == 1
    assert not workers()


def test_natural_completion_skips_stop_but_runs_required_finalization(
    api: ModuleType,
) -> None:
    actions = [Action(api), Action(api)]
    policy = api.StopPolicy(
        (
            api.StopStage(0.01, actions[0]),
            api.StopStage(0.01, actions[1], run_on_normal=True),
        ),
        0.02,
    )
    child = Child()
    child.returncode = 0
    result = launch(api, policy, child).capture()
    assert result.lifecycle.complete
    assert "start" not in actions[0].calls
    assert actions[1].contexts[0].reason == "natural"
    assert all(a.calls.count("cancel") == 1 for a in actions)


def _report_cleanup(defects: list[BaseException]) -> None:
    if defects:
        for error in defects[1:]:
            defects[0].add_note(f"independent cleanup also failed: {error!r}")
        raise defects[0]


class StageClockScenario:
    """Stage-budget scenario whose launch happens inside the installed timeline.

    Cleanup attempts shutdown and settlement independently. Failed settlement
    retains the timeline and pause until explicit attachment recovery; an active
    scenario exception keeps authority, with cleanup errors reported as notes.
    """

    def __init__(self, api: ModuleType) -> None:
        self.api = api
        self.clock = ManualClock(origin=100.0)
        self.actions = [Action(api), Action(api), Action(api)]
        self.child = Child()
        self.policy = api.StopPolicy(
            tuple(api.StopStage(0.01, a, wait_child=True) for a in self.actions), 0.02
        )
        for action in self.actions:
            original = action.start

            def start(
                context: StopContext, original: Callable[[StopContext], None] = original
            ) -> None:
                assert context.deadline == pytest.approx(self.clock.monotonic() + 0.01)
                original(context)
                self.clock.advance(0.006, label="action-start")

            action.start = start
        self.settled, self.alive, self.logical = None, ("unsettled",), None

    def settle(self) -> None:
        defects = []
        try:
            self.owner.shutdown()
        except BaseException as error:  # noqa: BLE001 - collect failures before independent cleanup
            defects.append(error)
        try:
            self.settled = self.owner.wait_cleanup(1)
        except BaseException as error:  # noqa: BLE001 - report all settlement failures
            defects.append(error)
        self.alive = tuple(workers())
        self.logical = self.api.time.monotonic()
        if self.settled is None or not self.settled.complete or self.alive:
            defects.append(AssertionError("stage scenario settlement incomplete"))
        _report_cleanup(defects)
        self.patches.close()

    def run(self, fail: Callable[[], None] | None = None) -> None:
        with module_clock(self.api, self.clock):
            self.patches = ExitStack()
            self.patches.enter_context(
                stage_pause(self.api, self.clock, label="stage-pause")
            )
            try:
                self.owner = launch(self.api, self.policy, self.child)
            except BaseException:
                self.patches.close()
                raise
            with owner_waits(
                self.owner,
                self.clock,
                watchdogs=("_phase_done", 1),
                settle=self.settle,
            ) as attachment:
                self.attachment = attachment
                if fail is not None:
                    fail()
                self.owner.shutdown()
                assert self.owner.wait_cleanup(1).complete


@pytest.mark.own_process_time
def test_stage_clock_starts_before_initiation_and_wait_shares_cap(
    api: ModuleType,
) -> None:
    scenario = StageClockScenario(api)
    scenario.run()
    assert [a.contexts[0].deadline for a in scenario.actions] == pytest.approx(
        [100.01, 100.02, 100.03]
    )
    assert scenario.child.returncode is not None
    assert scenario.settled is not None
    assert scenario.settled.complete
    # The owner and its workers settled while the logical timeline was still
    # installed; the module's real reference returns only after they finish.
    assert scenario.logical is not None
    assert scenario.alive == () and 100.0 <= scenario.logical < 101.0
    assert api.time is time and not workers()


@pytest.mark.own_process_time
def test_stage_clock_fault_after_launch_settles_on_logical_time(
    api: ModuleType,
) -> None:
    injected = RuntimeError("injected after owner launch")
    scenario = StageClockScenario(api)

    def fail() -> Never:
        raise injected

    with pytest.raises(RuntimeError) as caught:
        scenario.run(fail=fail)
    # The injected failure stays authoritative: the cleanup path raised no
    # secondary error, and it settled the owner and its workers on the logical
    # timeline instead of leaving them to a restored real one.
    assert caught.value is injected
    assert scenario.settled is not None
    assert scenario.settled.complete
    assert scenario.logical is not None
    assert scenario.alive == () and 100.0 <= scenario.logical < 101.0
    assert api.time is time and not workers()
    assert [a.contexts[0].deadline for a in scenario.actions] == pytest.approx(
        [100.01, 100.02, 100.03]
    )
    assert scenario.child.returncode is not None


@pytest.mark.real_process_time
def test_failure_advances_immediately_and_local_order_is_coordinator_owned(
    api: ModuleType,
) -> None:
    child = Child()
    first = Action(api, error=OSError("request"))
    second = Action(api)

    def start(context: StopContext) -> None:
        assert child.actions == ["terminate"]
        second.contexts.append(context)
        second.calls.append("start")

    second.start = start
    policy = api.StopPolicy(
        (
            api.StopStage(0.03, first, wait_child=True),
            api.StopStage(0.01, second, local_stop_before=True),
        ),
        0.02,
    )
    begin = time.monotonic()
    owner = launch(api, policy, child)
    result = owner.shutdown()
    assert time.monotonic() - begin < 0.08
    assert result.failures[0].error is first.error and result.complete
    assert second.calls.count("start") == 1


@pytest.mark.parametrize("primary_type", [None, ValueError, KeyboardInterrupt])
@pytest.mark.parametrize("action_type", [OSError, RuntimeError, KeyboardInterrupt])
@pytest.mark.parametrize("position", [0, 1])
@pytest.mark.own_process_time
def test_action_fault_precedence_independent_cleanup_and_repeat(
    api: ModuleType,
    primary_type: type[BaseException] | None,
    action_type: type[BaseException],
    position: int,
) -> None:
    primary = primary_type("operation") if primary_type else None
    error = action_type("action")
    actions = [Action(api), Action(api)]
    actions[position].error = error
    child = Child()
    policy = api.StopPolicy(tuple(api.StopStage(0.01, a) for a in actions), 0.025)
    clock = ManualClock(origin=100.0)
    # This is a precedence/once-only proof, not a wall-clock scheduling test.
    # Pin its budget so loaded workers cannot skip an otherwise eligible stage.
    with module_clock(api, clock):
        owner = launch(api, policy, child)
        result = owner.shutdown(primary=primary)
        assert owner.wait_cleanup(1).complete
    expected = (
        primary
        if primary and (primary_type is KeyboardInterrupt or action_type is OSError)
        else error
    )
    assert result.failures[0].error is expected and result.complete
    assert child.stdout.attempts == child.stderr.attempts == 1
    assert all(a.calls.count("start") == a.calls.count("cancel") == 1 for a in actions)
    assert owner.shutdown() == result
    assert len(result.failures) == len({id(f.error) for f in result.failures})


@pytest.mark.sleepy
def test_pending_action_retains_owner_and_late_error_is_observation_only(
    api: ModuleType,
) -> None:
    action = Action(api, pending=True)
    owner = launch(api, plan(api, action))
    try:
        result = owner.shutdown()
        assert not result.complete
        assert not owner.wait_cleanup(0.01).complete
        action.error = RuntimeError("late")
        action.release.set()
        observed = owner.wait_cleanup(1)
        assert observed.complete and observed.failures[0].error is action.error
        assert not result.failures and not result.complete
        assert action.calls == ["prepare", "start", "cancel"]
    finally:
        action.release.set()
        owner.wait_cleanup(1)
    assert not workers()


class PublicationGap:
    """The publication-gap scenario shared by the merge test and its fault path.

    The first delivery pauses at publication; the merger must enter the owner's
    phase wait before that pause resumes.  The scenario joins only threads it
    actually started, releases the publication barrier on every exit path, and
    records its own settlement, so a scenario failure is never replaced by a
    cleanup error and a join defect can never skip ``owner.wait_cleanup``.
    Incomplete settlement retains the clock and phase-wait patch until explicit
    attachment recovery. Cleanup errors remain visible without replacing an
    active scenario exception.
    """

    def __init__(self, api: ModuleType) -> None:
        self.api = api
        self.clock = ManualClock()
        self.action = Action(api)
        self.published, self.resume = threading.Event(), threading.Event()
        self.first, self.later = KeyboardInterrupt("first"), KeyboardInterrupt("later")
        self.results, self.join_defects, self.resumptions = [], [], []
        self.started, self.settled, self.alive, self.processes = [], None, (), ()

    def prepare(self) -> None:
        self.owner = launch(self.api, plan(self.api, self.action))
        real_publish = self.owner._publish

        def publish(complete: bool) -> None:
            real_publish(complete)
            self.published.set()
            resumed = self.resume.wait(1)
            # A publication that timed out here strands the continuation, so the
            # scenario records it even when the assertion below is not reached.
            self.resumptions.append(resumed)
            assert resumed

        self.owner._publish = publish
        self.caller = threading.Thread(
            target=lambda: self.results.append(self.owner.shutdown(primary=self.first))
        )
        self.merger = threading.Thread(
            target=lambda: self.results.append(self.owner.shutdown(primary=self.later))
        )
        self.merger_waiting = threading.Event()
        phase_wait = self.owner._phase_done.wait

        def wait(timeout: float | None = None) -> bool:
            if threading.current_thread() is self.merger:
                self.merger_waiting.set()
            return phase_wait(timeout)

        self.patch = mock.patch.object(self.owner._phase_done, "wait", wait)

    def settle(self) -> None:
        self.resume.set()
        defects = []
        for thread in self.started:
            try:
                thread.join(1)
            except BaseException as error:  # noqa: BLE001 - collect failures before joining other workers
                self.join_defects.append(f"{thread.name}: {error!r}")
                defects.append(error)
        try:
            self.settled = self.owner.wait_cleanup(1)
        except BaseException as error:  # noqa: BLE001 - report all settlement failures
            defects.append(error)
        self.alive = tuple(t.name for t in self.started if t.is_alive())
        self.processes = tuple(w.name for w in workers())
        if (
            self.settled is None
            or not self.settled.complete
            or self.alive
            or self.processes
        ):
            defects.append(AssertionError("publication scenario settlement incomplete"))
        _report_cleanup(defects)
        self.patches.close()

    def run(self, fail: Callable[[], None] | None = None) -> None:
        """Run to the resume barrier; ``fail`` runs before the merger starts."""
        with module_clock(self.api, self.clock):
            self.prepare()
            self.patches = ExitStack()
            with owner_waits(
                self,
                self.clock,
                watchdogs=("published", 1),
                settle=self.settle,
            ) as attachment:
                self.attachment = attachment
                self.patches.enter_context(self.patch)
                self.exercise(fail)

    def exercise(self, fail: Callable[[], None] | None) -> None:
        try:
            self.caller.start()
            self.started.append(self.caller)
            assert self.published.wait(1)
            if fail is not None:
                fail()
            self.merger.start()
            self.started.append(self.merger)
            assert self.merger_waiting.wait(1)
            self.resume.set()
            self.caller.join(1)
            self.merger.join(1)
        finally:
            self.resume.set()


@pytest.mark.own_process_time
def test_primary_merge_in_policy_publication_gap(api: ModuleType) -> None:
    scenario = PublicationGap(api)
    scenario.run()
    # Recorded inside the patched scope: no started thread and no unfinished
    # owner survives the phase-wait patch, and no join defect replaced the
    # scenario's own outcome.
    assert scenario.join_defects == [] and scenario.alive == ()
    assert scenario.processes == () and not workers()
    assert scenario.settled is not None
    assert scenario.resumptions == [True] and scenario.settled.complete
    first, later, results = scenario.first, scenario.later, scenario.results
    assert len(results) == 2
    assert all(r.failures[0].error is first for r in results)
    assert all(any(f.error is later for f in r.failures) for r in results)
    assert secondary(first) == []
    assert scenario.action.calls.count("start") == 1


@pytest.mark.own_process_time
def test_publication_gap_fault_before_merger_start_releases_started_threads(
    api: ModuleType,
) -> None:
    injected = RuntimeError("injected before the merger started")
    scenario = PublicationGap(api)

    def fail() -> Never:
        raise injected

    with pytest.raises(RuntimeError) as caught:
        scenario.run(fail=fail)
    assert caught.value is injected
    # The merger never started, so it was never joined; the started caller and
    # the owner still settled, and the cleanup path added no failure of its own.
    assert scenario.join_defects == [] and scenario.alive == ()
    assert scenario.started == [scenario.caller]
    # The publication barrier was released even though the scenario failed.
    assert scenario.resumptions == [True]
    assert scenario.settled is not None
    assert scenario.settled.complete
    assert scenario.processes == () and not workers()
    assert [r.failures[0].error for r in scenario.results] == [scenario.first]
    assert scenario.action.calls.count("start") == 1


@pytest.mark.own_process_time
@pytest.mark.parametrize("scenario_type", [StageClockScenario, PublicationGap])
@pytest.mark.parametrize("primary_type", [None, RuntimeError, KeyboardInterrupt])
@pytest.mark.parametrize("defect_kind", ["raise", "incomplete", "survivor"])
def test_scenario_retains_patches_until_explicit_recovery(
    api: ModuleType,
    scenario_type: type[StageClockScenario] | type[PublicationGap],
    primary_type: type[BaseException] | None,
    defect_kind: str,
) -> None:
    from types import SimpleNamespace

    from tests.clock_support import SettlementIncomplete

    scenario = scenario_type(api)
    primary = primary_type("scenario failure") if primary_type else None
    cleanup = OSError("settlement failure")
    original_settle = scenario.settle
    recovery = False
    calls = []
    release = threading.Event()
    observed = []

    def pending_worker() -> None:
        release.wait(5)
        observed.append(api.time.monotonic())

    survivor = threading.Thread(target=pending_worker)

    def settle() -> None:
        # Inject only at the cleanup boundary, not at scenario observations.
        if recovery:
            release.set()
            if survivor.ident is not None:
                survivor.join(1)
                assert not survivor.is_alive()
            return original_settle()
        calls.append("settle")
        real_wait = scenario.owner.wait_cleanup

        def wait(timeout: float) -> LifecycleResult | SimpleNamespace:
            calls.append("wait")
            if defect_kind == "raise":
                raise cleanup
            result = real_wait(timeout)
            if defect_kind == "incomplete":
                return SimpleNamespace(complete=False)
            return result

        with mock.patch.object(scenario.owner, "wait_cleanup", wait):
            if defect_kind == "survivor":
                survivor.start()
                with mock.patch(__name__ + ".workers", return_value=[survivor]):
                    return original_settle()
            return original_settle()

    scenario.settle = settle
    original_time, original_pause = api.time, api._policy_pause

    def fail() -> None:
        if primary is not None:
            raise primary

    try:
        with pytest.raises(primary_type or SettlementIncomplete) as caught:
            scenario.run(fail)
        if primary is not None:
            assert caught.value is primary
            assert any("settlement" in note for note in primary.__notes__)
        assert calls == ["settle", "wait"]
        assert not scenario.attachment.settled
        assert api.time is not original_time
        if scenario_type is StageClockScenario:
            assert api._policy_pause is not original_pause
        else:
            assert "wait" in vars(scenario.owner._phase_done)
        recovery = True
        scenario.attachment.settle_and_restore()
        assert scenario.attachment.settled and not workers()
        if defect_kind == "survivor":
            assert observed and observed[0] == scenario.clock.monotonic()
            assert not survivor.is_alive()
        assert api.time is original_time and api._policy_pause is original_pause
        assert "wait" not in vars(scenario.owner._phase_done)
        # A second recovery cannot overwrite patches installed after recovery.
        sentinel = object()
        with mock.patch.object(api, "time", sentinel):
            scenario.attachment.settle_and_restore()
            assert api.time is sentinel
    finally:
        recovery = True
        scenario.attachment.settle_and_restore()


@pytest.mark.own_process_time
@pytest.mark.parametrize("primary_type", [None, RuntimeError, KeyboardInterrupt])
def test_stage_shutdown_failure_still_attempts_settlement(
    api: ModuleType, primary_type: type[BaseException] | None
) -> None:
    from tests.clock_support import SettlementIncomplete

    scenario = StageClockScenario(api)
    primary = primary_type("scenario") if primary_type else None
    cleanup = OSError("shutdown")
    original_settle = scenario.settle
    waits = []
    recovery = False

    def settle() -> None:
        if recovery:
            return original_settle()
        real_wait = scenario.owner.wait_cleanup

        def wait(timeout: float) -> LifecycleResult:
            waits.append(timeout)
            return real_wait(timeout)

        with (
            mock.patch.object(scenario.owner, "shutdown", side_effect=cleanup),
            mock.patch.object(scenario.owner, "wait_cleanup", wait),
        ):
            return original_settle()

    scenario.settle = settle

    def fail() -> None:
        if primary is not None:
            raise primary

    try:
        with pytest.raises(primary_type or SettlementIncomplete) as caught:
            scenario.run(fail)
        if primary is not None:
            assert caught.value is primary
            assert any("shutdown" in note for note in primary.__notes__)
        assert waits == [1]
    finally:
        recovery = True
        scenario.attachment.settle_and_restore()
    assert not workers() and api.time is time


@pytest.mark.own_process_time
@pytest.mark.parametrize("primary_type", [None, RuntimeError, KeyboardInterrupt])
def test_publication_join_failure_does_not_skip_other_cleanup(
    api: ModuleType, primary_type: type[BaseException] | None
) -> None:
    from tests.clock_support import SettlementIncomplete

    scenario = PublicationGap(api)
    original_settle = scenario.settle
    primary = primary_type("scenario") if primary_type else None
    recovery = False
    attempted = []

    def settle() -> None:
        if recovery:
            return original_settle()
        real_wait = scenario.owner.wait_cleanup

        def wait(timeout: float) -> LifecycleResult:
            attempted.append("owner")
            return real_wait(timeout)

        # Include an independently joinable participant even on the early fault path.
        sibling = mock.Mock()
        sibling.name = "independent"
        sibling.is_alive.return_value = False
        scenario.started.append(sibling)
        with (
            mock.patch.object(scenario.caller, "join", side_effect=OSError("join")),
            mock.patch.object(scenario.owner, "wait_cleanup", wait),
        ):
            try:
                original_settle()
            finally:
                assert sibling.join.call_args == mock.call(1)
                scenario.started.remove(sibling)

    scenario.settle = settle

    def fail() -> None:
        if primary is not None:
            raise primary

    try:
        with pytest.raises(primary_type or SettlementIncomplete) as caught:
            scenario.run(fail)
        if primary is not None:
            assert caught.value is primary
        assert attempted == ["owner"] and scenario.resume.is_set()
        assert not scenario.attachment.settled
    finally:
        recovery = True
        scenario.attachment.settle_and_restore()
    assert not workers() and api.time is time


class Helper(Action):
    """A separately owned, default-policy auxiliary process."""

    def __init__(self, api: ModuleType, code: str) -> None:
        super().__init__(api)
        self.code = code
        self.owner = None

    def start(self, context: StopContext) -> None:
        super().start(context)
        remaining = context.deadline - time.monotonic()
        self.owner = self.api.OwnedProcess.launch(
            [sys.executable, "-c", self.code],
            grace_seconds=max(0.001, remaining / 3),
            deadline_seconds=max(0.001, remaining / 3),
        )

    def observe(self) -> ActionResult:
        if self.owner is None:
            return self.api.ActionResult(True, True)
        result = self.owner.cleanup_status
        failures = tuple(
            self.api.FailureInfo(f.error, f.kind, self.api.FailurePhase.ACTION)
            for f in result.failures
        )
        return self.api.ActionResult(result.complete, result.complete, failures)

    def cancel(self, deadline: float) -> None:
        super().cancel(deadline)
        # Nonblocking: the helper's own configured deadline drives cleanup.


@pytest.mark.real_process_time
@pytest.mark.parametrize("mode", ["drain", "no-drain", "expired"])
def test_stop_after_child_exit_respects_reader_drain(api, monkeypatch, mode):
    drain = mode != "no-drain"
    child = Child()
    child.returncode = 0
    reader_entered = threading.Event()
    release_reader = threading.Event()
    reads = iter((b"final output", b""))
    original_read = api.OwnedProcess._read_chunk
    original_pause = api._policy_pause

    def read(owner, index):
        if index == 0:
            reader_entered.set()
            if mode == "expired":
                assert owner._cancel.wait(2)
                return b""
            assert release_reader.wait(2)
            return next(reads)
        return original_read(owner, index)

    def pause(seconds):
        release_reader.set()
        original_pause(seconds)

    monkeypatch.setattr(api.OwnedProcess, "_read_chunk", read)
    monkeypatch.setattr(api, "_policy_pause", pause)
    with api.OwnedProcess.launch(
        ["child"],
        factory=lambda *args, **kwargs: child,
        grace_seconds=0.75,
        stop_policy=plan(
            api,
            cap=0.05 if mode == "expired" else 0.5,
            reserve=0.2,
            drain=drain,
            wait=True,
        ),
    ) as owner:
        try:
            assert reader_entered.wait(2)
            if not drain:
                # An explicit non-draining stop cancels before waiting at a stage.
                original_cancel = owner._cancel_readers_locked

                def cancel():
                    original_cancel()
                    release_reader.set()

                monkeypatch.setattr(owner, "_cancel_readers_locked", cancel)
            owner.shutdown()
            assert owner.wait_cleanup(2).complete
            result = owner.capture()
            assert result.returncode == 0
            assert dict(result.stream_outcomes)[api.ProcessStream.STDOUT] is (
                api.StreamOutcome.EOF if mode == "drain" else api.StreamOutcome.ABORTED
            )
            if mode == "expired":
                assert (
                    dict(result.stream_outcomes)[api.ProcessStream.STDERR]
                    is api.StreamOutcome.EOF
                )
            if mode == "drain":
                assert result.stdout == b"final output"
            assert owner.shutdown().complete
            assert child.stdout.attempts == child.stderr.attempts == 1
        finally:
            release_reader.set()


def test_draining_stop_outlives_pre_stop_child_exit_cutoff(
    api, monkeypatch, process_clock
):
    child = Child()
    child.returncode = 0
    grace = 0.35
    reader_polling = threading.Event()
    release_late_output = threading.Event()
    reads = iter(range(4))
    old_cutoff = process_clock.monotonic() + grace
    action = Action(api)

    def start(context):
        assert process_clock.monotonic() < old_cutoff < context.deadline
        late_write = old_cutoff + 0.01
        assert late_write < context.deadline
        process_clock.advance(
            late_write - process_clock.monotonic(),
            label="descendant writes during drain",
        )
        release_late_output.set()

    monkeypatch.setattr(action, "start", start)
    events = []
    results = []
    original_read = api.OwnedProcess._read_chunk

    def read(owner, index):
        if index != 0:
            return original_read(owner, index)
        match next(reads):
            case 0:
                return None  # A descendant still holds the write end.
            case 1:
                reader_polling.set()  # The reader has recorded child exit.
                assert release_late_output.wait(2)
                return None  # The poll crosses the old cutoff before delivering bytes.
            case 2:
                return b"descendant output"
            case _:
                return b""  # The descendant closes its write end.

    monkeypatch.setattr(api.OwnedProcess, "_read_chunk", read)
    with api.OwnedProcess.launch(
        ["child"],
        factory=lambda *args, **kwargs: child,
        grace_seconds=grace,
        stop_policy=plan(api, action, cap=0.25, reserve=0.08, drain=True, wait=True),
    ) as owner:
        assert reader_polling.wait(2)
        thread = threading.Thread(
            target=lambda: results.append(
                owner.stream(
                    lambda *chunk: events.append(("chunk", *chunk)),
                    on_stream_end=lambda *end: events.append(("end", *end)),
                )
            )
        )
        thread.start()
        try:
            process_clock.advance(0.2, label="request shutdown before the old cutoff")
            assert process_clock.monotonic() < old_cutoff
            assert owner.returncode == 0
            assert not owner._stopped[0].is_set()
            assert owner.shutdown().complete
        finally:
            release_late_output.set()
            thread.join(2)
        assert not thread.is_alive()
        stdout = api.ProcessStream.STDOUT
        assert [event for event in events if event[1] is stdout] == [
            ("chunk", stdout, b"descendant output"),
            ("end", stdout, api.StreamOutcome.EOF),
        ]
        assert dict(results[0].stream_outcomes)[stdout] is api.StreamOutcome.EOF
        assert owner.shutdown().complete
        assert child.stdout.attempts == child.stderr.attempts == 1


@pytest.mark.real_process_time
def test_stream_delivers_buffered_chunks_before_known_eof(api, monkeypatch):
    child = Child()
    child.returncode = 0
    reads = iter((b"first", b"last", b""))
    monkeypatch.setattr(child.stdout, "read", lambda size: next(reads))
    events = []
    with launch(api, plan(api, drain=True, wait=True), child) as owner:
        assert owner._stopped[0].wait(2)
        result = owner.stream(
            lambda *chunk: events.append(("chunk", *chunk)),
            on_stream_end=lambda *end: events.append(("end", *end)),
        )
    stdout = api.ProcessStream.STDOUT
    assert result.returncode == 0
    assert [event for event in events if event[1] is stdout] == [
        ("chunk", stdout, b"first"),
        ("chunk", stdout, b"last"),
        ("end", stdout, api.StreamOutcome.EOF),
    ]


@pytest.mark.real_process_time
def test_shutdown_delivers_queued_chunks_before_stream_end(api, monkeypatch):
    child = Child()
    child.returncode = 0
    callback_entered = threading.Event()
    release_callback = threading.Event()
    full_during_stop = threading.Event()
    events = []
    results = []
    expected = [f"{i:03d}".encode() for i in range(60)]
    reads = iter((*expected, b""))
    original_read = api.OwnedProcess._read_chunk

    def read(owner, index):
        if index != 0:
            return original_read(owner, index)
        chunk = next(reads)
        if chunk != expected[0]:
            assert owner._stop.wait(2)
        return chunk

    def receive(stream, chunk):
        events.append(("chunk", stream, chunk))
        if chunk == expected[0]:
            callback_entered.set()
            assert full_during_stop.wait(2)
            assert release_callback.wait(2)

    monkeypatch.setattr(api.OwnedProcess, "_read_chunk", read)
    with api.OwnedProcess.launch(
        ["child"],
        factory=lambda *args, **kwargs: child,
        grace_seconds=0.75,
        stop_policy=plan(api, cap=0.5, reserve=0.2, drain=True, wait=True),
    ) as owner:
        put = owner._output.put_nowait

        def put_observed(item):
            try:
                put(item)
            except queue.Full:
                full_during_stop.set()
                raise

        pause = api._policy_pause

        def pause_observed(seconds):
            if full_during_stop.is_set():
                release_callback.set()
            pause(seconds)

        monkeypatch.setattr(owner._output, "put_nowait", put_observed)
        monkeypatch.setattr(api, "_policy_pause", pause_observed)
        thread = threading.Thread(
            target=lambda: results.append(
                owner.stream(
                    receive, on_stream_end=lambda *end: events.append(("end", *end))
                )
            )
        )
        thread.start()
        try:
            assert callback_entered.wait(2)
            assert owner.shutdown().complete
        finally:
            release_callback.set()
            thread.join(2)
        assert not thread.is_alive()
        assert full_during_stop.is_set()
        assert results[0].returncode == 0
        stdout = api.ProcessStream.STDOUT
        assert [event for event in events if event[1] is stdout] == [
            *(("chunk", stdout, chunk) for chunk in expected),
            ("end", stdout, api.StreamOutcome.EOF),
        ]
        assert child.stdout.attempts == child.stderr.attempts == 1


@pytest.mark.sleepy
@pytest.mark.parametrize("code", ["import time; time.sleep(10)", "raise SystemExit(7)"])
@pytest.mark.real_process_time
def test_real_pipe_helper_drain_and_fallback(api: ModuleType, code: str) -> None:
    helper = Helper(api, code)
    policy = plan(api, helper, cap=0.15, reserve=0.15, drain=True, wait=True)
    owner = api.OwnedProcess.launch(
        [
            sys.executable,
            "-c",
            "import sys,time; print('ready',flush=True); time.sleep(.04); "
            "sys.stdout.write('x'*100000);sys.stdout.flush();sys.stderr.write('y'*100000);sys.stderr.flush();time.sleep(10)",
        ],
        stop_policy=policy,
        grace_seconds=0.4,
        capture_limit=128,
    )
    try:
        result = owner.shutdown()
        assert owner.wait_cleanup(1).complete
        assert bytes(owner._tails[0]) == b"x" * 128
        assert bytes(owner._tails[1]) == b"y" * 128
        assert result.complete
        assert helper.owner is not None
        assert helper.owner.wait_cleanup(1).complete
        assert not workers()
    finally:
        owner.shutdown()
        owner.wait_cleanup(1)
        if helper.owner:
            helper.owner.shutdown()
            helper.owner.wait_cleanup(1)


@pytest.mark.sleepy
@pytest.mark.real_process_time
def test_drain_without_consumer_does_not_stall_full_spool(api: ModuleType) -> None:
    action = Action(api)
    owner = api.OwnedProcess.launch(
        [
            sys.executable,
            "-c",
            "import os,time;os.write(1,b'a'*3000000);os.write(2,b'b'*3000000);time.sleep(10)",
        ],
        stop_policy=plan(api, action, cap=0.25, reserve=0.1, drain=True, wait=True),
        grace_seconds=0.4,
        capture_limit=64,
    )
    result = owner.shutdown()
    assert result.complete
    assert bytes(owner._tails[0]) == b"a" * 64 and bytes(owner._tails[1]) == b"b" * 64
    assert owner._output.qsize() <= 32
    assert not workers()


@pytest.mark.sleepy
@pytest.mark.parametrize("fault", ["startup", "reader"])
@pytest.mark.real_process_time
def test_real_pipe_faults_keep_reader_barrier_and_independent_action(
    api: ModuleType, fault: str
) -> None:
    action = Action(api)
    error = OSError("reader setup")
    seam = "_start_reader" if fault == "startup" else "_read_chunk"
    original = getattr(api.OwnedProcess, seam)

    def fail(self: OwnedProcess, index: int) -> bytes | None:
        if index == 1:
            raise error
        return original(self, index)

    with mock.patch.object(api.OwnedProcess, seam, fail):
        if fault == "startup":
            owner = api.OwnedProcess.launch(
                [sys.executable, "-c", "import time;time.sleep(10)"],
                stop_policy=plan(api, action),
                grace_seconds=0.08,
            )
            assert owner.capture().lifecycle.failures[0].error is error
            assert owner.wait_cleanup(1).complete
        else:
            owner = api.OwnedProcess.launch(
                [sys.executable, "-c", "import time;time.sleep(10)"],
                stop_policy=plan(api, action),
                grace_seconds=0.08,
            )
            assert action.started.wait(1)
            assert owner.wait_cleanup(1).complete
            assert all(owner._safe(i) for i in range(2))
    assert action.calls.count("start") == 1
    assert not workers()
