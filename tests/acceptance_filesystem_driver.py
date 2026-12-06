"""Process-isolated driver for the acceptance descriptor-effect contract."""

import argparse
import importlib.util
import json
import os
import sys
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID


def _load(name, path, *, package=False):
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"invalid driver module origin: {path}")
    locations = [str(path.parent)] if package else None
    spec = importlib.util.spec_from_file_location(
        name, path, submodule_search_locations=locations
    )
    if spec is None or spec.loader is None:
        raise ValueError(f"unloadable driver module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _support():
    return _load(
        "tests", Path(__file__).resolve().with_name("__init__.py"), package=True
    )


def _path(text, *, missing=False):
    path = Path(text)
    if (
        not path.is_absolute()
        or str(path) != text
        or path.resolve(strict=not missing) != path
    ):
        raise ValueError(f"noncanonical driver path: {text}")
    return path


def _build_operation_path(manifest):
    return manifest.with_name(manifest.stem + "-operation.json")


def _derived_outputs(entry, options):
    if entry == "build_helper":
        manifest = Path(options["--manifest"])
        return (
            manifest,
            _build_operation_path(manifest),
            manifest.with_name(manifest.stem + "-build-stdout.txt"),
            manifest.with_name(manifest.stem + "-build-stderr.txt"),
        )
    evidence = Path(options["--evidence"])
    return evidence, evidence.with_name(evidence.name + "-workspace")


def _validate_locations(request, request_path, observation):
    root = _path(request["prepared_root"])
    scratch = _path(request["scratch_root"])
    if not root.is_dir() or not scratch.is_dir():
        raise ValueError("fixture roots must be directories")
    if request_path == observation or any(
        path.is_relative_to(root) for path in (request_path, observation)
    ):
        raise ValueError("driver evidence must be external to checkout")
    if observation.exists():
        raise ValueError("observation already exists")
    entry, argv = request["entry"], request["argv"]
    for fault in request["faults"]:
        target = _path(fault["target"], missing=True)
        replacement = fault["parameters"].get("replacement_path")
        if target in (request_path, observation):
            raise ValueError("fault selects driver evidence")
        if replacement is not None:
            source = _path(replacement)
            destination = target
            if fault["effect"] == "replace_after_readback":
                expected = (
                    scratch
                    / "orchestrator-results"
                    / next(_publication_uuids()).hex
                    / "dist-preparation-before.json"
                )
                destination = _path(fault["parameters"]["destination_path"])
                if (
                    entry != "orchestrator"
                    or target != expected
                    or destination.parent != root / "dist"
                    or not source.is_relative_to(scratch)
                    or source.is_relative_to(scratch / "orchestrator-results")
                ):
                    raise ValueError("invalid pre-action readback replacement scope")
            if {source, destination} & {request_path, observation} or destination in (
                root,
                scratch,
            ):
                raise ValueError(
                    "replacement selects a fixture root or driver evidence"
                )
            if not source.is_file() or not destination.is_file():
                raise ValueError("replacement requires case-owned regular files")
            if fault["effect"] == "replace_after_readback":
                identities = set()
                for path in (source, destination, request_path):
                    info = path.stat(follow_symlinks=False)
                    identities.add((info.st_dev, info.st_ino))
                if len(identities) != 3:
                    raise ValueError(
                        "readback replacement aliases source, destination or request"
                    )
    if entry == "orchestrator":
        if len(argv) != 1 or not argv[0] or argv[0].startswith("-"):
            raise ValueError("expected one local image tag")
        case_base = _path(str(scratch / "orchestrator-results"), missing=True)
        if case_base.exists() and not case_base.is_dir():
            raise ValueError("invalid case-owned orchestrator results base")
        if any(path.is_relative_to(case_base) for path in (request_path, observation)):
            raise ValueError("driver evidence must be outside orchestrator results")
    elif entry in {"build_helper", "host_runner"}:
        expected = (
            {"--manifest"}
            if entry == "build_helper"
            else {"--wheel", "--source-identity", "--image", "--evidence"}
        )
        options = dict(zip(argv[::2], argv[1::2], strict=True))
        if len(argv) != 2 * len(expected) or options.keys() != expected:
            raise ValueError("invalid fixture entry flags")
        for key, text in options.items():
            if key == "--image":
                if not text or text.startswith("-"):
                    raise ValueError("invalid image argument")
                continue
            path = _path(text, missing=True)
            if path in {root, scratch, request_path, observation} or not any(
                path.is_relative_to(parent) for parent in (root, scratch)
            ):
                raise ValueError("entry argument outside fixture paths")
        outputs = _derived_outputs(entry, options)
        for kind, path in (("request", request_path), ("observation", observation)):
            if any(
                path.is_relative_to(output) or output.is_relative_to(path)
                for output in outputs
            ):
                raise ValueError(f"{kind} collides with entry output")
    else:
        path = _path(argv[0])
        if path in (request_path, observation):
            raise ValueError("results entry selects driver evidence")
    return root


def _publication_uuids():
    """Predictable UUIDv7s, isolated by each request's case-owned results base."""
    for ordinal in range(1, 1025):
        yield UUID(f"01950000-0000-7000-8000-{ordinal:012x}")
    raise RuntimeError("orchestrator UUID fixture exhausted")


def _invoke(request, root, ops):
    entry, argv = request["entry"], request["argv"]
    if entry in {"results_read", "results_inventory"}:
        from tests import host_results_support as results

        if entry == "results_read":
            results.read_accepted_report(argv[0], ops=ops)
        else:
            results.inventory(argv[0], ops=ops)
        return 0
    script = {
        "orchestrator": "verify_host_acceptance.py",
        "build_helper": "build_acceptance_wheel.py",
        "host_runner": "run_host_acceptance.py",
    }[entry]
    module = _load("_acceptance_driver_entry", root / "scripts" / script)
    with ExitStack() as scope:
        if entry == "orchestrator":
            # Approved disposable fixture seam; direct CLI keeps its literal base.
            case_base = Path(request["scratch_root"]) / "orchestrator-results"
            scope.enter_context(patch.object(module, "_RESULTS_BASE", case_base))
            ids = _publication_uuids()
            scope.enter_context(
                patch.object(module, "uuid", SimpleNamespace(uuid4=ids.__next__))
            )
            bootstrap = module._bootstrap

            def selected_bootstrap():
                foundation = bootstrap()
                return (*foundation[:3], ops, *foundation[4:])

            scope.enter_context(patch.object(module, "_bootstrap", selected_bootstrap))
        else:
            tooling = module.Tooling

            def selected_tooling(*args, **kwargs):
                return tooling(*args, **kwargs, ops=ops)

            scope.enter_context(patch.object(module, "Tooling", selected_tooling))
            if entry == "host_runner":
                scope.enter_context(
                    patch.object(module, "PosixDescriptorOps", lambda: ops)
                )
        return module.main(argv)


def _cleanup_evidence_path(request):
    entry, argv = request["entry"], request["argv"]
    if entry == "orchestrator":
        run = (
            Path(request["scratch_root"])
            / "orchestrator-results"
            / next(_publication_uuids()).hex
        )
        return run / "report.json"
    if entry == "build_helper":
        return _build_operation_path(Path(argv[1]))
    if entry == "host_runner":
        return Path(argv[argv.index("--evidence") + 1]) / "report.json"
    return None


def _cleanup_observed(request, root, ops, report):
    """Only exact first-publication evidence can settle a command scope."""
    from footman.filesystem.descriptors import DescriptorError
    from tests import mcp_provenance as p

    if ops.borrowed:
        return False
    entry = request["entry"]
    if entry in {"results_read", "results_inventory"}:
        return True
    if report is None or not os.path.lexists(report):
        return False
    try:
        evidence = p.read(
            report, transform=lambda data: json.loads(data, object_pairs_hook=p.unique)
        )
    except DescriptorError, OSError, ValueError:
        return False
    if not isinstance(evidence, dict):
        return False
    if entry == "orchestrator":
        return (
            evidence.get("repository_root") == str(root)
            and evidence.get("run_id") == report.parent.name
            and evidence.get("state") == "final"
            and isinstance(evidence.get("commands"), list)
            and bool(evidence["commands"])
            and isinstance(evidence.get("legs"), list)
            and all(
                isinstance(item, dict) and item.get("cleanup_complete") is True
                for item in (*evidence["commands"], *evidence["legs"])
            )
        )
    if entry == "build_helper":
        return evidence.get("cwd") == str(root) and (
            evidence.get("attempted") is False
            or evidence.get("cleanup_complete") is True
        )
    return (
        evidence.get("repository_root") == str(root)
        and evidence.get("cleanup_complete") is True
    )


def _child(request, root, observation):
    source = str(root / "src")
    if source not in sys.path:
        sys.path.insert(0, source)
    _support()
    from tests import mcp_provenance as p
    from tests.acceptance_filesystem_faults import RecordingOps

    ops = RecordingOps(request["faults"])
    cleanup_report = _cleanup_evidence_path(request)
    if cleanup_report is not None and os.path.lexists(cleanup_report):
        cleanup_report = None  # Never credit evidence that predates this invocation.
    status = None
    primary = None
    try:
        status = _invoke(request, root, ops)
    except BaseException as error:  # noqa: BLE001 - publish observed cleanup before propagating child failure
        primary = error
    failure = (
        None
        if primary is None
        else {
            "type": type(primary).__name__,
            "message": str(primary),
            "errno": getattr(primary, "errno", None),
        }
    )
    record = {
        "schema_version": 1,
        "entry": request["entry"],
        "entry_status": status,
        "entry_error": failure,
        "events": ops.events,
        "faults_fired": ops.fired,
    }

    def publish():
        record["cleanup_complete"] = _cleanup_observed(
            request, root, ops, cleanup_report
        )
        p.write_observation(observation, p.canonical(record))

    return _publish_status(status, primary, publish)


def _publish_status(status, primary, publish):
    from footman.filesystem.cleanup import CleanupFailures

    failures = CleanupFailures(primary)
    failures.run(publish, ordinary=(Exception,))
    chosen = failures.complete()
    if chosen is not None:
        if (
            status not in (None, 0)
            and primary is None
            and isinstance(chosen, Exception)
        ):
            print(f"driver observation publication failed: {chosen}", file=sys.stderr)
            return status
        if chosen is not primary or not isinstance(chosen, Exception):
            raise chosen
        return 1
    return 1 if primary is not None else status


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--observation", required=True)
    args = parser.parse_args(argv)
    _support()
    from footman.process import OwnedProcess, ProcessStream
    from tests import mcp_provenance as p
    from tests.acceptance_filesystem_request import validate_request

    request_path = _path(args.request)
    observation = _path(args.observation, missing=True)
    request = p.read(
        request_path,
        transform=lambda data: validate_request(
            json.loads(data, object_pairs_hook=p.unique)
        ),
    )
    _validate_locations(request, request_path, observation)
    payload = p.canonical(request).decode("ascii")
    if len(payload) > 65536:
        raise ValueError("driver payload exceeds bounded transport")
    command = [
        sys.executable,
        "-P",
        __file__,
        "--validated-child",
        payload,
        str(request_path),
        str(observation),
    ]
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)

    def relay(stream, data):
        target = (
            sys.stdout.buffer if stream is ProcessStream.STDOUT else sys.stderr.buffer
        )
        target.write(data)
        target.flush()

    with OwnedProcess.launch(
        command, deadline_seconds=900, popen_kwargs={"env": environment}
    ) as owner:
        result = owner.stream(relay)
        if result.lifecycle.failures:
            raise result.lifecycle.failures[0].error
        if result.timed_out or result.returncode is None:
            raise RuntimeError("driver child did not complete")
    if not owner.cleanup_status.complete:
        raise RuntimeError("driver child cleanup incomplete")
    return 128 - result.returncode if result.returncode < 0 else result.returncode


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--validated-child":
        _support()
        from tests.acceptance_filesystem_request import validate_request

        request = validate_request(json.loads(sys.argv[2]))
        observation = _path(sys.argv[4], missing=True)
        root = _validate_locations(request, _path(sys.argv[3]), observation)
        raise SystemExit(_child(request, root, observation))
    raise SystemExit(main())
