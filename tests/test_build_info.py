"""Inspection contracts for the actual entry points of an exact installed wheel."""

import errno
import json
import os
import sys
from pathlib import Path

import pytest

from footman import _build_record
from tests.acceptance_build_support import clean_environment, command
from tests.acceptance_filesystem_faults import RecordingOps
from tests.dispatcher_harness import GitFixture, read_bytes, write_bytes
from tests.test_build_provenance import (
    RECORD,
    _build,
    _checkout,
    _descriptor_fault,
    _expected_fields,
    _invoke,
    _record,
    _source,
)

# A test-owned interpreter observer, independent of Footman's parser and reader.
_AUDIT = b"""\
import os
import sys


def forbid_external_work(event, args):
    prohibited = event in {'socket.bind', 'socket.connect', 'subprocess.Popen',
                           'os.exec', 'os.system', 'os.posix_spawn'}
    if event == 'open' and isinstance(args[0], (str, bytes)):
        path = os.fsdecode(args[0]); parts = path.split(os.sep)
        prohibited = path.endswith('.toml') or '.git' in parts
    if prohibited:
        os.write(2, ('inspection performed external work: ' + event + '\\n').encode())
        os._exit(91)

sys.addaudithook(forbid_external_work)
sys.footman_test_audit_active = True
"""


@pytest.fixture
def inspection_installation(tmp_path):
    def install(kind):
        if kind == "known":
            git = _checkout(tmp_path / "source")
            source = git.path
            expected = _expected_fields(git, dirty=True)
            _invoke(["uv", "build"], source)
            (wheel,) = (source / "dist").glob("*.whl")
            external_wheel = tmp_path / wheel.name
            wheel.rename(external_wheel)
            wheel = external_wheel
        else:
            source = _source(tmp_path / "source")
            expected = {"commit": "unknown"}
            wheel = _build(source, tmp_path / "unknown-wheel")
        record, version = _record(wheel)
        assert record == expected | {"version": version}
        source.rename(tmp_path / "source-no-longer-at-build-path")
        assert not source.exists()
        cwd = GitFixture.create(tmp_path / "unrelated").path
        venv = tmp_path / "installed"
        interpreter = venv / "bin/python"
        wheelhouse = os.environ.get("FOOTMAN_DEPLOY_TEST_WHEELHOUSE")
        assert wheelhouse, "provision the deployment test wheelhouse (docs/testing.md)"
        env = clean_environment()
        _invoke(["uv", "venv", "--python", sys.executable, venv], cwd, env)
        _invoke(
            [
                "uv",
                "pip",
                "install",
                "--offline",
                "--no-index",
                "--find-links",
                wheelhouse,
                "--python",
                interpreter,
                wheel,
            ],
            cwd,
            env,
        )
        site = Path(
            os.fsdecode(
                _invoke(
                    [
                        interpreter,
                        "-c",
                        "import sysconfig; print(sysconfig.get_path('purelib'))",
                    ],
                    cwd,
                    env,
                )
            ).strip()
        )
        assert site.is_relative_to(venv)
        resource = site / RECORD
        assert json.loads(read_bytes(resource)) == record
        write_bytes(site / "sitecustomize.py", _AUDIT)
        _invoke(
            [interpreter, "-c", "import sys; assert sys.footman_test_audit_active"],
            cwd,
            env,
        )
        return venv, resource, cwd, env, record

    return install


def _inspect(installation, entry, *args):
    venv, _, cwd, env, _ = installation
    prefix = (
        [venv / "bin/footman"]
        if entry == "console"
        else [venv / "bin/python", "-m", "footman"]
    )
    result = command(
        [*prefix, "--build-info", *args], cwd=cwd, env=env, timeout_seconds=15
    )
    assert result["status"] != 91, result
    assert b"inspection performed external work" not in result["stderr"], result
    return result


@pytest.mark.parametrize("entry", ["console", "module"])
@pytest.mark.parametrize("kind", ["known", "unknown"])
def test_reports_the_selected_installed_wheel(inspection_installation, kind, entry):
    installation = inspection_installation(kind)
    result = _inspect(installation, entry)
    assert result["status"] == 0, result
    assert result["stderr"] == b"", result
    (line,) = result["stdout"].splitlines()
    assert json.loads(line) == installation[-1]


@pytest.mark.parametrize("entry", ["console", "module"])
def test_missing_record_refuses_provenance_without_fallback(
    inspection_installation, entry
):
    installation = inspection_installation("known")
    installation[1].unlink()
    result = _inspect(installation, entry)
    assert result["status"] != 0, result
    assert result["stdout"] == b"", result
    assert b"installed build provenance" in result["stderr"], result


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(b'{"version":"0.1.0",', id="truncated-json"),
        pytest.param(b"\xff", id="invalid-utf8"),
        pytest.param(b'["0.1.0", "unknown"]', id="not-object"),
        pytest.param(b'{"version":1,"commit":"unknown"}', id="non-string-version"),
        pytest.param(
            b'{"version":"not-a-version","commit":"unknown"}', id="invalid-version"
        ),
        pytest.param(b'{"version":"0.1.0","commit":"000abc"}', id="short-commit"),
        pytest.param(
            b'{"version":"0.1.0","commit":"unknown","source":"working-tree"}',
            id="unknown-with-marker",
        ),
        pytest.param(
            b'{"version":"0.1.0","commit":"' + b"f" * 40 + b'","source":"dirty"}',
            id="invalid-source-marker",
        ),
        pytest.param(b'{"commit":"unknown"}', id="missing-version"),
        pytest.param(b'{"version":"0.1.0"}', id="missing-commit"),
        pytest.param(
            b'{"version":"0.1.0","version":"0.1.0","commit":"unknown"}',
            id="duplicate-field",
        ),
        pytest.param(
            b'{"version":"0.1.0","commit":"unknown"}' + b" " * 4096, id="oversize"
        ),
    ],
)
def test_damaged_record_content_is_refused_without_fallback(
    inspection_installation, payload
):
    installation = inspection_installation("unknown")
    write_bytes(installation[1], payload)
    result = _inspect(installation, "console")
    assert result["status"] != 0 and result["stdout"] == b"", result
    assert b"installed build provenance" in result["stderr"], result
    assert read_bytes(installation[1]) == payload


@pytest.mark.parametrize("entry", ["console", "module"])
def test_present_directory_is_not_a_readable_record(inspection_installation, entry):
    installation = inspection_installation("unknown")
    resource = installation[1]
    resource.unlink()
    resource.mkdir()
    result = _inspect(installation, entry)
    assert result["status"] != 0 and result["stdout"] == b"", result
    assert b"installed build provenance" in result["stderr"], result
    assert resource.is_dir() and list(resource.iterdir()) == []


@pytest.mark.parametrize("failure", ["close", "read-close", "interrupt-close"])
def test_installed_record_read_settles_descriptor_before_reporting(
    tmp_path, monkeypatch, failure
):
    path = tmp_path / "build-info.json"
    payload = b'{"commit":"unknown","version":"0.1.0"}'
    write_bytes(path, payload)
    faults = [_descriptor_fault(path, "close", "os_error")]
    if failure != "close":
        faults.append(
            _descriptor_fault(
                path,
                "read",
                "interrupt" if failure == "interrupt-close" else "os_error",
            )
        )
    ops = RecordingOps(faults)
    monkeypatch.setattr(_build_record, "_OPS", ops)
    with pytest.raises(
        KeyboardInterrupt if failure == "interrupt-close" else OSError
    ) as failed:
        _build_record._read_wheel_payload(path)
    if failure != "interrupt-close":
        assert failed.value.errno == (errno.ENOSPC if failure == "close" else errno.EIO)
    if failure != "close":
        (secondary,) = failed.value._transaction_secondary
        assert secondary.errno == errno.ENOSPC
    assert sorted(ops.fired) == list(range(len(faults))) and not ops.borrowed
    assert [e["outcome"] for e in ops.events if e["operation"] == "close"] == [
        "released_then_failed"
    ]
    assert _build_record._read_wheel_payload(path) == payload
    assert [e["outcome"] for e in ops.events if e["operation"] == "close"] == [
        "released_then_failed",
        "released",
    ]
    assert not ops.borrowed


def test_build_info_refuses_config_instead_of_loading_it(inspection_installation):
    installation = inspection_installation("unknown")
    result = _inspect(
        installation, "console", "--config", installation[2] / "absent.toml"
    )
    assert result["status"] == 2 and not result["stdout"], result
    assert b"--config" in result["stderr"] and b"--build-info" in result["stderr"]
