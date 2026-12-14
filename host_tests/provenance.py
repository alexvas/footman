"""Direct-wheel service supervision for copied host fixtures.

The pytest fixture is the service's immediate parent. It borrows no pipe or
child release authority from the SDK; the declared transport keeps one owner.
"""

import hashlib
import os
import shlex
import shutil
import signal
import sys
import time
import tomllib
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from mcp import ClientSession

from footman.filesystem.cleanup import CleanupFailures
from footman.process import StreamOutcome
from tests import mcp_provenance as provenance
from tests import mcp_transport as transport


def _support(context: Mapping[str, Any]) -> None:
    root = Path(context["support_root"])
    provenance.require(
        root.is_absolute()
        and root == root.resolve()
        and Path(__file__) == root / "host_tests/provenance.py"
        and Path(provenance.__file__) == root / "tests/mcp_provenance.py"
        and Path(transport.__file__) == root / "tests/mcp_transport.py",
        "ambient support fallback",
    )
    records = context["support_inventory"]
    expected = set(provenance.SUPPORT_FILES) | {"tests/host_acceptance_assertions.py"}
    provenance.require(
        expected <= {item["path"] for item in records},
        "missing assertion/support closure",
    )
    for item in records:
        relative = Path(item["path"])
        provenance.require(
            not relative.is_absolute() and ".." not in relative.parts,
            "unsafe support inventory path",
        )
        provenance.require(
            hashlib.sha256(provenance.read(root / relative)).hexdigest()
            == item["sha256"],
            "changed copied support: " + str(relative),
        )


@asynccontextmanager
async def verified_session(
    context: Mapping[str, Any],
    config: Path,
    observation: Any,
    *,
    dispatch: bool = False,
) -> AsyncIterator[ClientSession]:
    """Retain evidence after final EOF, independently of protocol/process status.

    Context is runner-generated input outside source roots. The caller reserves
    its deadline and evidence path before service acquisition; no renewal occurs
    on failure or cleanup. Complete-set evidence is not a service result.
    """
    _support(context)
    provenance.require(
        context["venv_python"] == sys.executable, "wrong host interpreter"
    )
    origin = Path(context["expected_origin_path"])
    source = provenance.read(origin)
    manifest = provenance.load(origin)
    provenance.require(
        manifest["context"] == "wheel"
        and manifest["wheel_sha256"] == context["wheel_sha256"],
        "host wheel binding mismatch",
    )
    package, entries = provenance.manifest_set(manifest)
    provenance.require(
        package.is_relative_to(Path(sys.prefix))
        and Path(context["server_script"]) == Path(sys.prefix) / "bin/footman",
        "host package/launcher outside installed environment",
    )
    # Client imports have already happened; this is post-import attribution.
    # The child bootstrap independently repeats full-package checks pre-dispatch.
    provenance.verify(manifest)
    parser = provenance.AttestationParser(entries)
    port = tomllib.loads(provenance.read(config).decode())["port"]
    provenance.require(
        type(port) is int and 1 <= port <= 65535, "invalid configured port"
    )
    argv = [
        context["venv_python"],
        "-P",
        str(Path(context["support_root"]) / "tests/mcp_server_child.py"),
        "--expected-origin",
        str(origin),
        "--entrypoint",
        context["server_script"],
        "--",
        "--config",
        str(config),
    ]
    now = time.monotonic()
    host_deadline = context["service_deadline_monotonic"]
    grace = transport.HTTP_STOP_GRACE_SECONDS
    if dispatch:
        deadline = host_deadline
        timeout_seconds = deadline - now
        provenance.require(
            timeout_seconds > grace,
            "original host service deadline insufficient for dispatch and shutdown",
        )
    else:
        timeout_seconds = 35
        deadline = now + timeout_seconds
        provenance.require(
            deadline <= host_deadline,
            "original host service deadline exhausted or insufficient for 35-second probe",
        )
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(
            ("PYTHON", "PYTEST", "FOOTMAN_HOST_", "FOOTMAN_BOOTSTRAP_")
        )
    } | {"PYTHONNOUSERSITE": "1"}
    listener_fd = context.get("listener_fd")

    async def release_parent_listener():
        handoff = context.get("listener_handoff")
        if handoff is not None:
            handoff()

    if listener_fd is not None:
        environment["FOOTMAN_BOOTSTRAP_TEST_LISTENER_FD"] = str(listener_fd)
    if dispatch and (journal_path := context.get("docker_argv_observation")):
        journal = Path(journal_path)
        journal.mkdir(mode=0o700)
        real_docker = shutil.which("docker", path=environment.get("PATH"))
        if real_docker is None:
            raise RuntimeError("Docker CLI unavailable for host acceptance")
        wrapper = journal / "docker"
        proxy = [
            context["venv_python"],
            "-P",
            argv[2],
            "--record-docker-argv",
            os.path.abspath(real_docker),
            str(journal),
        ]
        provenance.write(
            wrapper, ("#!/bin/sh\nexec " + shlex.join(proxy) + ' "$@"\n').encode()
        )
        wrapper.chmod(0o700)
        environment["PATH"] = (
            str(journal) + os.pathsep + environment.get("PATH", os.defpath)
        )
        environment["FOOTMAN_BOOTSTRAP_TEST_OWNERSHIP_OBSERVATION"] = str(journal)
    evidence = Path(context["provenance_evidence_path"])
    provenance.require(
        evidence.is_absolute()
        and evidence == evidence.resolve()
        and evidence.is_relative_to(Path(context["support_root"]))
        and evidence not in {origin, config},
        "unsafe provenance evidence path",
    )
    try:
        async with transport.http_transport(
            argv,
            port=port,
            cwd=context["neutral_cwd"],
            env=environment,
            timeout_seconds=timeout_seconds,
            pre_stop_deadline=deadline - grace,
            grace_seconds=grace,
            stop_policy=transport.HTTP_STOP_POLICY,
            parser=parser,
            observation=observation,
            listener_fd=listener_fd,
            after_acquire=release_parent_listener if listener_fd is not None else None,
        ) as streams:
            async with ClientSession(*streams) as session:
                await session.initialize()
                yield session
    finally:
        primary = sys.exception()
        failures = CleanupFailures(primary)
        failures.run(lambda: _support(context), ordinary=(Exception,))
        failures.run(
            lambda: provenance.require(
                provenance.read(origin) == source, "origin input changed"
            ),
            ordinary=(Exception,),
        )
        confirmed = parser.confirmed and observation.parser_error is None
        failures.run(
            lambda: provenance.require(
                confirmed, "host attestation incomplete: " + str(parser.failure)
            ),
            ordinary=(Exception,),
        )
        if confirmed:
            failures.run(
                lambda: provenance.retain_evidence(evidence, manifest, parser, argv),
                ordinary=(Exception,),
            )

        def settled() -> None:
            owner = observation.owner
            result = observation.result
            provenance.require(
                owner is not None
                and owner.cleanup_status.complete
                and not owner.cleanup_status.failures,
                "host service cleanup incomplete or failed",
            )
            provenance.require(
                result is not None
                and result.returncode == -signal.SIGTERM
                and not result.timed_out
                and all(
                    observation.terminals.get(s) is StreamOutcome.EOF
                    for s in transport.ProcessStream
                ),
                "host service process/collection unsuccessful",
            )

        failures.run(settled, ordinary=(Exception,))
        selected = failures.complete()
        if selected is not None and selected is not primary:
            raise selected
