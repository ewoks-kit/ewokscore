"""Commands of poetry."""

import os
import sys
from pathlib import Path
from typing import Dict
from typing import Mapping
from typing import Optional
from typing import Union

from . import _process
from ._process import Command

PYPROJECT_FILENAME = "pyproject.toml"


def version(command: Command) -> Optional[str]:
    """Returns None when poetry is not available."""
    # For example "Poetry (version 2.4.1)"
    return _process.command_version(
        *command, "--version", extra_env=python_env(sys.executable)
    )


def create_environment(
    command: Command, project: Path, python: Path, in_project: bool
) -> None:
    """Create an environment for the project.

    :param python: the python interpreter to create the environment with.
    :param in_project: see `python_env`.
    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command,
        "-C",
        project,
        "env",
        "use",
        python,
        extra_env=python_env(sys.executable, in_project=in_project),
    )


def creates_environments(command: Command, project: Path) -> bool:
    """Value of `virtualenvs.create` in the poetry configuration.

    :raises RuntimeError: command failed
    """
    output = _process.check_output(
        *command, "-C", project, "config", "virtualenvs.create"
    )
    return output.strip() != "false"


def lock(command: Command, project: Path) -> None:
    """
    :raises RuntimeError: the dependencies cannot be resolved
    """
    _process.check_call(
        *command, "-C", project, "lock", extra_env=python_env(sys.executable)
    )


def install(
    command: Command, project: Path, extra_env: Mapping[str, Optional[str]]
) -> None:
    """Install the lock file of the project.

    :param extra_env: see `python_env`.
    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command, "-C", project, "install", "--no-root", extra_env=extra_env
    )


def add(
    command: Command,
    project: Path,
    *specifiers: str,
    extra_env: Mapping[str, Optional[str]],
) -> None:
    """Add dependencies to the project and install them.

    :param extra_env: see `python_env`.
    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command, "-C", project, "add", *specifiers, extra_env=extra_env
    )


def environment_prefix(
    command: Command, project: Path, extra_env: Mapping[str, Optional[str]]
) -> Optional[Path]:
    """Environment in which poetry installs the project. Returns None when poetry
    would create a new one.

    :param extra_env: see `python_env`.
    """
    try:
        prefix = _process.check_output(
            *command, "-C", project, "env", "info", "--path", extra_env=extra_env
        ).strip()
    except RuntimeError:
        return None
    if not prefix:
        return None
    return Path(prefix)


def project_python(command: Command, location: Union[str, Path]) -> Optional[Path]:
    """Python interpreter of the environment that poetry created for this project.

    :param location: directory of a poetry project.
    :return: the python interpreter of the environment, or None when the location
             is not a poetry project with an environment.
    """
    if not (Path(location) / PYPROJECT_FILENAME).is_file():
        return None
    try:
        python = _process.check_output(
            *command,
            "-C",
            location,
            "env",
            "info",
            "--executable",
            extra_env=python_env(sys.executable, in_project=False),
        ).strip()
    except RuntimeError:
        return None
    if not python:
        return None
    return Path(python)


def python_env(
    python: Union[str, Path],
    in_project: bool = True,
    in_place: bool = False,
) -> Dict[str, Optional[str]]:
    """Environment variables for the poetry commands that act on this project.

    :param python: the python interpreter that poetry must use.
    :param in_project: True to set `POETRY_VIRTUALENVS_IN_PROJECT`, so that the
                       prefix of the project is its `.venv` directory. False to
                       let the poetry configuration decide where the prefix is.
    :param in_place: True to install in the current python environment instead of
                     a new one.
    :return: variables to add to the environment of the poetry command, or to
             remove when their value is None.
    """
    path = os.environ.get("PATH", "")
    env: Dict[str, Optional[str]] = {
        # Poetry searches `PATH` for the interpreter to create the environment with.
        "PATH": os.pathsep.join([str(Path(python).parent), path]),
    }

    if in_place:
        # Poetry has no option to install in a given environment. It installs in
        # an activated virtual environment, so present the current python
        # environment as one, also when it is not a virtual environment.
        env["VIRTUAL_ENV"] = sys.prefix
        # Poetry ignores `VIRTUAL_ENV` when the conda environment "base" is activated
        env["CONDA_DEFAULT_ENV"] = None
        # With "false", poetry installs in its own base python when it ignores
        # `VIRTUAL_ENV`
        env["POETRY_VIRTUALENVS_CREATE"] = "true"
        return env

    # `VIRTUAL_ENV` and `CONDA_PREFIX` are the environment of the current python
    # process. Poetry would use that instead of the project's, so remove them.
    env["VIRTUAL_ENV"] = None
    env["CONDA_PREFIX"] = None
    # Without it, poetry installs in the current environment or the system python
    env["POETRY_VIRTUALENVS_CREATE"] = "true"
    if in_project:
        env["POETRY_VIRTUALENVS_IN_PROJECT"] = "true"
    return env
