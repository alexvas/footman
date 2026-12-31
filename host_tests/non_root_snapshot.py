"""The dedicated installed-wheel writable snapshot acceptance fixture."""

import hashlib
import io
import json
import os
import pwd
import re
import socket
import stat
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlparse

import anyio
from mcp import ClientSession

from footman.configuration import load_configuration
from host_tests.execution import Commands, mkdir
from tests import host_acceptance_assertions as assertions
from tests import mcp_provenance as evidence
from tests.mcp_transport import (
    HTTP_STOP_GRACE_SECONDS,
    HTTP_STOP_POLICY,
    TransportObservation,
    http_transport,
    loopback_port,
)

IMAGE = "sha256:c506ab3a92daa957d2d2c5fd2aae808d3e16f515fddf10cc27a2f0a7891b7df8"
DAEMON = b"783b1f35-02bb-457b-8bfb-f05c7de597c0 /home/docker-dev/.local/share/docker\n"
START = [
    "docker",
    "run",
    "--detach=true",
    "--pull=never",
    "--",
    "{image_id}",
    "sleep",
    "infinity",
]
COMMAND = ["python3", "./probe.py"]
DESTINATION = "/tmp/footman-writable-source"
STAGED = b"original staged bytes\n"
DIRTY = b"later unstaged bytes\n"
MODIFIED = b"modified in container\n"
CREATED = b"created in container\n"
EXPECTED_FILES = {
    "nested": 0o700,
    "nested/payload": 0o644,
    "probe.py": 0o755,
    "link": 0o777,
}
PROBE = b"""import json, os, stat, time
from pathlib import Path

root = Path.cwd()
destination = root.lstat()
paths = ["nested", "nested/payload", "probe.py", "link"]
entries = {}
for path in paths:
    s = (root / path).lstat()
    entries[path] = [stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid]
payload = root / "nested/payload"
created = root / "nested/created"
assert not created.exists()
result = {"entries": entries, "cwd": str(root), "uid": os.geteuid(),
          "gid": os.getegid(), "link": os.readlink(root / "link"),
          "destination_owner": [destination.st_uid, destination.st_gid],
          "before": payload.read_bytes().hex()}
if os.geteuid() != 0:
    payload.write_bytes(b"modified in container\\n")
    created.touch(exist_ok=False)
    created.write_bytes(b"created in container\\n")
    result.update(modified=payload.read_bytes().hex(), created=created.read_bytes().hex())
# Keep the disposable export available long enough for the independent observer.
time.sleep(2)
print(json.dumps(result, sort_keys=True, separators=(",", ":")))
"""


def settings(config, user, port):
    root = config.parent
    return dict(
        version=1,
        port=port,
        repository=str(root / "repo"),
        snapshot_directory=str(root / "snapshots"),
        output_dir=str(root / "results" / "{utc_datetime}"),
        image_id=IMAGE,
        container_start_argv=START,
        command_argv=COMMAND,
        user=user,
        container_snapshot_directory=DESTINATION,
        working_directory=".",
        timeout_seconds=60,
        cleanup_grace_seconds=10,
    )


def expected_probe(uid, gid):
    value = {
        "entries": {path: [mode, uid, gid] for path, mode in EXPECTED_FILES.items()},
        "cwd": DESTINATION,
        "destination_owner": [uid, gid],
        "uid": uid,
        "gid": gid,
        "link": "nested",
        "before": STAGED.hex(),
    }
    if uid:
        value.update(modified=MODIFIED.hex(), created=CREATED.hex())
    return evidence.canonical(value) + b"\n"


def verify_probe(stdout, uid, gid):
    """Check the destination itself and decode actual bytes without text I/O."""
    observation = json.loads(stdout)
    evidence.require(
        observation["destination_owner"] == [uid, gid],
        "destination ownership mismatch",
    )
    before = bytes.fromhex(observation["before"])
    assertions.verify_expectation("staged_bytes", before, STAGED.decode())
    if uid:
        for key, expected in (("modified", MODIFIED), ("created", CREATED)):
            evidence.require(
                bytes.fromhex(observation[key]) == expected, f"{key} bytes mismatch"
            )
    return before


def git(commands, repository, *args):
    return commands.run(["git", "-C", str(repository), *args], repository)["stdout"]


def prepare_case(config, user, commands):
    root = config.parent
    mkdir(root)
    repo = root / "repo"
    for path in (repo, root / "snapshots", root / "results", repo / "nested"):
        mkdir(path)
    git(commands, repo, "init", "--quiet")
    evidence.write(repo / "nested/payload", STAGED)
    evidence.write(repo / "probe.py", PROBE)
    (repo / "probe.py").chmod(0o755)
    (repo / "link").symlink_to("nested")
    # Populate only the newly created disposable index, never the candidate's.
    # Hash raw bytes independently of any checkout filters or Git config.
    evidence.write(root / "link-target", b"nested")
    for name, mode, source in (
        ("nested/payload", "100644", repo / "nested/payload"),
        ("probe.py", "100755", repo / "probe.py"),
        ("link", "120000", root / "link-target"),
    ):
        oid = (
            git(commands, repo, "hash-object", "-w", "--no-filters", "--", str(source))
            .decode()
            .strip()
        )
        git(
            commands,
            repo,
            "update-index",
            "--add",
            "--cacheinfo",
            f"{mode},{oid},{name}",
        )
    (repo / "nested/payload").unlink()
    evidence.write(repo / "nested/payload", DIRTY)
    evidence.write(
        config,
        b"".join(
            key.encode() + b" = " + evidence.canonical(value) + b"\n"
            for key, value in settings(config, user, loopback_port()).items()
        ),
    )
    check_config(config, user)


def check_config(config, user):
    # Use the installed validator, but also pin the authored candidate inputs.
    cfg = load_configuration(config)
    evidence.require(
        cfg.repository == config.parent / "repo"
        and cfg.snapshot_root == config.parent / "snapshots"
        and cfg.output_root == config.parent / "results"
        and cfg.output_suffix == ("{utc_datetime}",)
        and cfg.image_id == IMAGE
        and cfg.user == user
        and cfg.container_start_argv == tuple(START)
        and cfg.command_argv == tuple(COMMAND)
        and cfg.container_snapshot_directory == DESTINATION
        and cfg.working_directory == "."
        and cfg.timeout_seconds == 60
        and cfg.cleanup_grace_seconds == 10,
        "TOML does not describe the approved fixture",
    )
    return cfg


def source_observation(repo):
    return {
        "index": hashlib.sha256(evidence.read(repo / ".git/index")).hexdigest(),
        "worktree": evidence.read(repo / "nested/payload").hex(),
        "probe": evidence.read(repo / "probe.py").hex(),
        "probe_mode": stat.S_IMODE((repo / "probe.py").lstat().st_mode),
        "link": os.readlink(repo / "link"),
    }


def export_observation(root):
    entries = {}
    for path in EXPECTED_FILES:
        s = (root / path).lstat()
        entries[path] = (stat.S_IMODE(s.st_mode), s.st_uid, s.st_gid)
    return {
        "entries": entries,
        "payload": evidence.read(root / "nested/payload"),
        "probe": evidence.read(root / "probe.py"),
        "link": os.readlink(root / "link"),
    }


def verify_export(observed, uid, gid):
    evidence.require(
        observed
        == {
            "entries": {
                path: (mode, uid, gid) for path, mode in EXPECTED_FILES.items()
            },
            "payload": STAGED,
            "probe": PROBE,
            "link": "nested",
        },
        "host export metadata or contents changed",
    )


def installed_wheel(deployment):
    report = evidence.load(deployment.parent / "p2-wheel-install.json")
    selected = [
        entry
        for entry in report["install"]
        if entry["metadata"]["name"].lower() == "footman"
    ]
    evidence.require(
        len(selected) == 1, "install report has no unique Footman artifact"
    )
    source = selected[0]["download_info"]
    url = urlparse(source["url"])
    path = Path(unquote(url.path))
    evidence.require(
        url.scheme == "file" and not url.netloc and path.is_absolute(),
        "install report wheel is not local",
    )
    raw = evidence.read(path)
    digest = hashlib.sha256(raw).hexdigest()
    evidence.require(
        digest == source["archive_info"]["hashes"]["sha256"],
        "reported wheel digest mismatch",
    )
    import footman

    package = Path(str(footman.__file__)).parent
    evidence.require(
        package.is_relative_to(deployment / "venv"),
        "Footman is not from the selected installation",
    )
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for name in archive.namelist():
            relative = Path(name)
            if name.startswith("footman/") and not name.endswith("/"):
                evidence.require(".." not in relative.parts, "unsafe wheel path")
                evidence.require(
                    evidence.read(package / relative.relative_to("footman"))
                    == archive.read(name),
                    "installed wheel bytes changed: " + name,
                )
    return digest


async def dispatch(config, cfg, observation, samples, *, cwd):
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("PYTHON", "FOOTMAN_BOOTSTRAP_"))
    }

    async def observe_export():
        while True:
            paths = list(cfg.snapshot_root.iterdir())
            evidence.require(
                len(paths) <= 1, "more than one export in dedicated snapshot directory"
            )
            if paths:
                root = paths[0]
                try:
                    captured = export_observation(root)
                except FileNotFoundError:
                    # The exporter may not have completed this entry yet.
                    pass
                else:
                    verify_export(captured, os.geteuid(), os.getegid())
                    samples[root] = (source_observation(cfg.repository), captured)
            await anyio.sleep(0.05)

    async with http_transport(
        [sys.executable, "-I", "-m", "footman", "--config", str(config)],
        port=cfg.port,
        cwd=cwd,
        env=env,
        observation=observation,
        timeout_seconds=90,
        grace_seconds=HTTP_STOP_GRACE_SECONDS,
        stop_policy=HTTP_STOP_POLICY,
    ) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            evidence.require(
                [tool.name for tool in tools] == ["run_privileged_command"],
                "unexpected MCP tools",
            )
            async with anyio.create_task_group() as group:
                group.start_soon(observe_export)
                try:
                    return await session.call_tool("run_privileged_command", {})
                finally:
                    group.cancel_scope.cancel()


def measured_case(config, user, uid, gid, commands, wheel):
    cfg = check_config(config, user)
    repo = cfg.repository
    evidence.require(
        not list(cfg.snapshot_root.iterdir()) and not list(cfg.output_root.iterdir()),
        "fixture has prior outputs",
    )
    before = source_observation(repo)
    evidence.require(
        before["worktree"] == DIRTY.hex()
        and before["probe"] == PROBE.hex()
        and before["probe_mode"] == 0o755
        and before["link"] == "nested",
        "fixture worktree mismatch",
    )
    for name, expected in (
        ("nested/payload", STAGED),
        ("probe.py", PROBE),
        ("link", b"nested"),
    ):
        evidence.require(
            git(commands, repo, "show", f":{name}") == expected,
            "fixture index mismatch: " + name,
        )
    tree = git(commands, repo, "write-tree").decode().strip()
    before = source_observation(repo)
    observation = TransportObservation()
    samples = {}
    try:
        result = anyio.run(
            lambda: dispatch(config, cfg, observation, samples, cwd=commands.root)
        )
    finally:
        primary = sys.exception()
        try:
            evidence.write(
                commands.root / "service-stderr.txt", bytes(observation.stderr_tail)
            )
        except OSError:
            if primary is None:
                raise
    value = result.structuredContent
    evidence.require(type(value) is dict, "missing MCP result")
    directory = Path(value["resultPath"]).parent
    evidence.require(
        directory.parent == cfg.output_root
        and Path(value["resultPath"]) == directory / "result.json",
        "result escaped fixture output",
    )
    manifest = evidence.load(directory / "result.json")
    cid = manifest["container_id"]
    evidence.require(
        isinstance(cid, str) and re.fullmatch(r"[0-9a-f]{64}", cid),
        "invalid retained container ID",
    )
    print(
        f"{user}: result={directory / 'result.json'} container={cid} status={manifest['return_code']}",
        flush=True,
    )
    absence = commands.run(
        [
            "docker",
            "--context",
            "rootless",
            "ps",
            "-a",
            "--no-trunc",
            "--filter",
            f"id={cid}",
            "--format",
            "{{.ID}}",
        ],
        commands.root,
    )
    evidence.require(absence["stdout"] == b"", "exact-ID query still lists container")
    evidence.require(not result.isError, "MCP command failed")
    snapshot = Path(manifest["snapshot"]["path"])
    evidence.require(
        snapshot.parent == cfg.snapshot_root and set(samples) == {snapshot},
        "host export not independently observed",
    )
    observed_source, observed_export = samples[snapshot]
    evidence.require(observed_source == before, "host source changed during export")
    evidence.require(
        source_observation(repo) == before, "dispatcher modified disposable source"
    )
    streams = {
        name: evidence.read(directory / filename)
        for name, filename in {
            "stdout": "stdout.txt",
            "stderr": "stderr.txt",
            "startup_stdout": "startup-stdout.txt",
            "startup_stderr": "startup-stderr.txt",
        }.items()
    }
    staged_bytes = verify_probe(streams["stdout"], uid, gid)
    assertions.verify_run(
        value,
        manifest,
        streams,
        tree_id=tree,
        status=0,
        phase=None,
        command_argv=COMMAND,
        user=user,
        cwd=DESTINATION,
        configured_image=IMAGE,
        expected_stdout=expected_probe(uid, gid),
        expected_stderr=b"",
        snapshot_present=os.path.lexists(snapshot),
        staged_bytes=staged_bytes,
        expected_staged_bytes=STAGED.decode(),
        expected_uid=uid,
        expected_gid=gid,
        destination=DESTINATION,
    )
    assertions.verify_copy(manifest, DESTINATION)
    expected_launch = [IMAGE if arg == "{image_id}" else arg for arg in START]
    startup = manifest["startup"]["argv"]
    index = startup.index("--")
    startup = [
        arg
        for arg in startup[:index]
        if not arg.startswith("--label=io.footman.resource-owner=")
    ] + startup[index:]
    operations = {op["name"]: op for op in manifest["infrastructure_operations"]}
    evidence.require(
        startup == expected_launch
        and operations["cp"]["argv"] == ["docker", "cp", "-", f"{cid}:{DESTINATION}/"],
        "retained launch or copy does not match fixture",
    )
    assertions.verify_cleanup_protocol(
        manifest, user=user, expected_uid=uid, expected_gid=gid, destination=DESTINATION
    )
    evidence.require(
        manifest["observed_image_id"] == IMAGE,
        "observed image differs from approved image",
    )
    evidence.write(
        commands.root / "verified.json",
        evidence.canonical(
            {
                "wheel_sha256": wheel,
                "result": value["resultPath"],
                "container_id": cid,
                "status": manifest["return_code"],
                "absence_status": absence["status"],
                "source_before_and_during": before,
                "snapshot_path": str(snapshot),
                "export_during": observed_export
                | {
                    "payload": observed_export["payload"].hex(),
                    "probe": observed_export["probe"].hex(),
                },
            }
        ),
    )
    return cid


def run(deployment, non_root, root, *, prepare):
    base = deployment.parent / "acceptance"
    legs = (
        (non_root, "non-root", "dev:dev", 1000, 1000),
        (root, "named-root", "root", 0, 0),
    )
    for config, name, *_ in legs:
        evidence.require(
            config == base / name / "footman.toml" and config.resolve() == config,
            "unapproved isolated config path",
        )
    if prepare:
        mkdir(base)
        record = base / "preparation"
        mkdir(record)
        commands = Commands(record, time.monotonic() + 120)
        for config, _, user, *_ in legs:
            prepare_case(config, user, commands)
            print(config)
        return
    evidence.require(
        socket.gethostname().split(".", 1)[0] == "fua"
        and os.geteuid() != 0
        and pwd.getpwuid(os.geteuid()).pw_name == "docker-dev"
        and os.environ.get("DOCKER_CONTEXT") == "rootless"
        and not os.environ.get("DOCKER_HOST"),
        "measurement requires docker-dev on fua and only the rootless Docker context",
    )
    for config, _, user, *_ in legs:
        check_config(config, user)
    wheel = installed_wheel(deployment)
    deadline = time.monotonic() + 300
    preflight = base / "preflight"
    mkdir(preflight)
    commands = Commands(preflight, deadline)
    daemon = commands.run(
        [
            "docker",
            "--context",
            "rootless",
            "info",
            "--format",
            "{{.ID}} {{.DockerRootDir}}",
        ],
        preflight,
    )
    image = commands.run(
        [
            "docker",
            "--context",
            "rootless",
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            "jigbox:latest",
        ],
        preflight,
    )
    evidence.require(
        daemon["stdout"] == DAEMON and image["stdout"] == (IMAGE + "\n").encode(),
        "daemon/store/image mismatch",
    )
    probe = commands.run(
        [
            "bash",
            str(Path(__file__).with_name("non_root_snapshot_preflight.sh")),
            IMAGE,
            "dev:dev",
            "1000",
            "1000",
        ],
        preflight,
    )
    evidence.require(
        re.fullmatch(
            rb"probe container: ([0-9a-f]{64})\neffective uid=1000 gid=1000\n"
            rb"OK: tree and link ownership changed; external target unchanged\nconfirmed absent: \1\n",
            probe["stdout"],
        )
        is not None,
        "disposable helper preflight incomplete",
    )
    ids = set()
    for config, _, user, uid, gid in legs:
        record = config.parent / "measurement"
        mkdir(record)
        commands = Commands(record, deadline)
        cid = measured_case(config, user, uid, gid, commands, wheel)
        evidence.require(
            cid not in ids, "dedicated runs returned the same container ID"
        )
        ids.add(cid)
