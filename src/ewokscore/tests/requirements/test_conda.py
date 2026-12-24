"""Tests specific to the conda package manager."""

import sys
from pathlib import Path

import pytest

from ...requirements._conda import CondaManager
from ...requirements._conda import _environment_yml
from ...requirements._conda import _split_pip_section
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


def test_split_pip_section():
    environment_yml = _environment_yml(["six==1.17.0"], "")

    without_pip_section, pip_requirements = _split_pip_section(environment_yml)

    assert without_pip_section == _environment_yml([], "").replace("  - ", "- ")
    assert pip_requirements == ["six==1.17.0"]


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


def test_environments_root():
    """Named environments are created where conda creates them itself."""
    manager = CondaManager()
    if manager.version() is None:
        pytest.skip("conda is not installed")

    root = manager.environments_root()

    assert root.is_absolute()
    assert root != Path.cwd()


def test_environments_root_not_available(caplog):
    """Named environments when conda cannot provide its environment directory."""
    manager = CondaManager("conda-does-not-exist")

    assert manager.environments_root() == Path.cwd()

    assert "Cannot determine where conda creates environments" in caplog.text


def test_files_not_available(monkeypatch, tmp_path, caplog):
    """Only a conda environment can be exported."""
    monkeypatch.setattr(sys, "prefix", str(tmp_path))

    assert CondaManager()._gather_files([], PYTHON_VERSION) == {}

    assert "not a conda environment" in caplog.text
