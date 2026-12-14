"""Fixed UUIDv7/Crockford identity shared by output, snapshots and results."""

from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Self

from footman.filesystem.descriptors import OwnedDescriptor
from footman.filesystem.operations import PosixDescriptorOps

_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"


def _encode_integer(integer: int, width: int) -> str:
    if not 0 <= integer < 32**width:
        raise ValueError("identity component outside encoding range")
    digits = []
    for _ in range(width):
        digits.append(_ALPHABET[integer & 31])
        integer >>= 5
    return "".join(reversed(digits))


def _decode_uuid(encoded: str) -> uuid.UUID:
    if len(encoded) != 26:
        raise ValueError("invalid encoded UUID length")
    value = 0
    for digit in encoded:
        value = value * 32 + _ALPHABET.index(digit)
    return uuid.UUID(int=value)


def _read_host_uuid(path: str, pattern: bytes) -> uuid.UUID:
    ops = PosixDescriptorOps()
    label = f"host identity {path}"
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW)
    with OwnedDescriptor(ops, fd, label=label) as owner:
        data = bytearray()
        while len(data) <= 37 and (chunk := os.read(owner.fd, 38 - len(data))):
            data.extend(chunk)
        value = bytes(data).removesuffix(b"\n")
        if re.fullmatch(pattern, value) is None:
            raise ValueError(f"invalid host identity: {path}")
        identity = uuid.UUID(value.decode("ascii"))
        if not identity.int:
            raise ValueError(f"empty host identity: {path}")
        return identity


@dataclass(frozen=True, slots=True)
class HostIdentity:
    installation: uuid.UUID
    boot: uuid.UUID
    pid: int

    @classmethod
    def current(cls) -> Self:
        return cls(
            _read_host_uuid("/etc/machine-id", rb"[0-9a-f]{32}"),
            _read_host_uuid(
                "/proc/sys/kernel/random/boot_id",
                rb"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
            ),
            os.getpid(),
        )

    def owner(self) -> ResourceOwner:
        return ResourceOwner(self.installation, self.boot, self.pid, uuid.uuid7())

    def is_orphan(
        self, owner: ResourceOwner, *, active: frozenset[ResourceOwner]
    ) -> bool:
        if owner.installation != self.installation or owner in active:
            return False
        if owner.boot != self.boot or owner.pid == self.pid:
            return True
        try:
            os.kill(owner.pid, 0)
        except ProcessLookupError:
            return True
        except OSError:
            # Unobservable does not mean absent.
            return False
        return False


@dataclass(frozen=True, slots=True)
class ResourceOwner:
    installation: uuid.UUID
    boot: uuid.UUID
    pid: int
    run: uuid.UUID

    def __post_init__(self) -> None:
        if not 0 < self.pid <= 2**31 - 1 or self.run.version != 7:
            raise ValueError("invalid resource owner PID or run UUID")

    def encode(self) -> str:
        return "-".join(
            (
                _encode_integer(self.installation.int, 26),
                _encode_integer(self.boot.int, 26),
                _encode_integer(self.pid, 7),
                _encode_integer(self.run.int, 26),
            )
        )

    @classmethod
    def decode(cls, encoded: str) -> Self:
        installation, boot, process, run = encoded.split("-")
        if len(process) != 7:
            raise ValueError("invalid resource owner PID length")
        pid = 0
        for digit in process:
            pid = pid * 32 + _ALPHABET.index(digit)
        return cls(
            _decode_uuid(installation), _decode_uuid(boot), pid, _decode_uuid(run)
        )


@dataclass(frozen=True, slots=True)
class RequestIdentity:
    uuid: uuid.UUID
    run_id: str
    utc_timestamp: str
    utc_datetime: str

    @classmethod
    def create(cls) -> Self:
        value = uuid.uuid7()
        # Integer epoch arithmetic preserves millisecond boundaries exactly.
        instant = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=value.time)
        return cls(
            value,
            _encode_integer(value.int, 26),
            instant.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            instant.strftime("%Y%m%dT%H%M%S") + f"{value.time % 1000:03d}Z",
        )
