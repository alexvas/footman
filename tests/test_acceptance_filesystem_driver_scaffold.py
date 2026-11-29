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


def test_readback_replacement_waits_for_eof_and_fires_once(tmp_path):
    evidence, original, replacement = (
        tmp_path / name for name in ("evidence", "original", "replacement")
    )
    for path, payload in (
        (evidence, b"two chunks"),
        (original, b"old"),
        (replacement, b"new"),
    ):
        p.write(path, payload)
    fault = _fault(evidence, "read", "replace_after_readback")
    fault["parameters"] = {
        "destination_path": str(original),
        "replacement_path": str(replacement),
    }
    ops = RecordingOps([fault])
    label = "readback replacement fixture"
    with OwnedDescriptor(
        ops, ops.openat(None, str(evidence), os.O_RDONLY), label=label
    ) as owner:
        assert ops.read(owner.fd, 0) == b""
        assert ops.read(owner.fd, 4) == b"two "
        assert ops.read(owner.fd, 6) == b"chunks"
        assert ops.fired == [] and p.read(original) == b"old"
        assert ops.read(owner.fd, 1) == b""
        assert ops.fired == [0] and p.read(original) == b"new"
        assert ops.read(owner.fd, 1) == b""
        assert ops.fired == [0]
    owner.close()
    assert not ops.borrowed
    assert len([event for event in ops.events if event["operation"] == "close"]) == 1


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


@pytest.mark.parametrize(
    "alias", ["source-destination", "source-request", "destination-request"]
)
def test_readback_replacement_rejects_hardlinks_before_entry(tmp_path, alias):
    repo = Path(__file__).resolve().parents[1]
    root, scratch = tmp_path / "checkout", tmp_path / "scratch"
    (root / "dist").mkdir(parents=True)
    (root / "scripts").mkdir()
    scratch.mkdir()
    marker = scratch / "entry-invoked"
    p.write(
        root / "scripts/verify_host_acceptance.py",
        (
            "from pathlib import Path\nfrom tests import mcp_provenance as p\n"
            f"p.write(Path({str(marker)!r}), b'entry imported')\n"
        ).encode(),
    )
    request = scratch / "request.json"
    observation = scratch / "observation.json"
    destination = root / "dist/footman-0.1.0.tar.gz"
    source = scratch / "replacement"
    target = (
        scratch
        / "orchestrator-results/01950000000070008000000000000001/dist-preparation-before.json"
    )
    fault = _fault(target, "read", "replace_after_readback")
    fault["parameters"] = {
        "destination_path": str(destination),
        "replacement_path": str(source),
    }
    p.write(
        request,
        p.canonical(
            {
                "schema_version": 1,
                "entry": "orchestrator",
                "prepared_root": str(root),
                "scratch_root": str(scratch),
                "argv": ["fixture:local"],
                "faults": [fault],
            }
        ),
    )
    if alias == "source-destination":
        p.write(source, b"shared inode")
        os.link(source, destination)
    elif alias == "source-request":
        os.link(request, source)
        p.write(destination, b"original artifact")
    else:
        os.link(request, destination)
        p.write(source, b"replacement artifact")
    paths = (request, source, destination)

    def snapshot():
        records = []
        for path in paths:
            info = path.stat()
            records.append((info.st_dev, info.st_ino, info.st_nlink, p.read(path)))
        return records

    before = snapshot()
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
    assert not marker.exists()
    assert snapshot() == before
    assert not target.parent.parent.exists() and not observation.exists()
    assert result["status"] == 1, result
    assert (
        b"readback replacement aliases source, destination or request"
        in result["stderr"]
    )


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
