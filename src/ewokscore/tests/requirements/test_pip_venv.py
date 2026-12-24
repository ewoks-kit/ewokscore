"""Tests specific to the pip-venv package manager."""

import importlib.metadata
import sys
import venv

import pytest
from packaging.requirements import Requirement

from ...requirements._pip_venv import PipVenvManager
from ...requirements._utils.requirements_txt import REQUIREMENTS_FILENAME
from ...requirements.environment import python_executable
from .utils import PYTHON_VERSION

pytestmark = pytest.mark.skipif(
    PipVenvManager().version() is None, reason="pip is not installed"
)


def test_default_command():
    manager = PipVenvManager()
    assert manager._cmd_args == (sys.executable,)
    assert repr(manager) == f"PipVenvManager({sys.executable})"


def test_version():
    assert PipVenvManager().version() == importlib.metadata.version("pip")


def test_version_not_available(tmp_path):
    """The python interpreter of the command has no pip."""
    venv.create(tmp_path, with_pip=False)
    assert PipVenvManager(str(python_executable(tmp_path))).version() is None


def test_never_active():
    """Pip is used when no other package manager is detected."""
    assert PipVenvManager().is_active() is False


def test_gather_requirements_txt():
    """The current environment is described in `requirements.txt` format. A new
    environment has its own pip."""
    requirements = PipVenvManager().gather_requirements()

    lines = requirements.manager.files[REQUIREMENTS_FILENAME].splitlines()
    names = [Requirement(line).name for line in lines]
    assert "ewokscore" in names
    assert "pip" not in names


def test_create_environment_python_version(env_root):
    """`venv` cannot provide another python version than the one it runs on."""
    location = env_root / "environment"

    environment = PipVenvManager().create_environment(location, "1.2.3")

    assert environment.python_version() == PYTHON_VERSION
