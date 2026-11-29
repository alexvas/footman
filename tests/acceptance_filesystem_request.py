"""Resource-free validation for the acceptance filesystem driver's wire input."""

from pathlib import Path

ENTRIES = frozenset(
    {"orchestrator", "build_helper", "host_runner", "results_read", "results_inventory"}
)
OPERATIONS = frozenset(
    {
        "openat",
        "fstat",
        "statat",
        "listdir",
        "read",
        "write",
        "fsync",
        "replaceat",
        "readlinkat",
        "unlinkat",
        "close",
    }
)


def _record(value, keys):
    if not isinstance(value, dict) or value.keys() != keys:
        raise ValueError("unexpected request fields")


def _integer(value, minimum):
    if type(value) is not int or value < minimum:
        raise ValueError("invalid integer field")


def _path(value):
    if not isinstance(value, str) or "\0" in value:
        raise ValueError("invalid request path")
    path = Path(value)
    if (
        not path.is_absolute()
        or str(path) != value
        or ".." in path.parts
        or path.anchor != "/"
    ):
        raise ValueError("request path must be absolute and canonical")
    return path


def _below(path, root):
    return path != root and path.is_relative_to(root)


def _validate_fault(fault, roots):
    _record(fault, {"target", "operation", "occurrence", "effect", "parameters"})
    target = _path(fault["target"])
    if not any(target.is_relative_to(root) for root in roots):
        raise ValueError("fault target outside fixture roots")
    operation, effect, parameters = (
        fault["operation"],
        fault["effect"],
        fault["parameters"],
    )
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise ValueError("unknown fault operation")
    _integer(fault["occurrence"], 1)
    if effect == "foreign_uid" and operation in {"fstat", "statat"}:
        _record(parameters, {"uid"})
        _integer(parameters["uid"], 0)
    elif effect == "short_write" and operation == "write":
        _record(parameters, {"maximum_bytes"})
        _integer(parameters["maximum_bytes"], 1)
    elif effect == "replace_after_readback" and operation == "read":
        _record(parameters, {"destination_path", "replacement_path"})
        destination = _path(parameters["destination_path"])
        replacement = _path(parameters["replacement_path"])
        if len({target, destination, replacement}) != 3 or not all(
            any(_below(path, root) for root in roots)
            for path in (destination, replacement)
        ):
            raise ValueError("invalid readback replacement fixture paths")
    elif effect == "replace_entry" and operation == "statat":
        _record(parameters, {"replacement_path"})
        replacement = _path(parameters["replacement_path"])
        if replacement == target or not any(
            _below(replacement, root) for root in roots
        ):
            raise ValueError("invalid replacement fixture path")
    elif effect == "os_error":
        _record(parameters, {"errno"})
        _integer(parameters["errno"], 1)
    elif effect == "interrupt":
        _record(parameters, set())
    else:
        raise ValueError("unsupported fault effect for operation")


def validate_request(value):
    """Validate wire shape and lexical containment without filesystem effects.

    Physical checkout/fixture validation belongs to the owning driver before
    entry invocation. This function does not approve any actual path access.
    """
    _record(
        value,
        {"schema_version", "entry", "prepared_root", "argv", "scratch_root", "faults"},
    )
    _integer(value["schema_version"], 1)
    if value["schema_version"] != 1:
        raise ValueError("unsupported request schema")
    entry = value["entry"]
    if not isinstance(entry, str) or entry not in ENTRIES:
        raise ValueError("unknown driver entry")
    root, scratch = _path(value["prepared_root"]), _path(value["scratch_root"])
    if (
        root == Path("/")
        or scratch == Path("/")
        or root.is_relative_to(scratch)
        or scratch.is_relative_to(root)
    ):
        raise ValueError("fixture roots must be disjoint")
    argv = value["argv"]
    if not isinstance(argv, list) or not all(
        isinstance(arg, str) and "\0" not in arg for arg in argv
    ):
        raise ValueError("invalid entry arguments")
    if entry in {"results_read", "results_inventory"} and (
        len(argv) != 1 or not _below(_path(argv[0]), scratch)
    ):
        raise ValueError("results entry requires one path below scratch root")
    faults = value["faults"]
    if not isinstance(faults, list):
        raise ValueError("faults must be an array")
    for fault in faults:
        _validate_fault(fault, (root, scratch))
    return value
