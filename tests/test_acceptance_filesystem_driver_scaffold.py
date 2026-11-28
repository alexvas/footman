"""P6 pre-RED controls of the filesystem driver transport and borrowed seam."""

import errno
import json
import os
import sys
from pathlib import Path

import pytest

from footman.filesystem.descriptors import OwnedDescriptor
from tests import mcp_provenance as p
from tests import mcp_wheel_support as wheel
from tests.acceptance_filesystem_faults import RecordingOps


@pytest.mark.parametrize("entry_status", [0, 23, None])
def test_observation_failure_preserves_entry_authority(tmp_path, entry_status):
    from tests.acceptance_filesystem_driver import _publish_status

    destination = tmp_path / "existing.json"
    p.write(destination, b"unchanged")
    interruption = (
        KeyboardInterrupt("entry interrupted") if entry_status is None else None
    )
    attempts = []

    def publish():
        attempts.append(True)
        p.write_observation(destination, b"forbidden duplicate publication")

    if interruption is not None:
        with pytest.raises(KeyboardInterrupt) as caught:
            _publish_status(entry_status, interruption, publish)
        assert caught.value is interruption
        (secondary,) = interruption._transaction_secondary
        assert isinstance(secondary, FileExistsError)
    elif entry_status == 0:
        with pytest.raises(FileExistsError):
            _publish_status(entry_status, None, publish)
    else:
        assert _publish_status(entry_status, None, publish) == entry_status
    assert attempts == [True]
    assert p.read(destination) == b"unchanged"


def _fault(path, operation, effect="os_error"):
    return {
        "target": str(path),
        "operation": operation,
        "occurrence": 1,
        "effect": effect,
        "parameters": {"errno": errno.EIO} if effect == "os_error" else {},
    }


def assert_adapter_leaves_release_authority_with_each_owner(tmp_path, failure):
    target = tmp_path / "observed"
    sibling = tmp_path / "independent"
    for path in (target, sibling):
        p.write(path, b"fixture")
    faults = [_fault(target, "close")]
    if failure != "close":
        faults.append(
            _fault(
                target,
                "read",
                "interrupt" if failure == "interrupt-close" else "os_error",
            )
        )
    ops = RecordingOps(faults)
    label = "adapter lifecycle fixture"
    with OwnedDescriptor(
        ops, ops.openat(None, str(sibling), os.O_RDONLY), label=label
    ) as independent:
        owner = OwnedDescriptor(
            ops, ops.openat(None, str(target), os.O_RDONLY), label=label
        )
        expected = KeyboardInterrupt if failure == "interrupt-close" else OSError
        with pytest.raises(expected) as caught, owner:
            ops.read(owner.fd, 1)
        if failure != "close":
            assert str(target) in str(caught.value)
            (secondary,) = caught.value._transaction_secondary
            assert isinstance(secondary, OSError)
        else:
            assert caught.value.errno == errno.EIO
        owner.close()
        assert ops.read(independent.fd, 7) == b"fixture"
    assert not ops.borrowed
    assert [
        event["outcome"] for event in ops.events if event["operation"] == "close"
    ] == ["released_then_failed", "released"]
    assert sorted(ops.fired) == list(range(len(faults)))


@pytest.mark.parametrize("failure", ["close", "read-close", "interrupt-close"])
def test_adapter_leaves_release_authority_with_each_owner(tmp_path, failure):
    assert_adapter_leaves_release_authority_with_each_owner(tmp_path, failure)


@pytest.mark.parametrize(
    "entry",
    [
        "results_read",
        "results_inventory",
        "orchestrator",
        "build_helper",
        "host_runner",
        "invalid",
    ],
)
def test_external_driver_bootstrap_and_publication(tmp_path, entry):
    assert_external_entry(tmp_path, entry)


@pytest.mark.parametrize(
    ("entry", "output", "collision"),
    [
        ("build_helper", "m.json/trace.json", "observation"),
        ("build_helper", "m-operation.json", "observation"),
        ("build_helper", "m-build-stdout.txt", "observation"),
        ("build_helper", "m-build-stderr.txt", "observation"),
        ("host_runner", "runner/report.json", "observation"),
        ("host_runner", "runner-workspace/pytest.xml", "observation"),
        ("build_helper", "m-build-stdout.txt", "request"),
    ],
)
def test_driver_rejects_evidence_at_derived_entry_output(
    tmp_path, entry, output, collision
):
    repo = Path(__file__).resolve().parents[1]
    root = tmp_path / "checkout"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    if entry == "build_helper":
        script = scripts / "build_acceptance_wheel.py"
        argv = ["--manifest", str(scratch / "m.json")]
    else:
        script = scripts / "run_host_acceptance.py"
        argv = [
            "--wheel",
            str(scratch / "input.whl"),
            "--source-identity",
            str(scratch / "input.json"),
            "--image",
            "a" * 12,
            "--evidence",
            str(scratch / "runner"),
        ]
    # The selected entry exposes an invocation through disposable writes only.
    p.write(
        script,
        (
            "from pathlib import Path\n"
            "from tests import mcp_provenance as p\n"
            "Tooling = PosixDescriptorOps = object\n"
            "def main(argv):\n"
            f"    p.write(Path({str(root / 'artifact.whl')!r}), b'artifact')\n"
            f"    p.write(Path({str(scratch / 'entry-evidence.json')!r}), b'evidence')\n"
            "    return 0\n"
        ).encode(),
    )
    request = scratch / output if collision == "request" else tmp_path / "request.json"
    observation = (
        scratch / output if collision == "observation" else scratch / "trace.json"
    )
    request_bytes = p.canonical(
        {
            "schema_version": 1,
            "entry": entry,
            "prepared_root": str(root),
            "scratch_root": str(scratch),
            "argv": argv,
            "faults": [],
        }
    )
    p.write(request, request_bytes)
    result = wheel.command(
        [
            sys.executable,
            "-P",
            "tests/acceptance_filesystem_driver.py",
            "--request",
            str(request),
            "--observation",
            str(observation),
        ],
        cwd=repo,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        timeout_seconds=20,
    )
    assert not (root / "artifact.whl").exists()
    assert p.read(request) == request_bytes
    assert list(scratch.iterdir()) == ([request] if collision == "request" else [])
    assert result["status"] == 1, result
    assert f"{collision} collides with entry output".encode() in result["stderr"]


def test_driver_reaps_interrupted_real_entry(tmp_path):
    assert_external_entry(tmp_path, "host_runner", interrupt=True)


def assert_external_entry(tmp_path, entry, *, interrupt=False):
    root = Path(__file__).resolve().parents[1]
    scratch = tmp_path / "scratch"
    run = scratch / "run"
    run.mkdir(parents=True)
    report = run / "report.json"
    p.write(
        report,
        p.canonical(
            {
                "schema_version": 1,
                "state": "final",
                "success": True,
                "run_id": "run",
                "repository_root": str(root),
            }
        ),
    )
    request = tmp_path / "request.json"
    destination = tmp_path / "observation.json"
    argv = [str(run if entry == "results_inventory" else report)]
    faults = []
    if entry == "orchestrator":
        argv = ["fixture:local"]
    elif entry == "build_helper":
        # Existing manifest refuses build before any tool can run. The helper's
        # operation-evidence path still traverses its selected adapter.
        argv = ["--manifest", str(report)]
        faults = [_fault(run, "openat")]
    elif entry == "host_runner":
        argv = [
            "--wheel",
            str(scratch / "missing.whl"),
            "--source-identity",
            str(report),
            "--image",
            "a" * 12,
            "--evidence",
            str(scratch / "runner"),
        ]
        faults = [_fault(scratch, "openat", "interrupt" if interrupt else "os_error")]
    p.write(
        request,
        p.canonical(
            {
                "schema_version": 1,
                "entry": entry,
                "prepared_root": str(root),
                "scratch_root": str(scratch),
                "argv": argv,
                "faults": faults,
            }
        ),
    )
    # Existing CLI prerequisite must stop the real script before any build or
    # Docker invocation. The absolute Python path still identifies the child.
    result = wheel.command(
        [
            sys.executable,
            "-P",
            "tests/acceptance_filesystem_driver.py",
            "--request",
            str(request),
            "--observation",
            str(destination),
        ],
        cwd=root,
        env={**os.environ, "PATH": str(scratch)},
        timeout_seconds=20,
    )
    if entry == "invalid":
        assert result["status"] == 1
        assert b"unknown driver entry" in result["stderr"]
        assert not destination.exists()
        return
    expected = {
        "orchestrator": 127,
        "build_helper": 1,
        "host_runner": 130 if interrupt else 1,
        "results_read": 0,
        "results_inventory": 0,
    }[entry]
    assert result["status"] == expected, result["stderr"]
    record = json.loads(p.read(destination))
    assert record["entry"] == entry
    if entry == "host_runner":
        assert record["entry_status"] is None
        assert record["entry_error"] is not None
        if interrupt:
            assert record["entry_error"]["type"] == "KeyboardInterrupt"
        assert not (scratch / "runner-workspace").exists()
    else:
        assert record["entry_status"] == expected
        assert record["entry_error"] is None
    assert record["faults_fired"] == ([0] if faults else [])
    assert not (scratch / "orchestrator-results").exists()
