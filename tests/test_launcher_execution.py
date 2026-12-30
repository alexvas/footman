"""Execution argv, retained stream bytes and staged-source copy contracts."""

import os
import stat

import pytest

from footman.process import ProcessStream
from tests.dispatcher_harness import read_bytes
from tests.launcher_case_support import ID, IMAGE, config, dispatch, source, steps

__all__ = ["source"]


@pytest.mark.sleepy
@pytest.mark.parametrize("executable", ["tool", "./wrapper"])
def test_dev_exec_image_and_wrapper_argv(tmp_path, source, executable):
    cfg = config(command_argv=(executable, "two words", "; $literal"))
    run, sequence, _, _ = dispatch(tmp_path, source, cfg=cfg)
    assert run.container_id == ID
    assert run.observed_image_id == IMAGE
    assert run.config.image_id == "d9e853e87e55"
    assert len(sequence.calls()) == 5
    assert all(p[1]["capture_limit"] == 0 for p in sequence.parameters)
    deadlines = [
        options["deadline_seconds"]
        for _, options in sequence.parameters
        if "deadline_seconds" in options
    ]
    assert len(deadlines) == 4
    assert sequence.parameters[3][1]["deadline_monotonic"] == run._deadline
    assert all(a > b for a, b in zip(deadlines, deadlines[1:], strict=False))
    assert (
        sum(p[1]["grace_seconds"] for p in sequence.parameters)
        <= cfg.cleanup_grace_seconds
    )
    assert (
        "-i" not in sequence.parameters[-1][0]
        and "-t" not in sequence.parameters[-1][0]
    )


@pytest.mark.sleepy
@pytest.mark.parametrize("status", [0, 1, 126, 127])
def test_dev_exec_status_and_streams(tmp_path, source, status):
    script = steps(source)
    script[0]["stderr"] = b"startup diagnostic\xff"
    script[-1].update(
        status=status,
        stdout=b"command out\x00",
        stderr=b"command err\xff",
        stdout_repeat=20000,
        stderr_repeat=20000,
    )
    run, _, startup, command = dispatch(tmp_path, source, script)
    assert run.command_result.returncode == status
    assert bytes(command[ProcessStream.STDOUT]) == script[-1]["stdout"] * 20000
    assert bytes(command[ProcessStream.STDERR]) == script[-1]["stderr"] * 20000
    assert bytes(startup[ProcessStream.STDERR]) == script[0]["stderr"]
    assert bytes(startup[ProcessStream.STDOUT]) == (ID + "\n").encode()


@pytest.mark.sleepy
@pytest.mark.parametrize(
    "reason",
    [
        "user unavailable",
        "cwd unavailable",
        "executable unavailable",
        "permission denied",
    ],
)
def test_nonroot_prerequisite_error_status(tmp_path, source, reason):
    cfg = config(user="worker")
    script = steps(source, cfg)
    script[-1:-1] = [
        {
            "argv": ["docker", "exec", "-u", "worker", ID, "id", "-u"],
            "stdout": b"1000\n",
        },
        {
            "argv": ["docker", "exec", "-u", "worker", ID, "id", "-g"],
            "stdout": b"1000\n",
        },
        {
            "argv": [
                "docker",
                "exec",
                "-u",
                "root",
                ID,
                "chown",
                "-h",
                "-R",
                "-P",
                "--",
                "+1000:+1000",
                cfg.container_snapshot_directory,
            ]
        },
    ]
    script[-1].update(status=126, stderr=reason.encode())
    run, seq, _, command = dispatch(tmp_path, source, script, cfg)
    assert run.command_result.returncode == 126
    assert bytes(command[ProcessStream.STDERR]) == reason.encode()
    assert seq.parameters[-1][0][3] == "worker"


@pytest.mark.sleepy
@pytest.mark.parametrize(
    ("user", "branch"),
    [
        ("123", "nonroot"),
        (123, "nonroot"),
        ("000123", "nonroot"),
        ("worker:staff", "nonroot"),
        (None, "named-root"),
        ("root", "named-root"),
        ("+0", "named-root"),
        ("-0", "named-root"),
        ("٠", "named-root"),
        ("0:", "named-root"),
        ("0:staff:other", "named-root"),
        ("0:2147483648", "named-root"),
        (0, "numeric-root"),
        ("0", "numeric-root"),
        ("000", "numeric-root"),
        ("0:0", "numeric-root"),
        ("0:staff", "numeric-root"),
    ],
)
def test_snapshot_ownership_branch(tmp_path, source, user, branch):
    from footman.configuration import load_configuration
    from tests.mcp_contract_support import configuration

    destination = "/workspace/literal space:\n$dir;"
    _, path = configuration(
        tmp_path,
        port=8765,
        extra_fields={
            **({} if user is None else {"user": user}),
            "container_snapshot_directory": destination,
            "working_directory": "subdir",
        },
    )
    cfg = load_configuration(path)
    user = "root" if user is None else str(user)
    assert cfg.user == user
    script = steps(source, cfg)
    uid = ["docker", "exec", "-u", user, ID, "id", "-u"]
    gid = ["docker", "exec", "-u", user, ID, "id", "-g"]
    chown = [
        "docker",
        "exec",
        "-u",
        "root",
        ID,
        "chown",
        "-h",
        "-R",
        "-P",
        "--",
        "+271:+392",
        destination,
    ]
    preparation = [
        ("resolve-exec-uid", uid, b"000271\n" if branch == "nonroot" else b"0\n"),
        ("resolve-exec-gid", gid, b"392\n"),
        ("prepare-snapshot-ownership", chown, b""),
    ][: {"numeric-root": 0, "named-root": 1, "nonroot": 3}[branch]]
    script[-1:-1] = [
        {"argv": argv, "stdout": stdout, "observe_if_called": True}
        for _, argv, stdout in preparation
    ]

    def host_metadata():
        return {
            path: (info.st_uid, info.st_gid, info.st_mode)
            for path in (source.path, *source.path.iterdir())
            for info in (path.lstat(),)
        }

    before = host_metadata()
    run, seq, _, _ = dispatch(tmp_path, source, script, cfg)
    assert host_metadata() == before
    assert run.command_result.returncode == 0
    assert seq.calls()[-1]["argv"] == script[-1]["argv"][1:]
    assert [r["argv"] for r in seq.calls()[4:-1]] == [a[1:] for _, a, _ in preparation]
    assert [op.name for op in run.infrastructure_operations[3:]] == [
        name for name, _, _ in preparation
    ]
    for op, (_, argv, _) in zip(
        run.infrastructure_operations[3:], preparation, strict=True
    ):
        assert op.argv == tuple(argv) and op.result.returncode == 0
    for _, options in seq.parameters[4:-1]:
        assert options["deadline_monotonic"] == run._deadline
        assert options["stdin_mode"] == "closed"


@pytest.mark.sleepy
def test_dev_snapshot_copy_identity(tmp_path, source):
    assert read_bytes(source.path / "payload") == b"staged\n"
    assert (source.path / "wrapper").stat().st_mode & 0o777 == 0o755
    assert (source.path / "link").is_symlink()
    assert os.readlink(source.path / "link") == "payload"
    assert not (source.path / ".git").exists()

    def host_metadata():
        return {
            path.relative_to(source.path): (
                info.st_uid,
                info.st_gid,
                stat.S_IMODE(info.st_mode),
            )
            for path in (source.path, *source.path.iterdir())
            for info in (path.lstat(),)
        }

    before = host_metadata()
    script = steps(source)
    script[3]["observe_copy_stdin"] = True
    run, sequence, _, _ = dispatch(tmp_path, source, script=script)
    assert host_metadata() == before
    assert all(
        (entry["uid"], entry["gid"]) == (0, 0)
        for entry in sequence.calls()[3]["archive"]
    )
    assert [op.name for op in run.infrastructure_operations] == [
        "inspect",
        "mkdir",
        "cp",
    ]
    assert all(op.result.returncode == 0 for op in run.infrastructure_operations)
    assert sequence.calls()[3]["argv"][1] == "-"
    assert all(call["container_id"] == ID for call in sequence.calls())
