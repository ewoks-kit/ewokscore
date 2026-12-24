"""Commands of poetry."""

import os
import re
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


def python_executable(command: Command, project: Path) -> Optional[str]:
    """Python interpreter that runs poetry. Returns None when this version of poetry
    does not report it.

    :param project: directory of any poetry project.
    :raises RuntimeError: command failed
    """
    output = _process.check_output(*command, "-C", project, "debug", "info")
    # The next sections are about the environment of the project
    poetry_section = output.partition("Virtualenv")[0]
    match = re.search(r"^Executable:\s*(.+?)\s*$", poetry_section, re.MULTILINE)
    if not match:
        return None
    return match.group(1)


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
        # Poetry finds the current environment through `VIRTUAL_ENV` (venv) or
        # `CONDA_PREFIX` (conda), which stays set.
        env["VIRTUAL_ENV"] = sys.prefix
        env["POETRY_VIRTUALENVS_CREATE"] = "false"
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
