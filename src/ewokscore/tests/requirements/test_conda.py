"""Tests specific to the conda package manager."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from ...requirements._conda import CondaManager
from ...requirements._conda import _environment_yml
from ...requirements._utils.conda_channel import python_specifier
from .utils import PYTHON_VERSION
from .utils import REQUIREMENTS


def test_environment_file():
    """Python distributions are declared in the pip section of a conda
    environment file."""
    environment_yml = _environment_yml(REQUIREMENTS, PYTHON_VERSION)

    pip_dependencies = "".join(f"    - {requirement}\n" for requirement in REQUIREMENTS)
    assert (
        environment_yml
        == f"""dependencies:
  - python={python_specifier(PYTHON_VERSION)}
  - pip
  - pip:
{pip_dependencies}"""
    )


def test_environment_file_without_requirements():
    assert (
        _environment_yml([], "")
        == """dependencies:
  - pip
"""
    )


def test_default_command():
    """The fastest implementation available is used."""
    manager = CondaManager()
    assert manager._cmd_args[0] in ("micromamba", "mamba", "conda")


def test_version_not_available():
    assert CondaManager("conda-does-not-exist").version() is None


def test_is_active(monkeypatch, tmp_path):
    monkeypatch.delenv("CONDA_PREFIX", raising=False)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    assert not CondaManager().is_active()

    (tmp_path / "conda-meta").mkdir()
    assert CondaManager().is_active()


def test_is_active_conda_prefix(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setenv("CONDA_PREFIX", str(tmp_path))
    assert CondaManager().is_active()


@pytest.mark.parametrize("command", ["conda", "mamba"])
def test_named_environment_location(command, monkeypatch, tmp_path):
    """The location is the one that conda uses for a named environment."""
    manager = CondaManager(command)
    if manager.version() is None:
        pytest.skip(f"{command} is not installed")
    if sys.platform == "win32":
        pytest.skip("a directory cannot be made read-only with chmod")
    directories = [tmp_path / name for name in ("read-only", "envs1", "envs2")]
    for directory in directories:
        directory.mkdir()
    directories[0].chmod(0o555)
    monkeypatch.setenv("CONDA_ENVS_DIRS", os.pathsep.join(map(str, directories)))

    location = manager.environment_location("test")
    subprocess.check_call(  # noqa: S603 - Internal manager call
        [command, "create", "--yes", "--quiet", "--name", "test"]
    )

    assert (location / "conda-meta").is_dir()
    assert manager.environment_location("test") == location


def test_named_environment_location_not_available(caplog):
    """Named environments when conda cannot provide their location."""
    manager = CondaManager("conda-does-not-exist")

    assert manager.environment_location("test") == Path.cwd() / "test"

    assert "Cannot determine where conda creates environments" in caplog.text


def test_files_not_available(monkeypatch, tmp_path, caplog):
    """Only a conda environment can be exported."""
    monkeypatch.setattr(sys, "prefix", str(tmp_path))

    assert CondaManager()._gather_files([], PYTHON_VERSION) == {}

    assert "not a conda environment" in caplog.text
