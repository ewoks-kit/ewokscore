"""Tests specific to the poetry package manager."""

import os
import shutil
import sys
import venv
from pathlib import Path

import pytest

from ...requirements import find_environment
from ...requirements import install_requirements
from ...requirements._poetry import PoetryManager
from ...requirements._poetry import _pyproject
from ...requirements._utils.files import write_files
from ...requirements._utils.parse import parse_requirements
from ...requirements.environment import Environment
from ...requirements.environment import python_executable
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


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
def test_files_from_project_in_virtualenvs_path(monkeypatch, tmp_path):
    """The files of the poetry project are reused when its environment is in
    `virtualenvs.path`. Like poetry, the project is searched from the current
    directory."""
    monkeypatch.setenv("POETRY_VIRTUALENVS_PATH", str(tmp_path / "virtualenvs"))
    monkeypatch.setenv("POETRY_VIRTUALENVS_IN_PROJECT", "false")
    project = tmp_path / "project"
    environment = PoetryManager().create_native_environment(project)
    write_files(project, {"poetry.lock": "# lock\n"})
    (project / "subdir").mkdir()
    monkeypatch.chdir(project / "subdir")
    monkeypatch.setattr(sys, "prefix", str(environment.prefix))

    files = PoetryManager()._gather_files([], PYTHON_VERSION)

    assert tmp_path / "virtualenvs" in environment.prefix.parents
    assert sorted(files) == ["poetry.lock", "pyproject.toml"]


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


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
@pytest.mark.parametrize("native_dirs", [False, True])
def test_create_environment_location(native_dirs, tmp_path):
    """The environment is the `.venv` directory of the project or, for a native
    environment, where poetry creates it (`virtualenvs.path`)."""
    location = tmp_path / "project"

    if native_dirs:
        environment = PoetryManager().create_native_environment(location)
        virtualenvs = Path(os.environ["POETRY_VIRTUALENVS_PATH"])
        assert environment.prefix.parent == virtualenvs
    else:
        environment = PoetryManager().create_environment(location)
        assert environment.prefix == location / ".venv"
    assert find_environment(location) == environment


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
@pytest.mark.parametrize("manager_name", ["poetry", "pip-venv"])
def test_clean_prefix_outside_project(manager_name, monkeypatch, tmp_path):
    """The prefix in `virtualenvs.path` is removed, also when another package manager
    installs or when poetry is not on the `PATH`."""
    location = tmp_path / "project"
    old = PoetryManager().create_native_environment(location)
    marker = old.prefix / "marker"
    marker.touch()
    command = ()
    if manager_name == "poetry":
        command = (shutil.which("poetry"),)
        monkeypatch.setenv("PATH", os.defpath)

    install_requirements(
        _requirements(),
        env_name="project",
        env_root=tmp_path,
        manager_name=manager_name,
        manager_command=command,
        clean=True,
    )

    assert not marker.exists()


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
@pytest.mark.parametrize("native_dirs", [False, True])
def test_install_without_virtualenv_creation(
    native_dirs, monkeypatch, tmp_path, caplog
):
    """The workflow gets its own environment, also when the poetry configuration
    says to use the current environment. A warning says so."""
    monkeypatch.setenv("POETRY_VIRTUALENVS_CREATE", "false")
    monkeypatch.chdir(tmp_path)
    requirements = parse_requirements(
        manager_requirements(
            "poetry", distributions=DISTRIBUTIONS, python_version=PYTHON_VERSION
        )
    )

    environment = install_requirements(
        requirements,
        env_name="environment",
        env_root=None if native_dirs else tmp_path,
        manager_name="poetry",
        native_dirs=native_dirs,
    )

    if native_dirs:
        virtualenvs = Path(os.environ["POETRY_VIRTUALENVS_PATH"])
        assert environment.prefix.parent == virtualenvs
    else:
        assert environment.prefix == tmp_path / "environment" / ".venv"
    assert_installed(environment, DISTRIBUTIONS)
    assert "'virtualenvs.create = false' is ignored" in caplog.text


@pytest.fixture
def current_environment(monkeypatch, tmp_path):
    """A venv that is the current python environment."""
    prefix = tmp_path / "current"
    venv.create(prefix)
    monkeypatch.setenv("VIRTUAL_ENV", str(prefix))
    monkeypatch.setattr(sys, "prefix", str(prefix))
    monkeypatch.setattr(sys, "executable", str(python_executable(prefix)))
    return Environment.current()


def _requirements():
    return parse_requirements(
        manager_requirements(
            "poetry", distributions=DISTRIBUTIONS, python_version=PYTHON_VERSION
        )
    )


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
@pytest.mark.parametrize("create", ["true", "false"])
def test_install_in_place(create, current_environment, monkeypatch, caplog):
    """The requirements are installed in the current python environment, also when
    the poetry configuration says to create one. A warning says so when ewoks
    overrides the configuration."""
    if create == "false":
        monkeypatch.setenv("POETRY_VIRTUALENVS_CREATE", "false")
    else:
        monkeypatch.delenv("POETRY_VIRTUALENVS_CREATE", raising=False)

    environment = install_requirements(_requirements(), manager_name="poetry")

    assert environment == current_environment
    assert_installed(environment, DISTRIBUTIONS)
    assert ("'virtualenvs.create = true' is ignored" in caplog.text) == (
        create == "true"
    )


@pytest.mark.skipif(PoetryManager().version() is None, reason="poetry is not installed")
def test_add_distributions_in_place(current_environment):
    """A distribution is added to the current python environment."""
    requirements = _requirements()
    install_requirements(requirements, manager_name="poetry")

    PoetryManager().ensure_distributions(
        requirements, current_environment, ["zipp==3.19.2"]
    )

    assert current_environment.distribution_version("zipp") == "3.19.2"
    assert_installed(current_environment, DISTRIBUTIONS)
