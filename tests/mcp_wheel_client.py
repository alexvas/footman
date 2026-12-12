"""Copied Phase-9 client bootstrap; no sys.path insertion or subprocess SDK owner."""

import importlib.util
import os
import sys
import time
import tomllib
import traceback
from pathlib import Path


def main():
    if not sys.flags.safe_path:
        raise RuntimeError("wheel client requires interpreter -P")
    # Resolve only the recorded sibling support package. Unlike a script-dir
    # fallback, this does not insert the copy root (or cwd) into sys.path.
    package = Path(__file__).absolute().parent
    spec = importlib.util.spec_from_file_location(
        "tests", package / "__init__.py", submodule_search_locations=[str(package)]
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("missing copied test-support package")
    module = importlib.util.module_from_spec(spec)
    sys.modules["tests"] = module
    spec.loader.exec_module(module)
    import anyio
    from mcp import ClientSession

    from tests import mcp_provenance as p
    from tests import mcp_transport as transport

    p.require(
        importlib.util.find_spec("pytest") is None
        and importlib.util.find_spec("xdist") is None,
        "service venv unexpectedly contains pytest tooling",
    )
    request = p.load(Path(os.environ["FOOTMAN_WHEEL_REQUEST"]))
    p.require(
        set(request)
        == {
            "argv",
            "origin",
            "cwd",
            "evidence",
            "report",
            "observe_lifetime",
            "lifecycle_binding",
        },
        "invalid wheel-client request",
    )
    for name in ("origin", "cwd", "evidence", "report"):
        p.require(
            isinstance(request[name], str) and Path(request[name]).is_absolute(),
            "wheel-client paths must be absolute",
        )
    manifest = p.load(request["origin"])
    p.require(manifest["context"] == "wheel", "wheel client requires archive authority")
    argv = request["argv"]
    p.require(
        isinstance(argv, list)
        and all(isinstance(arg, str) for arg in argv)
        and len(argv) >= 10,
        "invalid service argv",
    )
    expected = [
        sys.executable,
        "-P",
        str(package / "mcp_server_child.py"),
        "--expected-origin",
        request["origin"],
        "--entrypoint",
        manifest["entrypoint"]["script_path"],
    ]
    if "--lifecycle" in argv:
        from tests import mcp_lifecycle

        position = argv.index("--lifecycle")
        p.require(position + 1 < len(argv), "missing lifecycle input")
        path = argv[position + 1]
        p.require(
            request["lifecycle_binding"] is not None,
            "missing original lifecycle binding",
        )
        mcp_lifecycle.validate_input(
            path,
            binding=request["lifecycle_binding"],
            forbidden=[
                request["origin"],
                request["evidence"],
                request["report"],
                argv[-1],
            ],
        )
        expected += ["--lifecycle", path]
    else:
        p.require(request["lifecycle_binding"] is None, "unexpected lifecycle binding")
    p.require(
        len(argv) >= 3 and Path(argv[-1]).is_absolute(),
        "service configuration path must be absolute",
    )
    port = tomllib.loads(p.read(Path(argv[-1])).decode())["port"]
    p.require(type(port) is int and 1 <= port <= 65535, "invalid configured port")
    expected += ["--", "--config", argv[-1]]
    p.require(argv == expected, "noncanonical service argv")
    observe_lifetime = request["observe_lifetime"]
    binding = request["lifecycle_binding"]
    p.require(
        type(observe_lifetime) is bool
        and (not observe_lifetime or binding is not None),
        "invalid client lifetime control",
    )
    # POST-IMPORT attribution: copied transport already imported the installed
    # foundation. This is not a guarantee that no earlier imports executed.
    entries = p.verify(manifest)
    import footman.process

    p.require(
        Path(footman.process.__file__).is_relative_to(Path(sys.prefix)),
        "wheel client imported checkout foundation",
    )
    p.require(
        package == Path(p.__file__).parent
        and Path(transport.__file__) == package / "mcp_transport.py",
        "client/support copy roots differ",
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("PYTHON", "PYTEST", "FOOTMAN_WHEEL_REQUEST"))
    }
    env["PYTHONNOUSERSITE"] = "1"
    parser = p.AttestationParser(entries)
    observation = transport.TransportObservation()
    state = {"exited_before_client_eof": False}

    async def run():
        service_deadline = (
            binding["service_deadline_monotonic"] if observe_lifetime else None
        )
        async with transport.http_transport(
            request["argv"],
            port=int(port),
            control_eof=request["lifecycle_binding"] is not None,
            cwd=request["cwd"],
            env=env,
            timeout_seconds=52 if service_deadline is not None else 35,
            pre_stop_deadline=(
                service_deadline + 17 if service_deadline is not None else None
            ),
            grace_seconds=transport.HTTP_STOP_GRACE_SECONDS,
            stop_policy=(
                transport.HTTP_CONTROL_STOP_POLICY
                if binding
                else transport.HTTP_STOP_POLICY
            ),
            parser=parser,
            observation=observation,
        ) as streams:
            async with ClientSession(*streams) as session:
                with anyio.fail_after(10):
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    p.require(
                        len(tools) == 1 and tools[0].name == "run_privileged_command",
                        "wheel tool discovery mismatch",
                    )
                    p.require(
                        tools[0].inputSchema
                        == {
                            "type": "object",
                            "properties": {
                                "phase": {
                                    "type": "string",
                                    "pattern": "^[A-Za-z0-9_-]{3,20}$",
                                }
                            },
                            "additionalProperties": False,
                        },
                        "wheel tool schema mismatch",
                    )
            if service_deadline is not None:
                p.require(
                    time.monotonic() < service_deadline,
                    "discovery missed service deadline",
                )
                cutoff = service_deadline + 15
                while (
                    observation.owner.returncode is None and time.monotonic() < cutoff
                ):
                    await anyio.sleep(0.02)
                p.require(
                    service_deadline <= time.monotonic() <= cutoff
                    and observation.owner.returncode == 0
                    and not observation.eof_delivered,
                    "service did not exit on its original lifetime without EOF",
                )
                state["exited_before_client_eof"] = True

    anyio.run(run)
    p.require(parser.confirmed, "wheel service attestation incomplete")
    retained = p.retain_evidence(request["evidence"], manifest, parser, request["argv"])
    p.write(
        request["report"],
        p.canonical(
            {
                "schema_version": 1,
                "foundation": str(footman.process.__file__),
                "transport": str(Path(transport.__file__)),
                "attribution_timing": "post-import",
                "context": "wheel",
                "return_code": observation.result.returncode,
                "eof_delivered": observation.eof_delivered,
                "source_count": retained["source_count"],
                "set_sha256": retained["set_sha256"],
                "wheel_sha256": manifest["wheel_sha256"],
                **state,
            }
        ),
    )


def report_error(error: Exception) -> None:
    """Write the full exception tree into the captured client stderr."""
    for line in str(error).splitlines():
        print("wheel-client: " + line, file=sys.stderr)
    print("wheel-client: traceback follows", file=sys.stderr)
    traceback.print_exception(error, file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        report_error(error)
        raise SystemExit(1) from error
