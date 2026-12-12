"""Tests specific to the uv package manager."""

import os
import shutil
import sys
from pathlib import Path
from typing import Iterator

import pytest

from ...requirements import find_environment
from ...requirements import install_requirements
from ...requirements._utils.files import write_files
from ...requirements._utils.parse import parse_requirements
from ...requirements._uv import UvManager
from ...requirements._uv import _pyproject
from ...requirements.environment import Environment
from .utils import DISTRIBUTIONS
from .utils import PYTHON_VERSION
from .utils import assert_installed
from .utils import manager_requirements


@pytest.fixture
def uv_environment(tmp_path) -> Iterator[Environment]:
    """Environment of a uv project."""
    if UvManager().version() is None:
        pytest.skip("uv is not installed")
    location = tmp_path / "environment"
    yield UvManager().create_environment(location)
    shutil.rmtree(location, ignore_errors=True)


@pytest.fixture
def no_uv_environment(monkeypatch, tmp_path) -> Iterator[Path]:
    """Python environment that was not created by uv and is not a uv project."""
    monkeypatch.delenv("UV", raising=False)
    prefix = tmp_path / "project" / "prefix"
    prefix.mkdir(parents=True)
    with open(prefix / "pyvenv.cfg", "w", encoding="utf-8") as fh:
        fh.write(f"home = {os.path.dirname(sys.executable)}\n")
    monkeypatch.setattr(sys, "prefix", str(prefix))
    yield prefix


def test_default_command():
    manager = UvManager()
    assert manager._cmd_args == ("uv",)
    assert repr(manager) == "UvManager(uv)"


def test_version_not_available():
    assert UvManager("uv-does-not-exist").version() is None


def test_files_from_project(monkeypatch, tmp_path):
    """The files of the uv project are reused."""
    files = {"pyproject.toml": "# project\n", "uv.lock": "# lock\n"}
    write_files(tmp_path, files)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".venv"))

    assert UvManager()._gather_files([], PYTHON_VERSION) == files


@pytest.mark.skipif(UvManager().version() is None, reason="uv is not installed")
def test_files_from_project_environment(monkeypatch, tmp_path):
    """The files of the uv project are reused when its environment is in
    `UV_PROJECT_ENVIRONMENT`. The project is the workspace of the current
    directory."""
    project = tmp_path / "project"
    files = {"pyproject.toml": _pyproject([], ""), "uv.lock": "# lock\n"}
    write_files(project, files)
    prefix = tmp_path / "elsewhere"
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(prefix))
    monkeypatch.setattr(sys, "prefix", str(prefix))
    monkeypatch.chdir(project)

    assert UvManager()._gather_files([], PYTHON_VERSION) == files


def test_files_from_lock_only(monkeypatch, tmp_path):
    """A lock file without pyproject.toml is not reused: no files are stored."""
    write_files(tmp_path, {"uv.lock": "# lock\n"})
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".venv"))

    assert UvManager()._gather_files([], PYTHON_VERSION) == {}


def test_project_environment(uv_environment):
    """The environment of a uv project is the `.venv` directory."""
    assert uv_environment.prefix == uv_environment.location / ".venv"
    assert find_environment(uv_environment.location) == uv_environment


def test_is_active_uv_environment(uv_environment, monkeypatch):
    monkeypatch.delenv("UV", raising=False)
    monkeypatch.setattr(sys, "prefix", str(uv_environment.prefix))
    assert UvManager().is_active()


def test_is_active_uv_run(no_uv_environment, monkeypatch):
    """`uv run` provides the uv executable through the environment."""
    assert not UvManager().is_active()
    monkeypatch.setenv("UV", "/path/to/uv")
    assert UvManager().is_active()


def test_is_active_uv_project(no_uv_environment, monkeypatch):
    """The environment is inside a uv project."""
    assert not UvManager().is_active()
    with open(no_uv_environment.parent / "uv.lock", "w", encoding="utf-8") as fh:
        fh.write("version = 1\n")
    assert UvManager().is_active()


def test_is_not_active(no_uv_environment):
    assert not UvManager().is_active()


@pytest.mark.skipif(UvManager().version() is None, reason="uv is not installed")
def test_install_in_workspace(tmp_path):
    """A workflow environment inside a uv workspace is not a member of it."""
    write_files(
        tmp_path,
        {
            "pyproject.toml": '[project]\nname = "workspace"\nversion = "0"\n'
            '[tool.uv.workspace]\nmembers = ["*"]\n'
        },
    )
    requirements = parse_requirements(
        manager_requirements(
            "uv", distributions=DISTRIBUTIONS, python_version=PYTHON_VERSION
        )
    )

    environment = install_requirements(
        requirements, env_name="environment", env_root=tmp_path, manager_name="uv"
    )

    assert environment.prefix == tmp_path / "environment" / ".venv"
    assert_installed(environment, DISTRIBUTIONS)
    assert not (tmp_path / "uv.lock").exists()


@pytest.mark.skipif(UvManager().version() is None, reason="uv is not installed")
@pytest.mark.parametrize("native_dirs", [False, True])
def test_install_with_project_environment(native_dirs, monkeypatch, tmp_path):
    """`UV_PROJECT_ENVIRONMENT` moves the environment of a workflow out of the
    project, only with `native_dirs`."""
    elsewhere = tmp_path / "elsewhere"
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(elsewhere))
    monkeypatch.chdir(tmp_path)
    requirements = parse_requirements(
        manager_requirements(
            "uv", distributions=DISTRIBUTIONS, python_version=PYTHON_VERSION
        )
    )

    environment = install_requirements(
        requirements,
        env_name="environment",
        env_root=None if native_dirs else tmp_path / "envs",
        manager_name="uv",
        native_dirs=native_dirs,
    )

    assert_installed(environment, DISTRIBUTIONS)
    expected = elsewhere if native_dirs else environment.location / ".venv"
    assert environment.prefix == expected
    assert elsewhere.exists() == native_dirs
    assert find_environment(environment.location) == environment


@pytest.mark.skipif(UvManager().version() is None, reason="uv is not installed")
def test_project_environment_of_other_manager(monkeypatch, tmp_path):
    """uv does not claim the project of another package manager when
    `UV_PROJECT_ENVIRONMENT` is an existing environment."""
    shared = tmp_path / "shared"
    UvManager().create_environment(shared)
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(shared / ".venv"))
    project = tmp_path / "project"
    write_files(project, {"pyproject.toml": "[tool.poetry]\npackage-mode = false\n"})

    assert UvManager().find_environment(project) is None
