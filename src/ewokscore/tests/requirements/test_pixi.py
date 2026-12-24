"""Tests specific to the pixi package manager."""

import json
import sys

import pytest

from ...requirements import find_environment
from ...requirements import install_requirements
from ...requirements._commands import pixi
from ...requirements._pixi import PixiManager
from ...requirements._pixi import PixiRequirements
from ...requirements._utils.conda_channel import python_specifier
from ...requirements._utils.files import write_files
from ...requirements._utils.parse import parse_requirements
from .utils import DISTRIBUTIONS
from .utils import PYTHON_VERSION
from .utils import REQUIREMENTS
from .utils import assert_installed
from .utils import manager_requirements


def test_workspace_environment(monkeypatch, tmp_path):
    """The environment of a pixi workspace is inside the `.pixi` directory."""
    location = tmp_path / "workspace"
    prefix = location / ".pixi" / "envs" / "default"

    assert PixiManager().environment(location).prefix == prefix

    monkeypatch.setattr(sys, "prefix", str(prefix))
    assert PixiManager().is_active()


def test_files_from_pixi_toml(monkeypatch, tmp_path):
    """The files of the pixi workspace are reused. The pixi.toml takes precedence
    over the pyproject.toml, like pixi itself."""
    files = {"pixi.toml": "# manifest\n", "pixi.lock": "# lock\n"}
    write_files(tmp_path, {**files, "pyproject.toml": "# project\n"})
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".pixi" / "envs" / "default"))

    assert PixiManager()._gather_files([], PYTHON_VERSION) == files


def test_files_from_pyproject(monkeypatch, tmp_path):
    """Without pixi.toml the pyproject.toml is the manifest of the workspace."""
    files = {"pyproject.toml": "# project\n", "pixi.lock": "# lock\n"}
    write_files(tmp_path, files)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".pixi" / "envs" / "default"))

    assert PixiManager()._gather_files([], PYTHON_VERSION) == files


def test_files_from_lock_only(monkeypatch, tmp_path):
    """A lock file without manifest is not reused: no files are stored."""
    write_files(tmp_path, {"pixi.lock": "# lock\n"})
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".pixi" / "envs" / "default"))

    assert PixiManager()._gather_files([], PYTHON_VERSION) == {}


def test_is_not_active(monkeypatch, tmp_path):
    monkeypatch.delenv("PIXI_PROJECT_ROOT", raising=False)
    monkeypatch.delenv("PIXI_ENVIRONMENT_NAME", raising=False)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    assert not PixiManager().is_active()


def test_pixi_environment_name_not_from_variable(monkeypatch, tmp_path):
    """The name comes from the running python, not from an environment that pixi
    activated for another interpreter."""
    monkeypatch.setenv("PIXI_ENVIRONMENT_NAME", "other")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".pixi" / "envs" / "test"))
    assert PixiManager()._gather_extra_fields() == {"pixi_environment_name": "test"}


def test_pixi_environment_name_from_prefix(monkeypatch, tmp_path):
    """The name comes from the environment prefix."""
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".pixi" / "envs" / "test"))
    assert PixiManager()._gather_extra_fields() == {"pixi_environment_name": "test"}


def test_pixi_environment_name_default(monkeypatch, tmp_path):
    """Outside a pixi workspace the environment is "default"."""
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    assert PixiManager()._gather_extra_fields() == {}
    requirements = PixiRequirements(**manager_requirements("pixi"))
    assert requirements.manager.pixi_environment_name == "default"


def test_gather_pixi_environment_name(monkeypatch, tmp_path):
    """The gathered requirements contain the name of the environment."""
    monkeypatch.setattr(PixiManager, "version", lambda self: "0.82.1")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".pixi" / "envs" / "test"))
    requirements = PixiManager().gather_requirements()
    assert requirements.manager.pixi_environment_name == "test"


def test_files_environment(tmp_path):
    """The files are installed in the environment of the requirements."""
    data = manager_requirements("pixi")
    data["manager"]["pixi_environment_name"] = "test"
    requirements = PixiRequirements(**data)
    manager = PixiManager()
    environment = manager.files_environment(requirements, manager.environment(tmp_path))
    assert environment.location == tmp_path
    assert environment.prefix == tmp_path / ".pixi" / "envs" / "test"


def test_windows_interpreter(monkeypatch, tmp_path):
    """On Windows the interpreter is in the prefix, also before pixi creates the
    environment."""
    monkeypatch.setattr(sys, "platform", "win32")
    data = manager_requirements("pixi")
    data["manager"]["pixi_environment_name"] = "test"
    requirements = PixiRequirements(**data)
    manager = PixiManager()
    environment = manager.environment(tmp_path)
    assert environment.python == tmp_path / ".pixi" / "envs" / "default" / "python.exe"
    environment = manager.files_environment(requirements, environment)
    assert environment.python == tmp_path / ".pixi" / "envs" / "test" / "python.exe"


@pytest.mark.skipif(PixiManager().version() is None, reason="pixi is not installed")
def test_manifest():
    manifest = PixiManager()._manifest(REQUIREMENTS, PYTHON_VERSION)

    assert f'python = "{python_specifier(PYTHON_VERSION)}"' in manifest
    for dist in DISTRIBUTIONS:
        assert f'"{dist.name}" = "=={dist.version}"' in manifest
    assert "platforms = [" in manifest


@pytest.mark.skipif(PixiManager().version() is None, reason="pixi is not installed")
@pytest.mark.parametrize("channels", [None, ["esrf-bcu", "conda-forge"]])
def test_manifest_channels(channels, monkeypatch, tmp_path):
    """The channels of a new workspace are the default channels of pixi."""
    config = f"default-channels = {json.dumps(channels)}\n" if channels else ""
    write_files(tmp_path, {"config.toml": config})
    monkeypatch.setenv("PIXI_HOME", str(tmp_path))

    manifest = PixiManager()._manifest(REQUIREMENTS, PYTHON_VERSION)

    assert f"channels = {json.dumps(channels or ['conda-forge'])}" in manifest


def test_version_not_available():
    assert PixiManager("pixi-does-not-exist").version() is None


@pytest.mark.parametrize("command", ["pixi", "pixi-does-not-exist"])
def test_cache_dir_fallback(command, monkeypatch, tmp_path):
    """Pixi gets a temporary cache directory only when it cannot determine one."""
    if command == "pixi" and PixiManager().version() is None:
        pytest.skip("pixi is not installed")
    monkeypatch.delenv("PIXI_CACHE_DIR", raising=False)
    # Runs pixi, except that the version shows whether pixi gets a cache directory
    script = tmp_path / "pixi.py"
    script.write_text(
        "import os, subprocess, sys\n"
        "if sys.argv[-1] == '--version':\n"
        "    print('1.0' if 'PIXI_CACHE_DIR' in os.environ else '0.0')\n"
        "else:\n"
        "    sys.exit(subprocess.call(sys.argv[1:]))\n"
    )

    version = pixi.version((sys.executable, str(script), command))

    assert version == ("1.0" if command == "pixi-does-not-exist" else "0.0")


@pytest.mark.skipif(PixiManager().version() is None, reason="pixi is not installed")
@pytest.mark.parametrize("native_dirs", [False, True])
def test_install_detached_environments(native_dirs, monkeypatch, tmp_path):
    """The pixi configuration of the user keeps environments outside the workspace
    (`detached-environments`). The environment of a workflow is inside the
    workspace, except with `native_dirs`."""
    pixi_home = tmp_path / "pixi_home"
    write_files(pixi_home, {"config.toml": "detached-environments = true\n"})
    monkeypatch.setenv("PIXI_HOME", str(pixi_home))
    monkeypatch.chdir(tmp_path)
    requirements = parse_requirements(
        manager_requirements(
            "pixi", distributions=DISTRIBUTIONS, python_version=PYTHON_VERSION
        )
    )

    environment = install_requirements(
        requirements,
        env_name="environment",
        env_root=None if native_dirs else tmp_path / "envs",
        manager_name="pixi",
        native_dirs=native_dirs,
    )

    assert_installed(environment, DISTRIBUTIONS)
    # Not resolved: on Linux and macOS, `.pixi/envs` links to detached environments
    inside = environment.location in environment.prefix.parents
    assert inside != native_dirs
    assert find_environment(environment.location) == environment
