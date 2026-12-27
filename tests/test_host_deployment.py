"""Operator deployment from a disposable, locally edited source tree."""

import io
import json
import os
import shutil
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from email.parser import BytesParser
from pathlib import Path

import pytest

from tests.acceptance_build_support import command
from tests.dispatcher_harness import GitFixture, read_bytes, write_bytes

ROOT = Path(__file__).resolve().parents[1]
MARKER = "local working tree marker"


def _success(observation):
    assert observation["status"] == 0, observation
    return observation["stdout"]


@pytest.fixture
def deployment_source(tmp_path):
    source = tmp_path / "source tree"
    source.mkdir()
    for name in ("README.md", "pyproject.toml"):
        shutil.copyfile(ROOT / name, source / name)
    shutil.copytree(
        ROOT / "src" / "footman",
        source / "src" / "footman",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    backend = Path("src/_footman_build_backend.py")
    write_bytes(source / backend, read_bytes(ROOT / backend))
    scripts = source / "scripts"
    scripts.mkdir()
    script = scripts / "deploy-footman"
    shutil.copy2(ROOT / "scripts" / script.name, script)
    marker = source / "src" / "footman" / "_deployment_marker.py"
    canary = tmp_path / "started"
    marker_text = (
        "from pathlib import Path\n"
        f"MARKER = {MARKER!r}\n"
        f"def main():\n    Path({str(canary)!r}).touch()\n"
    )
    marker.write_text(marker_text)
    metadata = source / "pyproject.toml"
    metadata.write_text(
        metadata.read_text().replace(
            "footman.startup:main", "footman._deployment_marker:main"
        )
    )
    cwd = tmp_path / "neutral"
    cwd.mkdir()
    temp_root = tmp_path / "temp root"
    temp_root.mkdir()
    env = dict(os.environ, TMPDIR=str(temp_root))
    env.pop("PYTHONPATH", None)
    wheelhouse = env.pop("FOOTMAN_DEPLOY_TEST_WHEELHOUSE", None)
    assert wheelhouse, "provision the deployment test wheelhouse (see docs/testing.md)"
    env.update(PIP_NO_INDEX="1", PIP_FIND_LINKS=wheelhouse)

    return source, script, marker, marker_text, canary, cwd, temp_root, env


def test_deploys_independent_wheels_without_starting(deployment_source):
    _, script, marker, marker_text, canary, cwd, temp_root, env = deployment_source

    def deploy():
        observation = command([script], cwd=cwd, env=env, timeout_seconds=120)
        assert observation["status"] == 0, (
            "deployment did not install a usable wheel",
            observation,
        )
        (line,) = observation["stdout"].decode().splitlines()
        path = Path(line)
        assert observation["stdout"] == os.fsencode(path) + b"\n"
        assert path.is_absolute() and path.parent == temp_root
        assert (path / "venv" / "bin" / "footman").is_file()
        return path

    def inspect(deployment):
        venv = deployment / "venv"
        probe = command(
            [
                venv / "bin" / "python",
                "-c",
                (
                    "from pathlib import Path; import sysconfig; "
                    "from footman import _deployment_marker as marker; "
                    "print(marker.MARKER); print(Path(marker.__file__).resolve()); "
                    "print(Path(sysconfig.get_path('purelib')).resolve())"
                ),
            ],
            cwd=cwd,
            env=env,
            timeout_seconds=10,
        )
        value, filename, site_packages = _success(probe).decode().splitlines()
        assert value == MARKER
        assert Path(site_packages).is_relative_to(venv)
        assert Path(filename).is_relative_to(site_packages)
        return Path(filename).read_bytes()

    first = deploy()
    marker.write_text("MARKER = 'changed after deployment'\n")
    first_bytes = inspect(first)
    marker.write_text(marker_text)
    second = deploy()
    assert second != first
    assert inspect(second) == first_bytes == inspect(first)
    assert not canary.exists()


def test_deploy_records_revision_of_on_disk_source(deployment_source):
    source, script, marker, marker_text, canary, cwd, _, env = deployment_source
    git = GitFixture(source)
    git.git("init", "-q")
    git.git("config", "user.email", "fixture@example.invalid")
    git.git("config", "user.name", "Disposable fixture")
    git.git("add", "--", "README.md", "pyproject.toml", "src", "scripts")
    git.git("commit", "-qm", "deployment baseline")
    commit = git.git("rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip()
    edit = (marker_text + "# unstaged deployment edit\n").encode()
    write_bytes(marker, edit)
    index = read_bytes(source / ".git/index")
    observation = command([script], cwd=cwd, env=env, timeout_seconds=120)
    deployment = Path(os.fsdecode(_success(observation)).strip())
    (wheel,) = (deployment / "wheels").iterdir()
    with zipfile.ZipFile(io.BytesIO(read_bytes(wheel))) as archive:
        assert archive.read("footman/_deployment_marker.py") == edit
        (metadata,) = [
            n for n in archive.namelist() if n.endswith(".dist-info/METADATA")
        ]
        version = BytesParser().parsebytes(archive.read(metadata))["Version"]
        assert archive.namelist().count("footman/build-info.json") == 1
        payload = archive.read("footman/build-info.json")
    assert json.loads(payload) == {
        "commit": commit,
        "source": "working-tree",
        "version": version,
    }
    installed = command(
        [
            deployment / "venv/bin/python",
            "-c",
            "import sysconfig; print(sysconfig.get_path('purelib'))",
        ],
        cwd=cwd,
        env=env,
        timeout_seconds=10,
    )
    site = Path(os.fsdecode(_success(installed)).strip())
    assert site.is_relative_to(deployment)
    assert read_bytes(site / "footman/build-info.json") == payload
    assert read_bytes(source / ".git/index") == index
    assert not canary.exists()


def _prior_deployment(temp_root):
    prior = temp_root / "footman-runtime.prior"
    prior.mkdir()
    (prior / "sentinel").write_bytes(b"prior deployment")
    return prior


def _assert_failed(observation, diagnostic, canary, temp_root, prior):
    assert observation["status"] != 0, observation
    assert observation["stdout"] == b"", observation
    assert diagnostic in observation["stderr"], observation
    assert not canary.exists()
    assert (prior / "sentinel").read_bytes() == b"prior deployment"
    assert list(temp_root.iterdir()) == [prior], "deploy leaked its failed directory"


@pytest.mark.parametrize("stage", ["build", "installation"])
def test_deploy_cleans_failed_stage(deployment_source, stage):
    source, script, _, _, canary, cwd, temp_root, env = deployment_source
    prior = _prior_deployment(temp_root)
    metadata = source / "pyproject.toml"
    original = metadata.read_text()
    if stage == "build":
        metadata.write_text(original + "\n[malformed\n")
    else:
        metadata.write_text(
            original.replace(
                "dependencies = [",
                'dependencies = ["footman-deliberately-unavailable==0.0.0",',
                1,
            )
        )
    observation = command([script], cwd=cwd, env=env, timeout_seconds=120)
    _assert_failed(
        observation, f"wheel {stage} failed".encode(), canary, temp_root, prior
    )


def test_deploy_cleans_interrupted_build(deployment_source):
    source, script, _, _, canary, cwd, temp_root, env = deployment_source
    prior = _prior_deployment(temp_root)
    entered, release = cwd / "entered", cwd / "release"
    metadata = source / "pyproject.toml"
    metadata.write_text(metadata.read_text() + "\n[tool.hatch.build.hooks.custom]\n")
    (source / "hatch_build.py").write_text(f"""\
import os
import signal
import time
from pathlib import Path
from hatchling.builders.hooks.plugin.interface import BuildHookInterface


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        group = os.getpgrp()
        assert group == os.getsid(0) and group != {os.getpgrp()}
        entered = Path({str(entered)!r})
        temporary = entered.with_suffix('.pending')
        temporary.write_text(str(os.getpid()))
        temporary.replace(entered)
        deadline = time.monotonic() + 20
        while not Path({str(release)!r}).exists():
            if time.monotonic() >= deadline:
                raise RuntimeError('test did not release build hook')
            time.sleep(0.01)
        os.killpg(group, signal.SIGINT)
""")
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(
            command, ["setsid", "--wait", script], cwd=cwd, env=env, timeout_seconds=40
        )
        deadline = time.monotonic() + 20
        while (
            not entered.exists() and not future.done() and time.monotonic() < deadline
        ):
            time.sleep(0.01)
        release.touch()
        observation = future.result()
    assert entered.exists(), observation
    pid = int(entered.read_text())
    assert not Path(f"/proc/{pid}").exists(), "build hook did not settle"
    assert observation["status"] in {-2, 130}, observation
    _assert_failed(observation, b"", canary, temp_root, prior)
