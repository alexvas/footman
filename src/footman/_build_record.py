"""Data rules for Footman's small source-provenance record."""

import json
import os
import re
import stat
from pathlib import Path

from footman.filesystem.descriptors import OwnedDescriptor
from footman.filesystem.operations import PosixDescriptorOps

RECORD_LIMIT = 4096
_COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
# The wheel writer uses Hatchling's normalized version spelling.
_VERSION = re.compile(
    r"(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?(?:\.dev[0-9]+)?(?:\+[a-z0-9]+(?:\.[a-z0-9]+)*)?"
)
_OPS = PosixDescriptorOps()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate build-record field")
    return obj


def _source_fields(value: object) -> dict[str, str] | None:
    if not isinstance(value, dict):
        return None
    commit = value.get("commit")
    if not isinstance(commit, str):
        return None
    if set(value) == {"commit"} and (commit == "unknown" or _COMMIT.fullmatch(commit)):
        return {"commit": commit}
    if (
        set(value) == {"commit", "source"}
        and _COMMIT.fullmatch(commit)
        and value["source"] == "working-tree"
    ):
        return {"commit": commit, "source": "working-tree"}
    return None


def _decode(payload: bytes) -> object:
    if len(payload) > RECORD_LIMIT:
        return None
    try:
        return json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)
    except ValueError, RecursionError:
        return None


def parse_source_record(payload: bytes) -> dict[str, str] | None:
    return _source_fields(_decode(payload))


def _read_wheel_payload(path: Path) -> bytes:
    label = "installed Footman build record"
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = _OPS.openat(None, str(path), flags)
    with OwnedDescriptor(_OPS, fd, label=label) as owner:
        if not stat.S_ISREG(_OPS.fstat(owner.fd).st_mode):
            raise ValueError("build record is not a regular file")
        data = bytearray()
        while len(data) <= RECORD_LIMIT:
            chunk = _OPS.read(owner.fd, RECORD_LIMIT + 1 - len(data))
            if not chunk:
                return bytes(data)
            data.extend(chunk)
        raise ValueError("build record exceeds the size limit")


def read_installed_record() -> dict[str, str]:
    value = _decode(_read_wheel_payload(Path(__file__).with_name("build-info.json")))
    if isinstance(value, dict):
        version = value.pop("version", None)
        fields = _source_fields(value)
        if (
            isinstance(version, str)
            and _VERSION.fullmatch(version)
            and fields is not None
        ):
            return fields | {"version": version}
    raise ValueError("invalid build record")
