"""Tests specific to the poetry package manager."""

import sys
import venv
from pathlib import Path

import pytest

from ...requirements import install_requirements
from ...requirements._poetry import PoetryManager
from ...requirements._poetry import _pyproject
from ...requirements._utils.files import write_files
from ...requirements._utils.parse import parse_requirements
from .utils import DISTRIBUTIONS
from .utils import PYTHON_VERSION
from .utils import REQUIREMENTS
from .utils import assert_installed
from .utils import manager_requirements


def test_pyproject():
    """The project is not a package: there is nothing to build. Dependencies are
    declared in the legacy format, which every supported poetry version reads."""
    pyproject = _pyproject(REQUIREMENTS, PYTHON_VERSION)

    assert "package-mode = false" in pyproject
    assert f'python = "=={PYTHON_VERSION}"' in pyproject
    for dist in DISTRIBUTIONS:
        assert f'"{dist.name}" = "=={dist.version}"' in pyproject
    assert "[project]" not in pyproject


def test_project_environment(monkeypatch, tmp_path):
    """The environment of a poetry project is the `.venv` directory."""
    location = tmp_path / "project"
    prefix = location / ".venv"

    assert PoetryManager().environment(location).prefix == prefix

    monkeypatch.delenv("POETRY_ACTIVE", raising=False)
    monkeypatch.setattr(sys, "prefix", str(prefix))
    assert not PoetryManager().is_active()

    location.mkdir()
    with open(location / "poetry.lock", "w", encoding="utf-8") as fh:
        fh.write("# lock\n")
    assert PoetryManager().is_active()


def test_files_from_project(monkeypatch, tmp_path):
    """The files of the poetry project are reused."""
    files = {"pyproject.toml": "# project\n", "poetry.lock": "# lock\n"}
    write_files(tmp_path, files)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".venv"))

    assert PoetryManager()._gather_files([], PYTHON_VERSION) == files


def test_files_from_lock_only(monkeypatch, tmp_path):
    """A lock file without pyproject.toml is not reused: no files are stored."""
    write_files(tmp_path, {"poetry.lock": "# lock\n"})
    monkeypatch.setattr(sys, "prefix", str(tmp_path / ".venv"))

    assert PoetryManager()._gather_files([], PYTHON_VERSION) == {}


def test_is_active_poetry_run(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setenv("POETRY_ACTIVE", "1")
    assert PoetryManager().is_active()


def test_version_not_available():
    assert PoetryManager("poetry-does-not-exist").version() is None


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
def test_version():
    version = PoetryManager().version()
    assert version[0].isdigit()


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
def test_environments_root(monkeypatch, tmp_path):
    """Named environments are created where poetry creates them itself."""
    monkeypatch.setenv("POETRY_VIRTUALENVS_PATH", str(tmp_path))

    assert PoetryManager().environments_root() == tmp_path


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
@pytest.mark.parametrize("variable", ["VIRTUAL_ENV", "CONDA_PREFIX"])
def test_create_environment_with_active_environment(variable, monkeypatch, tmp_path):
    """The environment is the one of the project, also when another environment is
    active, for example the one of `poetry run`."""
    active = tmp_path / "active"
    venv.create(active)
    monkeypatch.setenv(variable, str(active))
    # Poetry ignores the base environment of conda
    monkeypatch.setenv("CONDA_DEFAULT_ENV", "active")

    environment = PoetryManager().create_environment(
        tmp_path / "project", PYTHON_VERSION
    )

    assert environment.exists()


def test_environments_root_not_available(caplog):
    """Named environments when poetry cannot provide its environment directory."""
    manager = PoetryManager("poetry-does-not-exist")

    assert manager.environments_root() == Path.cwd()

    assert "Cannot determine where poetry creates environments" in caplog.text


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
def test_install_without_virtualenv_creation(monkeypatch, tmp_path):
    """The workflow gets its own environment, also when the poetry configuration
    says to use the current environment."""
    monkeypatch.setenv("POETRY_VIRTUALENVS_CREATE", "false")
    requirements = parse_requirements(
        manager_requirements(
            "poetry", distributions=DISTRIBUTIONS, python_version=PYTHON_VERSION
        )
    )

    environment = install_requirements(
        requirements, env_name="environment", env_root=tmp_path, manager_name="poetry"
    )

    assert environment.prefix == tmp_path / "environment" / ".venv"
    assert_installed(environment, DISTRIBUTIONS)
