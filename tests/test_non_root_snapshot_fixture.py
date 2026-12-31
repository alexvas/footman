import json
import os
import sys
import time

import pytest

from host_tests import non_root_snapshot as fixture
from host_tests.execution import Commands


def test_prepare_stages_literal_fixture_and_config_without_docker(tmp_path):
    commands = Commands(tmp_path, time.monotonic() + 30)
    config = tmp_path / "case" / "footman.toml"
    fixture.prepare_case(config, "dev:dev", commands)
    cfg = fixture.check_config(config, "dev:dev")
    assert all(command["argv"][0] == "git" for command in commands.records)
    assert (
        fixture.git(commands, cfg.repository, "show", ":nested/payload")
        == fixture.STAGED
    )
    assert fixture.git(commands, cfg.repository, "show", ":link") == b"nested"
    index = fixture.git(commands, cfg.repository, "ls-files", "--stage")
    assert b"100755 " in index and b"120000 " in index
    assert fixture.source_observation(cfg.repository)["worktree"] == fixture.DIRTY.hex()
    with pytest.raises(ValueError, match="approved fixture"):
        fixture.check_config(config, "root")


@pytest.mark.parametrize("line_ending", [b"\n", b"\r\n"])
def test_configured_probe_observes_then_mutates_copied_tree_only(tmp_path, line_ending):
    commands = Commands(tmp_path, time.monotonic() + 30)
    config = tmp_path / "case" / "footman.toml"
    fixture.prepare_case(config, "dev:dev", commands)
    source = config.parent / "repo"
    copied = config.parent / "snapshots" / "example"
    fixture.mkdir(copied)
    fixture.mkdir(copied / "nested")
    fixture.evidence.write(copied / "probe.py", fixture.PROBE)
    (copied / "probe.py").chmod(0o755)
    copied_bytes = fixture.STAGED.removesuffix(b"\n") + line_ending
    fixture.evidence.write(copied / "nested/payload", copied_bytes)
    (copied / "nested/payload").chmod(0o644)
    (copied / "link").symlink_to("nested")
    if copied_bytes == fixture.STAGED:
        fixture.verify_export(
            fixture.export_observation(copied), os.geteuid(), os.getegid()
        )
    before = fixture.source_observation(source)
    actual = commands.run([sys.executable, "-I", "./probe.py"], copied)
    expected = json.loads(fixture.expected_probe(os.geteuid(), os.getegid()))
    expected["cwd"] = str(copied)
    expected["before"] = copied_bytes.hex()
    assert json.loads(actual["stdout"]) == expected
    if copied_bytes == fixture.STAGED:
        assert (
            fixture.verify_probe(actual["stdout"], os.geteuid(), os.getegid())
            == copied_bytes
        )
    else:
        with pytest.raises(AssertionError, match="staged bytes mismatch"):
            fixture.verify_probe(actual["stdout"], os.geteuid(), os.getegid())
    assert fixture.source_observation(source) == before
    if os.geteuid() != 0:
        with pytest.raises(
            ValueError, match="host export metadata or contents changed"
        ):
            fixture.verify_export(
                fixture.export_observation(copied), os.geteuid(), os.getegid()
            )
    assert "created" not in json.loads(fixture.expected_probe(0, 0))


@pytest.mark.parametrize(
    ("uid", "gid", "wrong_owner"),
    [(1000, 1000, [0, 0]), (1000, 1000, [1000, 0]), (0, 0, [0, 1000])],
)
def test_rejects_wrong_destination_owner_even_with_correct_descendants(
    uid, gid, wrong_owner
):
    observed = json.loads(fixture.expected_probe(uid, gid))
    observed["destination_owner"] = wrong_owner
    with pytest.raises(ValueError, match="destination ownership mismatch"):
        fixture.verify_probe(json.dumps(observed).encode(), uid, gid)


@pytest.mark.parametrize(
    ("key", "altered"),
    [
        ("modified", b"modified in container\r\n"),
        ("created", b"created in container\r\n"),
    ],
)
def test_rejects_normalizable_post_mutation_bytes(key, altered):
    observed = json.loads(fixture.expected_probe(1000, 1000))
    observed[key] = altered.hex()
    with pytest.raises(ValueError, match=f"{key} bytes mismatch"):
        fixture.verify_probe(json.dumps(observed).encode(), 1000, 1000)


def test_measurement_rejects_wrong_host_before_docker(tmp_path, monkeypatch):
    monkeypatch.setattr(fixture.socket, "gethostname", lambda: "not-fua")
    base = tmp_path / "acceptance"
    with pytest.raises(ValueError, match="requires docker-dev on fua"):
        fixture.run(
            tmp_path / "deployment.fake",
            base / "non-root/footman.toml",
            base / "named-root/footman.toml",
            prepare=False,
        )
    assert not base.exists()
