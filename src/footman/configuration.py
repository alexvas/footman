"""Operator-only startup configuration and the phase-only request boundary.

No filesystem reservation or command execution occurs during validation.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import posixpath
import re
import stat
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from footman.filesystem.descriptors import OwnedDescriptor
from footman.filesystem.operations import PosixDescriptorOps
from footman.snapshot_storage import SnapshotRootBinding

MAX_TIMEOUT_SECONDS = 86400
MAX_CLEANUP_GRACE_SECONDS = 300
DEFAULT_ADMISSION_TIMEOUT_SECONDS = 300.0
RESOURCE_OWNER_LABEL = "io.footman.resource-owner"
MAX_DOCKER_ID = 2147483647
_ASCII_DECIMAL = re.compile(r"[0-9]+")
# Only conventional unambiguous names qualify for the shortcut. Other
# Docker strings are still passed verbatim to the daemon for resolution.
_GROUP_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\$?")
_REQUIRED = frozenset(
    {
        "version",
        "port",
        "repository",
        "container_start_argv",
        "image_id",
        "command_argv",
        "working_directory",
        "container_snapshot_directory",
        "output_dir",
        "timeout_seconds",
        "cleanup_grace_seconds",
    }
)
_PHASE = re.compile(r"[A-Za-z0-9_-]{3,20}", re.ASCII)
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


class ConfigurationError(ValueError):
    """An operator file could not be loaded or statically validated."""


class RequestError(ValueError):
    """Input is outside the phase-only request capability."""


@dataclass(frozen=True, slots=True)
class Configuration:
    version: int
    port: int
    repository: Path
    container_start_argv: tuple[str, ...]
    image_id: str
    command_argv: tuple[str, ...]
    user: str
    working_directory: str
    snapshot_directory: Path | None
    container_snapshot_directory: str
    # output_dir is a display path, not a reparsable template: resolved names
    # can contain literal braces. Expand only output_suffix, below output_root.
    output_dir: str
    output_root: Path
    output_suffix: tuple[str, ...]
    timeout_seconds: float
    cleanup_grace_seconds: float
    admission_timeout_seconds: float = DEFAULT_ADMISSION_TIMEOUT_SECONDS
    automatic_snapshot_root: SnapshotRootBinding | None = field(
        default=None, repr=False, compare=False
    )

    @property
    def snapshot_root(self) -> Path:
        if self.snapshot_directory is not None:
            return self.snapshot_directory
        if self.automatic_snapshot_root is None:
            raise RuntimeError("automatic snapshot_directory has not been bound")
        return self.automatic_snapshot_root.path

    def validate_automatic_snapshot_root(self) -> None:
        root = self.snapshot_root
        for name, other in (
            ("repository", self.repository),
            ("output_dir", self.output_root),
        ):
            if _overlap(root, other):
                raise ConfigurationError(
                    f"configuration roots overlap: {name}={str(other)!r} and snapshot_directory={str(root)!r}"
                )

    @property
    def requires_phase(self) -> bool:
        return any("{phase}" in component for component in self.output_suffix)

    @property
    def container_working_directory(self) -> str:
        return posixpath.normpath(
            posixpath.join(
                self.container_snapshot_directory,
                self.working_directory,
            )
        )

    @property
    def identity(self) -> str:
        # Digest only effective explicit fields, never environment or file bytes.
        # Raw argv (which can contain operator secrets) is not exposed by identity.
        fields = {
            "version": self.version,
            "port": self.port,
            "repository": str(self.repository),
            "container_start_argv": self.container_start_argv,
            "image_id": self.image_id,
            "command_argv": self.command_argv,
            "user": self.user,
            "working_directory": self.working_directory,
            "snapshot_directory": (
                {"policy": "automatic"}
                if self.snapshot_directory is None
                else str(self.snapshot_directory)
            ),
            "container_snapshot_directory": self.container_snapshot_directory,
            "output_dir": self.output_dir,
            "output_root": str(self.output_root),
            "output_suffix": self.output_suffix,
            "timeout_seconds": self.timeout_seconds,
            "cleanup_grace_seconds": self.cleanup_grace_seconds,
            "admission_timeout_seconds": self.admission_timeout_seconds,
        }
        encoded = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()
        return "sha256:" + hashlib.sha256(encoded).hexdigest()


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ConfigurationError(
            f"configuration {field} must be a nonempty NUL-free string"
        )
    return value


def _decimal_id_in_range(digits: str) -> bool:
    normalized = digits.lstrip("0")
    limit = str(MAX_DOCKER_ID)
    return len(normalized) < len(limit) or (
        len(normalized) == len(limit) and normalized <= limit
    )


def is_explicit_numeric_root(user: str) -> bool:
    uid, separator, group = user.partition(":")
    if not uid or uid.strip("0"):
        return False
    if not separator:
        return True
    if _ASCII_DECIMAL.fullmatch(group):
        return _decimal_id_in_range(group)
    return _GROUP_NAME.fullmatch(group) is not None


def _docker_user(value: object) -> str:
    if type(value) is int and 0 <= value <= MAX_DOCKER_ID:
        return str(value)
    if type(value) is int or (
        isinstance(value, str)
        and _ASCII_DECIMAL.fullmatch(value) is not None
        and not _decimal_id_in_range(value)
    ):
        raise ConfigurationError(
            f"configuration user numeric UID must be between 0 and {MAX_DOCKER_ID}"
        )
    return _string(value, "user")


def _argv(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise ConfigurationError(
            f"configuration {field} must be a nonempty string array"
        )
    if any(not isinstance(arg, str) or not arg or "\x00" in arg for arg in value):
        raise ConfigurationError(f"configuration {field} must contain NUL-free strings")
    _string(value[0], field)
    return tuple(value)


def _placeholders(value: str, field: str, allowed: frozenset[str]) -> frozenset[str]:
    names = frozenset(_PLACEHOLDER.findall(value))
    remainder = _PLACEHOLDER.sub("", value)
    if names - allowed or "{" in remainder or "}" in remainder:
        raise ConfigurationError(
            f"configuration {field} contains an unsupported placeholder"
        )
    return names


def _seconds(value: object, field: str, maximum: int) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not 0 < value <= maximum
        or not math.isfinite(value)
    ):
        raise ConfigurationError(f"configuration {field} must be > 0 and <= {maximum}")
    return float(value)


def _admission_seconds(value: object) -> float:
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        try:
            seconds = float(value)
        except OverflowError:
            pass
        else:
            if seconds > 0 and math.isfinite(seconds):
                return seconds
    raise ConfigurationError(
        "configuration admission_timeout_seconds must be finite and > 0"
    )


def _host_path(value: object, field: str, base: Path) -> Path:
    path = Path(_string(value, field))
    try:
        return (base / path).resolve()
    except (OSError, RuntimeError, ValueError) as error:
        raise ConfigurationError(
            f"configuration {field} cannot be canonicalized"
        ) from error


def _overlap(first: Path, second: Path) -> bool:
    return first.is_relative_to(second) or second.is_relative_to(first)


def validate_launch_template(launch: tuple[str, ...]) -> None:
    """Structural Docker grammar, not a Docker option/existence validator."""
    field = "container_start_argv"
    for arg in launch:
        _placeholders(arg, field, frozenset({"image_id"}))
    if launch[:4] != ("docker", "run", "--detach=true", "--pull=never"):
        raise ConfigurationError(
            f"configuration {field} requires docker run --detach=true --pull=never"
        )
    try:
        delimiter = launch.index("--", 4)
    except ValueError as error:
        raise ConfigurationError(
            f"configuration {field} requires -- before {{image_id}}"
        ) from error
    for option in launch[4:delimiter]:
        name, separator, value = option.partition("=")
        if name == "--label-file" or (
            name == "--label" and value.partition("=")[0] == RESOURCE_OWNER_LABEL
        ):
            raise ConfigurationError(
                f"configuration {field} reserves {RESOURCE_OWNER_LABEL} and rejects --label-file"
            )
        if (
            not separator
            or not name.startswith("--")
            or len(name) == 2
            or name in ("--detach", "--pull")
        ):
            raise ConfigurationError(
                f"configuration {field} requires --name=value options without additional detach/pull"
            )
    if (
        launch[delimiter + 1 : delimiter + 2] != ("{image_id}",)
        or sum(arg.count("{image_id}") for arg in launch) != 1
    ):
        raise ConfigurationError(
            f"configuration {field} requires one standalone {{image_id}} at the image operand"
        )


def validate_configuration(data: Mapping[str, object], path: Path) -> Configuration:
    """Validate schema and canonical existing ancestors without creating resources."""
    unknown = data.keys() - (
        _REQUIRED | {"user", "admission_timeout_seconds", "snapshot_directory"}
    )
    missing = _REQUIRED - data.keys()
    if unknown or missing:
        raise ConfigurationError(
            f"configuration unknown fields {sorted(unknown)}; missing fields {sorted(missing)}"
        )
    if type(data["version"]) is not int or data["version"] != 1:
        raise ConfigurationError("configuration version must be 1")
    port = data["port"]
    if type(port) is not int or not 1 <= port <= 65535:
        raise ConfigurationError(
            "configuration port must be an integer from 1 to 65535"
        )
    base = path.absolute().parent
    repository = _host_path(data["repository"], "repository", base)
    if not repository.is_dir():
        raise ConfigurationError(
            "configuration repository must be an existing directory"
        )
    snapshot = (
        _host_path(data["snapshot_directory"], "snapshot_directory", base)
        if "snapshot_directory" in data
        else None
    )
    output = _string(data["output_dir"], "output_dir")
    _placeholders(output, "output_dir", frozenset({"phase", "utc_datetime"}))
    # Parse only operator-supplied components. The config directory and names
    # introduced by canonicalization are literal, even if they contain braces.
    # Everything before the first template component is the storage ancestor.
    supplied_output = Path(output)
    prefix = Path(supplied_output.anchor) if supplied_output.is_absolute() else base
    components = (
        supplied_output.parts[1:]
        if supplied_output.is_absolute()
        else supplied_output.parts
    )
    suffix: list[str] = []
    dynamic = False
    for component in components:
        dynamic = dynamic or "{" in component
        if dynamic:
            suffix.append(component)
        else:
            prefix /= component
    depth = 0
    for component in suffix:
        depth += -1 if component == ".." else 1
        if depth < 0:
            raise ConfigurationError(
                "configuration output_dir escapes its storage ancestor"
            )
    output_root = _host_path(str(prefix), "output_dir", base)
    output_template = str(output_root.joinpath(*suffix))
    roots = (
        ("repository", repository),
        ("snapshot_directory", snapshot),
        ("output_dir", output_root),
    )
    overlaps = [
        f"{name_a}={str(a)!r} and {name_b}={str(b)!r}"
        for i, (name_a, a) in enumerate(roots)
        for name_b, b in roots[i + 1 :]
        if a is not None and b is not None and _overlap(a, b)
    ]
    if overlaps:
        raise ConfigurationError("configuration roots overlap: " + "; ".join(overlaps))
    # Existing storage components must be directories; reservation revalidates
    # paths and no-follow containment at request time in the output adapter.
    for name, root in (("snapshot_directory", snapshot), ("output_dir", output_root)):
        if root is None:
            continue
        ancestor = root
        while not ancestor.exists() and ancestor != ancestor.parent:
            ancestor = ancestor.parent
        if not ancestor.is_dir():
            raise ConfigurationError(
                f"configuration {name} ancestor must be a directory"
            )
    launch = _argv(data["container_start_argv"], "container_start_argv")
    validate_launch_template(launch)
    image_id = _string(data["image_id"], "image_id")
    if re.fullmatch(r"(?:sha256:[0-9A-Fa-f]{64}|[0-9A-Fa-f]{12,64})", image_id) is None:
        raise ConfigurationError(
            "configuration image_id must be a full sha256 ID or 12–64 hexadecimal characters"
        )
    command = _argv(data["command_argv"], "command_argv")
    working = _string(data["working_directory"], "working_directory")
    working = posixpath.normpath(working)
    if working.startswith("/") or working == ".." or working.startswith("../"):
        raise ConfigurationError(
            "configuration working_directory must remain below the snapshot"
        )
    mount = _string(
        data["container_snapshot_directory"], "container_snapshot_directory"
    )
    if not mount.startswith("/"):
        raise ConfigurationError(
            "configuration container_snapshot_directory must be absolute"
        )
    mount = posixpath.normpath(mount)
    return Configuration(
        version=1,
        port=port,
        repository=repository,
        container_start_argv=launch,
        image_id=image_id,
        command_argv=command,
        user=_docker_user(data.get("user", "root")),
        working_directory=working,
        snapshot_directory=snapshot,
        container_snapshot_directory=mount,
        output_dir=output_template,
        output_root=output_root,
        output_suffix=tuple(suffix),
        timeout_seconds=_seconds(
            data["timeout_seconds"], "timeout_seconds", MAX_TIMEOUT_SECONDS
        ),
        cleanup_grace_seconds=_seconds(
            data["cleanup_grace_seconds"],
            "cleanup_grace_seconds",
            MAX_CLEANUP_GRACE_SECONDS,
        ),
        admission_timeout_seconds=_admission_seconds(
            data.get("admission_timeout_seconds", DEFAULT_ADMISSION_TIMEOUT_SECONDS)
        ),
    )


def load_configuration(path: str | Path) -> Configuration:
    """Read once through one descriptor owner, retaining operation authority."""
    path = Path(path).absolute()
    ops = PosixDescriptorOps()
    label = "operator configuration"
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    try:
        fd = os.open(path, flags)
        with OwnedDescriptor(ops, fd, label=label) as owner:
            if not stat.S_ISREG(os.fstat(owner.fd).st_mode):
                raise ConfigurationError("configuration load requires a regular file")
            chunks = []
            while chunk := os.read(owner.fd, 65536):
                chunks.append(chunk)
            try:
                data = tomllib.loads(b"".join(chunks).decode("utf-8"))
            except ValueError as error:
                # Includes invalid TOML/UTF-8 and tomllib's plain ValueError
                # when converting an integer exceeds Python's digit limit.
                raise ConfigurationError(
                    "configuration load failed: invalid TOML/UTF-8"
                ) from error
            return validate_configuration(data, path)
    except OSError as error:
        raise ConfigurationError(f"configuration load failed: {error}") from error


def validate_request(config: Configuration, value: object) -> str | None:
    if not isinstance(value, dict) or value.keys() - {"phase"}:
        raise RequestError("request must be an object containing only optional phase")
    if "phase" not in value:
        if config.requires_phase:
            raise RequestError("phase is required by output_dir")
        return None
    phase = value["phase"]
    if not isinstance(phase, str) or _PHASE.fullmatch(phase) is None:
        raise RequestError("phase must match [A-Za-z0-9_-]{3,20}")
    return phase


@dataclass(frozen=True, slots=True)
class ConfiguredApplication:
    """Process-lifetime configuration; no request can reload or override it."""

    config: Configuration

    @classmethod
    def from_path(cls, path: str | Path) -> Self:
        return cls(load_configuration(path))

    def accept[T](
        self, value: object, dispatch: Callable[[Configuration, str | None], T]
    ) -> T:
        phase = validate_request(self.config, value)
        return dispatch(self.config, phase)
