"""Read a small test archive at the executable boundary, after real EOF."""

import base64
import io
import sys
import tarfile


def observe_copy_stdin():
    raw = sys.stdin.buffer.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError("copy fixture exceeds its observation limit")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        entries = []
        for entry in archive:
            data = None
            if entry.isfile():
                member = archive.extractfile(entry)
                assert member is not None
                with member:
                    data = base64.b64encode(member.read()).decode()
            entries.append(
                {
                    "name": entry.name,
                    "uid": entry.uid,
                    "gid": entry.gid,
                    "mode": entry.mode,
                    "type": entry.type.decode("ascii"),
                    "link": entry.linkname,
                    "data": data,
                }
            )
        # tarfile may accept a stream ending just after the last padded member.
        # Require both end-of-archive blocks; reading until EOF alone isn't enough.
        if raw[archive.offset : archive.offset + 1024] != bytes(1024):
            raise ValueError("copy fixture is missing the tar end-of-archive blocks")
    return entries
