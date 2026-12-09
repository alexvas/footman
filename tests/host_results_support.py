"""Docker-free results accounting, never an operator-run evidence collector.

A reservation loser has no claim. Claims require an independently recorded
successful reservation, not a directory diff. Unknown changes stop deletion.
All descriptor acquisition/release delegates to directory capabilities or the
existing sole-owner JSON helpers. Evidence lives outside the deletion targets.
"""

import hashlib
import json
import os
import stat
from pathlib import Path

from footman.filesystem.cleanup import CleanupFailures
from footman.filesystem.descriptors import (
    DescriptorError,
    DirectoryDescriptor,
    OwnedDescriptor,
)
from footman.filesystem.operations import DescriptorOps, PosixDescriptorOps
from tests import host_acceptance_contract_support as h
from tests import mcp_provenance as p

DEFAULT_BASE = Path("/tmp/gorshochek/ephemeral/footman.git/host-acceptance")


def read_accepted_report(path, *, ops: DescriptorOps | None = None):
    """Read only the supplied report; validate its local completion envelope.

    Test-support readback, not full host acceptance/provenance verification.
    Parsing and validation run inside the existing sole-owner read scope so an
    ordinary close failure cannot replace a validation error or interruption.
    No directory search, mtime selection or fallback to another report exists.
    """
    path = Path(path)

    selected = PosixDescriptorOps() if ops is None else ops
    return _read_path(
        path,
        selected,
        transform=lambda data: _accept_report(data, path.parent.name),
        shared=_shared_path(path),
    )


def _accept_report(data, run_name):
    value = json.loads(data.decode("utf-8"), object_pairs_hook=p.unique)
    h.check(isinstance(value, dict), "report must be an object")
    h.check(
        type(value.get("schema_version")) is int and value["schema_version"] == 1,
        "unsupported report schema",
    )
    h.check(value.get("state") == "final", "report is not final")
    h.check(value.get("success") is True, "report is not successful")
    h.check(value.get("run_id") == run_name, "report run identity mismatch")
    root = value.get("repository_root")
    h.check(
        isinstance(root, str) and Path(root).is_absolute(),
        "report repository root must be absolute",
    )
    return value


def _shared_path(path):
    path = Path(path)
    return path.is_absolute() and ".." not in path.parts


def _identity(info):
    return info.st_dev, info.st_ino


def _check_base(owner, base, expected, ops):
    base = Path(base)
    h.check(_identity(ops.fstat(owner.fd)) == expected, "results base identity changed")
    # Re-walk the parent securely: lstat(base) would still follow symlinks in
    # intermediate components, even if they lead back to this same inode.
    with DirectoryDescriptor.open_secure_path(
        ops, base.parent, require_owner=not _shared_path(base)
    ) as parent:
        info = parent.stat_child(base.name, follow_symlinks=False)
        h.check(
            stat.S_ISDIR(info.st_mode) and _identity(info) == expected,
            "results base identity changed",
        )


def _read_file(directory, name, expected, ops, *, transform=lambda data: data):
    """Borrow the directory; give the no-follow leaf fd exactly one owner."""
    base = directory.child_basename(name)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    label = "MCP input" if expected is None else "results inventory file"
    fd = ops.openat(directory.fd, base, flags)
    with OwnedDescriptor(ops, fd, label=label) as owner:
        info = ops.fstat(owner.fd)
        if expected is None:
            p.require(stat.S_ISREG(info.st_mode), "input must be a regular file")
        else:
            h.check(
                stat.S_ISREG(info.st_mode) and _identity(info) == expected,
                "results file identity changed",
            )
        chunks = []
        while chunk := ops.read(owner.fd, 65536):
            chunks.append(chunk)
        return transform(b"".join(chunks))


def _read_path(path, ops, *, transform=lambda data: data, shared=False):
    with DirectoryDescriptor.open_secure_path(
        ops, path.parent, require_owner=not shared
    ) as parent:
        return _read_file(parent, path.name, None, ops, transform=transform)


def _write_evidence(path, data, ops):
    with DirectoryDescriptor.open_secure_path(ops, path.parent) as parent:
        label = "MCP exclusive evidence"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        name = parent.child_basename(path.name)
        fd = ops.openat(parent.fd, name, flags, 0o600)
        with OwnedDescriptor(ops, fd, label=label) as owner:
            remaining = memoryview(data)
            while remaining:
                count = ops.write(owner.fd, remaining)
                p.require(count > 0, "evidence write made no progress")
                remaining = remaining[count:]
            ops.fsync(owner.fd)
        ops.fsync(parent.fd)


def _opaque_entry(name, info):
    return {
        "path": name,
        "kind": stat.S_IFMT(info.st_mode),
        "device": info.st_dev,
        "inode": info.st_ino,
    }


def _matches_run(info, identity):
    return stat.S_ISDIR(info.st_mode) and _identity(info) == identity


def _inventory(owner, ops, *, shared=False, claims=None, skip_top_level=None):
    entries = []

    def visit(directory, relative):
        for name in sorted(directory.list_names()):
            if not relative.parts and name == skip_top_level:
                continue  # The sentinel is inspected and settled independently.
            info = directory.stat_child(name)
            path = relative / name
            if claims is not None and not relative.parts:
                if name not in claims:
                    entries.append(_opaque_entry(name, info))
                    continue
                h.check(
                    _matches_run(info, claims[name]), "reserved run identity changed"
                )
            record = {
                "path": path.as_posix(),
                "mode": stat.S_IMODE(info.st_mode),
                "device": info.st_dev,
                "inode": info.st_ino,
            }
            if stat.S_ISDIR(info.st_mode):
                record["kind"] = "directory"
                with directory.open_directory(name, require_owner=not shared) as child:
                    if claims is not None and not relative.parts:
                        opened = ops.fstat(child.fd)
                        h.check(
                            _matches_run(opened, claims[name]),
                            "reserved run identity changed",
                        )
                    visit(child, path)
            elif stat.S_ISREG(info.st_mode):
                record.update(
                    kind="file",
                    sha256=hashlib.sha256(
                        _read_file(directory, name, _identity(info), ops)
                    ).hexdigest(),
                )
            elif stat.S_ISLNK(info.st_mode):
                record.update(kind="link", target=ops.readlinkat(directory.fd, name))
            else:
                raise ValueError(f"unsupported results entry: {path}")
            entries.append(record)

    visit(owner, Path())
    return sorted(entries, key=lambda entry: entry["path"])


def _inspect_sentinel(owner, name, identity, baseline, ops):
    try:
        info = owner.stat_child(name)
        h.check(_matches_run(info, identity), "sentinel identity changed")
        with owner.open_directory(name) as child:
            opened = ops.fstat(child.fd)
            h.check(_matches_run(opened, identity), "sentinel identity changed")
            observed = [
                {
                    "path": ".",
                    "kind": "directory",
                    "mode": stat.S_IMODE(opened.st_mode),
                    "device": opened.st_dev,
                    "inode": opened.st_ino,
                },
                *_inventory(child, ops),
            ]
        current = owner.stat_child(name)
        h.check(_matches_run(current, identity), "sentinel identity changed")
        h.check(observed == baseline, "claimed tree changed")
    except (OSError, DescriptorError, ValueError, AssertionError) as error:
        raise AssertionError(f"sentinel preservation: {error}") from error
    return [
        {**entry, "path": (Path(name) / entry["path"]).as_posix()} for entry in observed
    ]


def _snapshot(base, expected_identity, ops, *, claims=None, sentinel_check=None):
    shared = _shared_path(base)
    with DirectoryDescriptor.open_secure_path(
        ops, base, require_owner=not shared
    ) as owner:
        identity = _identity(ops.fstat(owner.fd))
        expected = identity if expected_identity is None else expected_identity
        _check_base(owner, base, expected, ops)
        if claims is None:
            entries = _inventory(owner, ops, shared=shared)
        else:
            if sentinel_check is None:
                entries = _inventory(owner, ops, shared=shared, claims=claims)
            else:
                entries = _inventory(
                    owner,
                    ops,
                    shared=shared,
                    claims=claims,
                    skip_top_level=sentinel_check[0],
                )
            for name, claimed_identity in claims.items():
                h.check(
                    _matches_run(owner.stat_child(name), claimed_identity),
                    "reserved run identity changed",
                )
            if sentinel_check is not None:
                sentinel, expected_run, baseline, failures = sentinel_check

                def inspect():
                    entries.extend(
                        _inspect_sentinel(owner, sentinel, expected_run, baseline, ops)
                    )

                failures.run(inspect, ordinary=(Exception,))
        _check_base(owner, base, expected, ops)
        return identity, sorted(entries, key=lambda entry: entry["path"])


def inventory(base, *, expected_identity=None, ops: DescriptorOps | None = None):
    """Descriptor-relative traversal; no cache exclusions or link following."""
    selected = PosixDescriptorOps() if ops is None else ops
    return _snapshot(base, expected_identity, selected)[1]


def _preserved_subtree(entries, name):
    prefix = Path(name)
    return [
        {**entry, "path": Path(entry["path"]).relative_to(prefix).as_posix()}
        for entry in entries
        if Path(entry["path"]).is_relative_to(prefix)
    ]


def read_relative_file(directory, parts, expected, ops):
    """Read a file beneath a held directory through no-follow child opens."""
    if len(parts) == 1:
        return _read_file(directory, parts[0], expected, ops)
    with directory.open_directory(parts[0]) as child:
        return read_relative_file(child, parts[1:], expected, ops)


def _verify_preserved_leaf(directory, name, entry, ops):
    info = directory.stat_child(name)
    kind = (
        "directory"
        if stat.S_ISDIR(info.st_mode)
        else "file"
        if stat.S_ISREG(info.st_mode)
        else "link"
        if stat.S_ISLNK(info.st_mode)
        else "unsupported"
    )
    h.check(
        kind == entry["kind"]
        and _identity(info) == (entry["device"], entry["inode"])
        and stat.S_IMODE(info.st_mode) == entry["mode"],
        "results changed since preservation",
    )
    if kind == "file":
        data = _read_file(directory, name, (entry["device"], entry["inode"]), ops)
        h.check(
            hashlib.sha256(data).hexdigest() == entry["sha256"],
            "results changed since preservation",
        )
    elif kind == "link":
        h.check(
            ops.readlinkat(directory.fd, name) == entry["target"],
            "results changed since preservation",
        )


def _remove(parent, name, expected, preserved, ops):
    """Delete only the preserved allowlist, never freshly discovered entries."""
    records = {entry["path"]: entry for entry in preserved}
    info = parent.stat_child(name)
    h.check((info.st_dev, info.st_ino) == expected, "owned run identity changed")
    with parent.open_directory(name) as child:
        info = ops.fstat(child.fd)
        h.check(_identity(info) == expected, "owned run identity changed")
        h.check(
            records["."]["kind"] == "directory"
            and (records["."]["device"], records["."]["inode"]) == expected
            and records["."]["mode"] == stat.S_IMODE(info.st_mode),
            "results changed since preservation",
        )
        contents = [entry for entry in preserved if entry["path"] != "."]
        h.check(
            _inventory(child, ops) == contents, "results changed since preservation"
        )
        names = sorted(child.list_names())
        allowed = sorted({entry["path"].split("/")[0] for entry in contents})
        h.check(names == allowed, "results changed since preservation")
        for leaf in names:
            entry = records[leaf]
            _verify_preserved_leaf(child, leaf, entry, ops)
            if entry["kind"] == "directory":
                _remove(
                    child,
                    leaf,
                    (entry["device"], entry["inode"]),
                    _preserved_subtree(contents, leaf),
                    ops,
                )
            else:
                child.unlink_child(leaf)
        h.check(not child.list_names(), "unrecorded results descendants after cleanup")
    info = parent.stat_child(name)
    h.check((info.st_dev, info.st_ino) == expected, "owned run identity changed")
    parent.remove_child_directory(name)


class ResultsLedger:
    """Explicit test-only path claims; never automatically adopts operator runs."""

    def __init__(
        self,
        base,
        evidence,
        *,
        created_base_receipt=None,
        disposable_venv_profiles=(),
        quiescence=None,
        ops: DescriptorOps | None = None,
        opaque_unclaimed=False,
    ):
        h.check(type(opaque_unclaimed) is bool, "opaque_unclaimed must be boolean")
        self._opaque_unclaimed = opaque_unclaimed
        self._sentinel_baseline = None
        self.claims = {}
        self.ops = PosixDescriptorOps() if ops is None else ops
        # Opt-in only for the fixed prepared integration layout, never a broad
        # basename exclusion. All omitted payload bytes remain in the inventory
        # and the unchanged pre-deletion identity/content checks.
        h.check(
            type(disposable_venv_profiles) is tuple
            and all(
                type(profile) is str
                and profile
                in {"staged_bytes", "argv", "command_status", "cleanup", "normal"}
                for profile in disposable_venv_profiles
            )
            and len(set(disposable_venv_profiles)) == len(disposable_venv_profiles),
            "invalid disposable venv profiles",
        )
        h.check(quiescence is None or callable(quiescence), "invalid quiescence guard")
        self.quiescence = quiescence
        self.disposable_venv_profiles = disposable_venv_profiles
        self.base = Path(base)
        self.evidence = Path(evidence)
        h.check(
            not self.evidence.is_relative_to(self.base),
            "test evidence must be outside cleanup targets",
        )
        expected = None
        if created_base_receipt is not None:
            h.check(
                created_base_receipt["path"] == str(self.base),
                "wrong created base path",
            )
            expected = (created_base_receipt["device"], created_base_receipt["inode"])
            h.check(
                all(type(value) is int for value in expected), "invalid base receipt"
            )
        self.base_identity, observed = _snapshot(
            self.base,
            expected,
            self.ops,
            claims=self.claims if self.opaque_unclaimed else None,
        )
        # A successful exclusive mkdir receipt proves an initially empty base.
        # Descendants observed later still need independent reservation claims;
        # unknown entries remain unowned and prevent cleanup. Never rebind an
        # existing ledger to a replacement identity.
        self.before = observed if created_base_receipt is None else []
        if created_base_receipt is not None:
            self._write(
                self.evidence / "created-base.json",
                p.canonical({"receipt": created_base_receipt, "observed": observed}),
            )
        self._write(
            self.evidence / "base-identity.json",
            p.canonical({"path": str(self.base), "identity": self.base_identity}),
        )
        self.attempted = False
        self.failure = None
        self.reconciliation_failure = None
        self.after = None
        self._write(self.evidence / "before.json", p.canonical(self.before))

    @property
    def opaque_unclaimed(self):
        return self._opaque_unclaimed

    def observe(self):
        return self._observe(self.claims)

    def observe_residue(self):
        return self._observe({})

    def _observe(self, claims, *, sentinel_check=None):
        if self.opaque_unclaimed:
            return _snapshot(
                self.base,
                self.base_identity,
                self.ops,
                claims=claims,
                sentinel_check=sentinel_check,
            )[1]
        return inventory(self.base, expected_identity=self.base_identity, ops=self.ops)

    def capture_sentinel(self, name):
        h.check(name in self.claims, "sentinel has no reservation receipt")
        self._sentinel_baseline = (name, _preserved_subtree(self.observe(), name))

    def _write(self, path, data):
        _write_evidence(path, data, self.ops)

    def claim_receipt(self, receipt):
        h.check(
            receipt.get("operation") == "exclusive-mkdir-success",
            "unverified reservation receipt",
        )
        identity = (receipt["device"], receipt["inode"])
        h.check(
            all(type(value) is int for value in identity),
            "invalid reservation identity",
        )
        path = Path(receipt["path"])
        if path.name in self.claims:
            h.check(
                self.claims[path.name] == identity and path.parent == self.base,
                "reservation receipt changed",
            )
            return
        self.claim(path, reservation_succeeded=True, reservation_identity=identity)

    def claim(self, path, *, reservation_succeeded, reservation_identity=None):
        path = Path(path)
        h.check(reservation_succeeded is True, "failed reservation grants no ownership")
        if self.opaque_unclaimed:
            h.check(
                isinstance(reservation_identity, tuple)
                and len(reservation_identity) == 2
                and all(type(value) is int for value in reservation_identity),
                "opaque run claim requires an acquisition-time device/inode",
            )
        h.check(path.parent == self.base, "run is not an immediate base child")
        h.check(not self.attempted, "cleanup already attempted")
        h.check(path.name not in self.claims, "duplicate run claim")
        h.check(
            all(entry["path"].split("/")[0] != path.name for entry in self.before),
            "pre-existing run is unowned",
        )
        with DirectoryDescriptor.open_secure_path(
            self.ops, self.base, require_owner=not _shared_path(self.base)
        ) as parent:
            _check_base(parent, self.base, self.base_identity, self.ops)
            info = parent.stat_child(path.name)
            h.check(stat.S_ISDIR(info.st_mode), "run must not be a symlink")
            if reservation_identity is not None:
                h.check(
                    _identity(info) == reservation_identity,
                    "reserved run identity changed",
                )
            _check_base(parent, self.base, self.base_identity, self.ops)
        self.claims[path.name] = _identity(info)
        self._write(
            self.evidence / ("claim-" + path.name + ".json"),
            p.canonical({"path": str(path), "identity": self.claims[path.name]}),
        )

    def select_reports(self, names, *, count):
        before = {entry["path"].split("/")[0] for entry in self.before}
        created = set(names) - before
        h.check(
            created == self.claims.keys() and len(self.claims) == count,
            "new directory/report is not a reservation receipt",
        )
        for name, expected in sorted(self.claims.items()):
            run = self.base / name
            with DirectoryDescriptor.open_secure_path(
                self.ops, self.base, require_owner=not _shared_path(self.base)
            ) as parent:
                _check_base(parent, self.base, self.base_identity, self.ops)
                info = parent.stat_child(name)
                h.check(
                    stat.S_ISDIR(info.st_mode) and _identity(info) == expected,
                    "reserved run identity changed",
                )
                with parent.open_directory(name) as child:
                    h.check(
                        _identity(self.ops.fstat(child.fd)) == expected,
                        "reserved run identity changed",
                    )
                    report = _read_file(
                        child,
                        "report.json",
                        None,
                        self.ops,
                        transform=lambda data, run_name=name: _accept_report(
                            data, run_name
                        ),
                    )
            yield run, report

    def finish(self, primary=None):
        if self.attempted:
            if self.failure is not None:
                raise self.failure
            return
        self.attempted = True
        try:
            if self.quiescence is not None:
                barrier = CleanupFailures(primary)
                original_interruptions = len(barrier.interruptions)
                barrier.run(self.quiescence, ordinary=(Exception,))
                if (
                    barrier.ordinary_failures
                    or barrier.unexpected
                    or len(barrier.interruptions) > original_interruptions
                ):
                    selected = barrier.complete()
                    # complete() leaves an ordinary original primary with its
                    # caller; do not interpret that None as a passed barrier.
                    if selected is None:
                        selected = primary
                    if selected is not None:
                        raise selected
            failures = CleanupFailures(primary)
            retained_sentinel = None
            if self._sentinel_baseline is None:
                self.after = self.observe()
            else:
                name, baseline = self._sentinel_baseline
                siblings = {
                    key: value for key, value in self.claims.items() if key != name
                }
                self.after = self._observe(
                    siblings,
                    sentinel_check=(name, self.claims[name], baseline, failures),
                )
                if _preserved_subtree(self.after, name) != baseline:
                    retained_sentinel = name
            cleanable = {
                name: identity
                for name, identity in self.claims.items()
                if name != retained_sentinel
            }
            omitted = {
                f"{name}/{profile}/workspace/venv"
                for name in cleanable
                for profile in self.disposable_venv_profiles
            }
            entries = {entry["path"]: entry for entry in self.after}
            omitted = {path for path in omitted if path in entries}
            h.check(
                all(entries[path]["kind"] == "directory" for path in omitted),
                "disposable venv root must be a directory",
            )
            self._write(
                self.evidence / "after.json",
                p.canonical(
                    {
                        "base_identity": self.base_identity,
                        "inventory": self.after,
                        "owned": self.claims,
                        "omitted_venv_payloads": sorted(omitted),
                    }
                ),
            )
            # A rename of the already-reported sentinel may leave its inode at
            # a new name. Keep that alias opaque and unowned, without excusing
            # any change to a pre-existing entry or any other unclaimed node.
            prior_names = {entry["path"].split("/")[0] for entry in self.before}
            lost_identity = self.claims.get(retained_sentinel)
            untouched = [
                entry
                for entry in self.after
                if entry["path"].split("/")[0] not in self.claims
                and not (
                    entry["path"] not in prior_names
                    and entry["kind"] == stat.S_IFDIR
                    and (entry["device"], entry["inode"]) == lost_identity
                )
            ]
            h.check(untouched == self.before, "unknown or changed pre-existing results")
            # Preserve every evidence file, including partial/binary output,
            # before deletion. Only explicitly declared disposable venv payload
            # copies are omitted; their complete inventory and removal checks
            # are unchanged. Symlinks remain records, never read targets.
            retained = self.evidence / "retained"
            retained.mkdir()
            with DirectoryDescriptor.open_secure_path(
                self.ops, self.base, require_owner=not _shared_path(self.base)
            ) as parent:
                _check_base(parent, self.base, self.base_identity, self.ops)
                for name, identity in cleanable.items():
                    files = [
                        entry
                        for entry in self.after
                        if entry["path"].split("/")[0] == name
                        and entry["kind"] == "file"
                        and not any(
                            Path(entry["path"]).is_relative_to(path) for path in omitted
                        )
                    ]
                    if not files:
                        continue
                    info = parent.stat_child(name, follow_symlinks=False)
                    h.check(
                        _matches_run(info, identity),
                        "reserved run identity changed during preservation",
                    )
                    with parent.open_directory(name) as run:
                        h.check(
                            _matches_run(self.ops.fstat(run.fd), identity),
                            "reserved run identity changed during preservation",
                        )
                        for entry in files:
                            relative = Path(entry["path"])
                            data = read_relative_file(
                                run,
                                relative.parts[1:],
                                (entry["device"], entry["inode"]),
                                self.ops,
                            )
                            h.check(
                                hashlib.sha256(data).hexdigest() == entry["sha256"],
                                "results changed during preservation",
                            )
                            destination = retained / relative
                            destination.parent.mkdir(parents=True, exist_ok=True)
                            self._write(destination, data)
            with DirectoryDescriptor.open_secure_path(
                self.ops, self.base, require_owner=not _shared_path(self.base)
            ) as parent:
                _check_base(parent, self.base, self.base_identity, self.ops)

                def remove_claim(name, identity):
                    _check_base(parent, self.base, self.base_identity, self.ops)
                    _remove(
                        parent,
                        name,
                        identity,
                        _preserved_subtree(self.after, name),
                        self.ops,
                    )
                    _check_base(parent, self.base, self.base_identity, self.ops)

                for name, identity in cleanable.items():
                    failures.run(
                        lambda n=name, i=identity: remove_claim(n, i),
                        ordinary=(Exception,),
                    )
                selected = failures.complete()
                if selected is not None:
                    raise selected
                if retained_sentinel is not None:
                    # complete() leaves an active ordinary primary authoritative.
                    assert primary is not None
                    raise primary
                _check_base(parent, self.base, self.base_identity, self.ops)
            h.check(
                self.observe_residue() == self.before,
                "undeclared residue after cleanup",
            )
            self._write(
                self.evidence / "reconciled.json",
                p.canonical(
                    {
                        "complete": True,
                        "owned_paths": [str(self.base / n) for n in self.claims],
                    }
                ),
            )
        except BaseException as error:
            self.failure = error
            raise
