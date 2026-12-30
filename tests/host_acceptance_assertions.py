"""Reusable host assertions; callers supply observations, never release authority.

Docker-free controls exercise these checks with real MCP/retained manifests and
scripted Docker records. Only a future real-host producer can establish actual
container bytes, execution and removal. This module acquires no resources.
"""

import base64
import re
from collections import Counter
from pathlib import PurePosixPath


def require(condition, message):
    if not condition:
        raise AssertionError(message)


EXPECTATION_CASES = ("staged_bytes", "argv", "command_status", "cleanup")
EXPECTATION_DIAGNOSTICS = {
    "staged_bytes": "staged bytes mismatch",
    "argv": "configured argv mismatch",
    "command_status": "command status mismatch",
    "cleanup": "container cleanup mismatch",
}


def validate_expectation_input(value):
    """Validate fixture-only JSON values without acquiring resources.

    Staged bytes use a UTF-8 string, argv a nonempty string array, command
    status an integer, and cleanup a boolean confirmed-absence
    expectation. None of these values selects work or changes observations.
    Callers must reject unexpected input in normal profiles before calling us.
    """
    require(type(value) is dict, "expectation input must be an object")
    require(
        set(value) == {"schema_version", "case_id", "expected_override"},
        "expectation input fields mismatch",
    )
    require(
        type(value["schema_version"]) is int and value["schema_version"] == 1,
        "unsupported expectation schema",
    )
    case = value["case_id"]
    require(type(case) is str and case in EXPECTATION_CASES, "unknown expectation case")
    expected = value["expected_override"]
    if case == "staged_bytes":
        require(
            type(expected) is str, "staged bytes expectation must be a UTF-8 string"
        )
        try:
            expected.encode("utf-8")
        except UnicodeEncodeError as error:
            raise AssertionError(
                "staged bytes expectation must be a UTF-8 string"
            ) from error
    elif case == "argv":
        require(
            type(expected) is list
            and bool(expected)
            and all(type(arg) is str and arg and "\x00" not in arg for arg in expected),
            "argv expectation must be a nonempty NUL-free string array",
        )
        expected = list(expected)
    elif case == "command_status":
        require(
            type(expected) is int,
            "command status expectation must be an integer",
        )
    else:
        require(type(expected) is bool, "cleanup expectation must be a boolean")
    return {"schema_version": 1, "case_id": case, "expected_override": expected}


def verify_expectation(case_id, actual, expected):
    """The same assertions serve normal observations and isolated mismatches."""
    validated = validate_expectation_input(
        {"schema_version": 1, "case_id": case_id, "expected_override": expected}
    )
    expected = validated["expected_override"]
    if case_id == "staged_bytes":
        expected = expected.encode("utf-8")
    require(
        type(actual) is type(expected) and actual == expected,
        EXPECTATION_DIAGNOSTICS[case_id],
    )


def verify_copy(manifest, destination):
    """Match actual launch validation and transfer to the same recorded ID."""
    identity = manifest["container_id"]
    startup = manifest["startup"]
    require(
        startup["return_code"] == 0 and startup["lifecycle_complete"] is True,
        "launch unsuccessful",
    )
    launch = startup["argv"]
    separator = launch.index("--")
    require(
        launch[:4] == ["docker", "run", "--detach=true", "--pull=never"]
        and launch[separator + 1] == manifest["configured_image_id"],
        "literal configured image changed",
    )
    operations = manifest["infrastructure_operations"]
    by_name = {operation["name"]: operation for operation in operations}
    inspect, mkdir, copy = (by_name[name] for name in ("inspect", "mkdir", "cp"))
    require(
        inspect["argv"]
        == [
            "docker",
            "container",
            "inspect",
            "--format",
            "{{.Id}}|{{.State.Status}}|{{.Image}}",
            identity,
        ],
        "inspection identity mismatch",
    )
    inspected = (
        base64.b64decode(inspect["stdout"]["excerpt_base64"], validate=True)
        .rstrip(b"\n")
        .split(b"|")
    )
    require(
        len(inspected) >= 2
        and inspected[0].decode().lower() == identity.lower()
        and inspected[1] == b"running",
        "container was not inspected running",
    )
    require(
        mkdir["argv"]
        == ["docker", "exec", "-u", "root", identity, "mkdir", "--", destination],
        "fresh directory protocol mismatch",
    )
    if copy["argv"]:
        require(
            copy["argv"]
            == [
                "docker",
                "cp",
                "-",
                identity + ":" + destination + "/",
            ],
            "contents copy identity mismatch",
        )
    observed = manifest["observed_image_id"]
    require(
        type(observed) is str and re.fullmatch(r"sha256:[0-9a-fA-F]{64}", observed),
        "invalid observed image attribution",
    )
    require(
        len(inspected) == 3 and inspected[2] == observed.encode("ascii"),
        "observed image attribution mismatch with inspection",
    )


def verify_timeout_cleanup(manifest, observations):
    """Local-client exit, survivor presence and deletion order are independent."""
    require(manifest["outcome"] == "timed_out", "timeout outcome missing")
    cleanup = manifest["cleanup"]
    verify_expectation("cleanup", cleanup["confirmed_absent"], True)
    require(
        cleanup["snapshot_deleted"] is True
        and cleanup["resources_complete"] is True
        and not cleanup["unresolved_resources"],
        "timeout cleanup incomplete",
    )
    require(
        observations["local_client_exited"] is True
        and observations["survivor_alive"] is True,
        "survivor after local client exit unproved",
    )
    require(
        observations["snapshot_before_removal"] is True
        and observations["snapshot_after_confirmation"] is True
        and observations["snapshot_after_run"] is False,
        "snapshot removal preceded container confirmation",
    )


def verify_generated_entries(observation):
    """Only actual in-container probes can establish generated entry semantics."""
    require(
        type(observation["uid"]) is int
        and observation["uid"] == 0
        and type(observation["file_uid"]) is int
        and observation["file_uid"] == 0
        and type(observation["link_uid"]) is int
        and observation["link_uid"] == 0,
        "generated entries not root-owned",
    )
    require(
        observation["file_regular"] is True
        and base64.b64decode(observation["file_bytes"], validate=True)
        == b"container-only root bytes\x00\xff\n"
        and observation["link_is_symlink"] is True
        and observation["link_target"] == "root-owned-file"
        and base64.b64decode(observation["payload"], validate=True)
        == b"container changed payload\n",
        "generated file/symlink observation mismatch",
    )


def verify_safe_retention(manifest, *, snapshot_present):
    """A contained retention failure is never successful runtime cleanup."""
    cleanup = manifest["cleanup"]
    require(
        manifest["outcome"] == "dispatch_failed"
        and type(manifest["return_code"]) is int
        and manifest["return_code"] == 0,
        "safe retention reported success or an unrelated command failure",
    )
    verify_expectation("cleanup", cleanup["confirmed_absent"], True)
    require(
        cleanup["snapshot_deleted"] is False
        and snapshot_present is True
        and cleanup["resources_complete"] is True
        and not cleanup["unresolved_resources"]
        and type(cleanup["failure"]) is dict
        and bool(cleanup["failure"]),
        "safe retention not established",
    )


def _expected_infrastructure(manifest, preparation):
    startup = manifest.get("startup", {}).get("argv", [])
    prefix = "--label=io.footman.resource-owner="
    labels = (
        [
            arg[len("--label=") :]
            for arg in startup[: startup.index("--")]
            if arg.startswith(prefix)
        ]
        if "--" in startup
        else []
    )
    expected = ["inspect", "mkdir", "cp", *preparation, "rm", "confirmation"]
    if labels:
        require(len(labels) == 1, "duplicate ownership label")
        proof = manifest["infrastructure_operations"][0]
        require(
            proof["argv"]
            == [
                "docker",
                "container",
                "ls",
                "--all",
                "--no-trunc",
                "--format",
                "{{.ID}}",
                "--filter",
                "label=" + labels[0],
            ],
            "ownership verification argv mismatch",
        )
        expected.insert(0, "verify-ownership")
    return expected


def _preparation_expectations(identity, user, uid, gid, destination):
    """Use caller-authored effective IDs; None means an explicit bypass."""
    if uid is None:
        return {}
    prefix = ["docker", "exec", "-u", user, identity, "id"]
    expected = {"resolve-exec-uid": ([*prefix, "-u"], uid)}
    if uid != 0:
        require(
            type(gid) is int and destination is not None,
            "missing ownership expectation",
        )
        expected.update(
            {
                "resolve-exec-gid": ([*prefix, "-g"], gid),
                "prepare-snapshot-ownership": (
                    [
                        "docker",
                        "exec",
                        "-u",
                        "root",
                        identity,
                        "chown",
                        "-h",
                        "-R",
                        "-P",
                        "--",
                        f"+{uid}:+{gid}",
                        destination,
                    ],
                    None,
                ),
            }
        )
    return expected


def _verify_preparation(operations, expected):
    for op in operations:
        if op["name"] not in expected:
            continue
        argv, effective_id = expected[op["name"]]
        require(op["argv"] == argv, "preparation argv mismatch")
        require(
            op["state"] == "finished"
            and op["started_at"]
            and op["ended_at"]
            and op["timed_out"] is False
            and not op["parse_diagnostics"],
            "preparation observation incomplete or unsuccessful",
        )
        if effective_id is not None:
            stream = op["stdout"]
            raw = base64.b64decode(stream["excerpt_base64"], validate=True)
            digits = raw.removesuffix(b"\n")
            require(
                stream["truncated"] is False
                and stream["observed_bytes"] == stream["retained_bytes"] == len(raw)
                and re.fullmatch(rb"[0-9]+", digits) is not None
                and (digits.lstrip(b"0") or b"0") == str(effective_id).encode(),
                "preparation effective ID mismatch",
            )


def verify_cleanup_protocol(
    manifest, *, user="root", expected_uid=0, expected_gid=None, destination=None
):
    """Pin complete successful recorded-ID removal, not counts or inspect errors."""
    identity = manifest["container_id"]
    require(
        type(identity) is str and re.fullmatch(r"[0-9a-fA-F]{64}", identity),
        "invalid cleanup identity",
    )
    operations = manifest["infrastructure_operations"]
    preparation = _preparation_expectations(
        identity, user, expected_uid, expected_gid, destination
    )
    require(
        [op["name"] for op in operations]
        == _expected_infrastructure(manifest, preparation),
        "cleanup operation order mismatch",
    )
    _verify_preparation(operations, preparation)
    require(
        operations[-2]["argv"] == ["docker", "rm", "-f", identity],
        "cleanup removal identity mismatch",
    )
    require(
        operations[-1]["argv"]
        == [
            "docker",
            "container",
            "ls",
            "--all",
            "--no-trunc",
            "--filter",
            "id=" + identity,
            "--format",
            "{{.ID}}",
        ],
        "cleanup confirmation identity mismatch",
    )
    for operation in operations:
        require(
            type(operation["return_code"]) is int
            and operation["return_code"] == 0
            and operation["lifecycle_complete"] is True
            and not operation["lifecycle_failures"]
            and operation["failure"] is None
            and operation["collector_failure"] is None,
            "cleanup infrastructure unsuccessful",
        )
        for stream in ("stdout", "stderr"):
            require(
                operation[stream]["completeness_name"] == "EOF",
                "cleanup infrastructure stream incomplete",
            )
    require(
        operations[-1]["stdout"]["observed_bytes"] == 0
        and base64.b64decode(operations[-1]["stdout"]["excerpt_base64"], validate=True)
        == b"",
        "cleanup absence not confirmed",
    )


def verify_preparation_failure(value, manifest, streams, destination):
    """An existing image directory must never become a stale-content merge."""
    verify_copy(manifest, destination)
    operations = {op["name"]: op for op in manifest["infrastructure_operations"]}
    require(
        value["outcome"] == manifest["outcome"] == "dispatch_failed",
        "preparation failure outcome mismatch",
    )
    require(
        value["return_code"] is None and manifest["return_code"] is None,
        "preparation failure ran command",
    )
    require(
        type(operations["mkdir"]["return_code"]) is int
        and operations["mkdir"]["return_code"] != 0,
        "mkdir failure unobserved",
    )
    require(
        operations["cp"]["argv"] == [] and operations["cp"]["return_code"] is None,
        "copy ran after mkdir failure",
    )
    require(
        manifest["docker_command_argv"] == []
        and streams["stdout"] == streams["stderr"] == b"",
        "command ran after mkdir failure",
    )
    verify_expectation("cleanup", manifest["cleanup"]["confirmed_absent"], True)
    require(
        manifest["cleanup"]["snapshot_deleted"] is True
        and not manifest["cleanup"]["unresolved_resources"],
        "preparation resources unresolved",
    )


def verify_run(
    value,
    manifest,
    streams,
    *,
    tree_id,
    status,
    phase,
    command_argv,
    user,
    cwd,
    configured_image,
    expected_stdout,
    expected_stderr,
    snapshot_present,
    staged_bytes,
    expected_staged_bytes,
    expected_uid=0,
    expected_gid=None,
    destination=None,
):
    """Verify a completed command and mandatory staged evidence at any status."""
    verify_expectation("staged_bytes", staged_bytes, expected_staged_bytes)
    require(type(status) is int, "expected status must be an integer")
    require(manifest["snapshot"]["tree_id"] == tree_id, "staged tree mismatch")
    verify_expectation("command_status", manifest["return_code"], status)
    verify_expectation("command_status", value["return_code"], status)
    outcome = "succeeded" if status == 0 else "command_failed"
    require(
        manifest["outcome"] == value["outcome"] == outcome, "command outcome mismatch"
    )
    require(manifest["phase"] == phase, "phase mismatch")
    directory = PurePosixPath(manifest["output_directory"])
    require(directory.is_absolute(), "output directory is not absolute")
    filenames = {
        "stdoutPath": "stdout.txt",
        "stderrPath": "stderr.txt",
        "startupStdoutPath": "startup-stdout.txt",
        "startupStderrPath": "startup-stderr.txt",
        "resultPath": "result.json",
    }
    require(set(manifest["paths"]) == set(filenames), "retained path set mismatch")
    for field, name in filenames.items():
        require(
            value[field] == manifest["paths"][field] == str(directory / name),
            "retained output path mismatch",
        )
    verify_expectation("argv", manifest["command_argv"], list(command_argv))
    require(manifest["user"] == user and manifest["cwd"] == cwd, "user/cwd mismatch")
    require(
        manifest["configured_image_id"] == configured_image, "configured image changed"
    )
    identity = manifest["container_id"]
    require(
        isinstance(identity, str) and re.fullmatch(r"[0-9a-fA-F]{64}", identity),
        "invalid container identity",
    )
    expected_exec = ["docker", "exec", "-u", user, "-w", cwd, identity, *command_argv]
    require(
        manifest["docker_command_argv"] == expected_exec, "Docker exec argv mismatch"
    )
    require(streams["stdout"] == expected_stdout, "command stdout mismatch")
    require(streams["stderr"] == expected_stderr, "command stderr mismatch")
    require(
        streams["startup_stdout"] == (identity + "\n").encode(),
        "startup identity mismatch",
    )
    require(streams["startup_stderr"] == b"", "unexpected startup diagnostic")
    cleanup = manifest["cleanup"]
    verify_expectation("cleanup", cleanup["confirmed_absent"], True)
    require(cleanup["snapshot_deleted"] is True, "snapshot deletion unconfirmed")
    require(not cleanup["unresolved_resources"], "unresolved resources")
    require(snapshot_present is False, "snapshot still present")
    operations = manifest["infrastructure_operations"]
    preparation = _preparation_expectations(
        identity, user, expected_uid, expected_gid, destination
    )
    require(
        [op["name"] for op in operations]
        == _expected_infrastructure(manifest, preparation),
        "infrastructure operation order mismatch",
    )
    _verify_preparation(operations, preparation)
    removal = ["docker", "rm", "-f", identity]
    confirmation = [
        "docker",
        "container",
        "ls",
        "--all",
        "--no-trunc",
        "--filter",
        "id=" + identity,
        "--format",
        "{{.ID}}",
    ]
    expected = Counter((tuple(removal), tuple(confirmation)))
    observed = Counter(
        tuple(op["argv"]) for op in operations if op["name"] in {"rm", "confirmation"}
    )
    require(observed == expected, "recorded-ID cleanup argv mismatch")
    for op in operations:
        require(
            type(op["return_code"]) is int
            and op["return_code"] == 0
            and op["lifecycle_complete"] is True
            and not op["lifecycle_failures"]
            and op["failure"] is None
            and op["collector_failure"] is None,
            "infrastructure operation unsuccessful",
        )
        for stream in ("stdout", "stderr"):
            require(
                op[stream]["completeness_name"] == "EOF",
                "infrastructure stream incomplete",
            )
    require(
        operations[-1]["stdout"]["observed_bytes"] == 0,
        "recorded container still listed",
    )
