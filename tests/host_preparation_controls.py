"""Authored verifier inputs; not producer or permission evidence."""

from copy import deepcopy


def named_root_manifest(baseline):
    manifest = deepcopy(baseline)
    operations = manifest["infrastructure_operations"]
    operations[:] = [op for op in operations if op["name"] != "resolve-exec-uid"]
    position = next(i for i, op in enumerate(operations) if op["name"] == "cp") + 1
    probe = deepcopy(operations[position - 1])
    probe.update(
        name="resolve-exec-uid",
        argv=["docker", "exec", "-u", "root", manifest["container_id"], "id", "-u"],
    )
    probe["stdout"].update(observed_bytes=2, retained_bytes=2, excerpt_base64="MAo=")
    operations.insert(position, probe)
    return manifest
