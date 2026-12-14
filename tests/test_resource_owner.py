import os
import uuid

import pytest

from footman.filesystem.operations import PosixDescriptorOps
from footman.identity import (
    HostIdentity,
    RequestIdentity,
    ResourceOwner,
    _read_host_uuid,
)


@pytest.mark.parametrize(
    "failure",
    [
        FileNotFoundError("missing machine identity"),
        ValueError("invalid boot identity"),
    ],
)
def test_http_server_refuses_unverified_identity(failure):
    from typing import cast

    from footman.configuration import ConfiguredApplication
    from footman.server import create_server

    def provider():
        raise failure

    # No application access or reconciliation is permitted when identity fails.
    with pytest.raises(
        RuntimeError, match="cannot establish host ownership identity"
    ) as raised:
        create_server(cast(ConfiguredApplication, None), identity_provider=provider)
    assert raised.value.__cause__ is failure


def test_owner_encoding_round_trips_and_differs_from_output_id() -> None:
    request = RequestIdentity.create()
    owner = ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=2), 1234, request.uuid)
    encoded = owner.encode()
    assert encoded == f"{'0' * 25}1-{'0' * 25}2-000016j-{request.run_id}"
    assert ResourceOwner.decode(encoded) == owner
    assert encoded != request.run_id


@pytest.mark.parametrize(
    "part, replacement",
    [(0, "z" * 26), (1, "O" * 26), (2, "0000000"), (2, "000001"), (3, "0" * 26)],
)
def test_malformed_owner_is_not_attributable(part: int, replacement: str) -> None:
    fields = (
        ResourceOwner(uuid.UUID(int=1), uuid.UUID(int=2), 1, uuid.uuid7())
        .encode()
        .split("-")
    )
    fields[part] = replacement
    with pytest.raises(ValueError):
        ResourceOwner.decode("-".join(fields))


@pytest.mark.parametrize("failure", [None, OSError("read failed"), KeyboardInterrupt()])
def test_host_identity_read_preserves_primary_and_releases_once(
    tmp_path, monkeypatch, failure
):
    path = tmp_path / "machine-id"
    path.write_bytes(b"1" * 32 + b"\n")
    closed = []

    def close(_self, fd):
        closed.append(fd)
        os.close(fd)
        raise OSError("close failed")

    def fail_read(_fd, _length):
        assert failure is not None
        raise failure

    monkeypatch.setattr(PosixDescriptorOps, "close", close)
    if failure is not None:
        monkeypatch.setattr(os, "read", fail_read)
    with pytest.raises(type(failure) if failure is not None else OSError) as raised:
        _read_host_uuid(str(path), rb"[0-9a-f]{32}")
    if failure is not None:
        assert raised.value is failure
    else:
        assert "close failed" in str(raised.value)
    assert len(closed) == 1


@pytest.mark.parametrize(
    ("installation", "boot", "pid", "active", "error", "orphan"),
    [
        (2, 2, 4, False, None, False),
        (1, 3, 4, False, None, True),
        (1, 2, 4, False, ProcessLookupError(), True),
        (1, 2, 4, False, PermissionError(), False),
        (1, 2, 4, False, None, False),
        (1, 2, 3, False, None, True),
        (1, 2, 3, True, None, False),
    ],
)
def test_orphan_identity(installation, boot, pid, active, error, orphan, monkeypatch):
    host = HostIdentity(uuid.UUID(int=1), uuid.UUID(int=2), 3)
    owner = ResourceOwner(
        uuid.UUID(int=installation), uuid.UUID(int=boot), pid, uuid.uuid7()
    )
    calls = []

    def probe(target, sig):
        calls.append((target, sig))
        if error is not None:
            raise error

    monkeypatch.setattr(os, "kill", probe)
    assert (
        host.is_orphan(owner, active=frozenset({owner}) if active else frozenset())
        is orphan
    )
    assert calls == ([(pid, 0)] if installation == 1 and boot == 2 and pid != 3 else [])
