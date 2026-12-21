import os
import sys
from pathlib import Path
from typing import Dict
from typing import Optional
from typing import Sequence
from typing import Union

from . import process

PYPROJECT_FILENAME = "pyproject.toml"


def project_python(
    location: Union[str, Path], command: Sequence[str] = ("poetry",)
) -> Optional[Path]:
    """Python interpreter of the environment that poetry created for this project.

    :param location: directory of a poetry project.
    :param command: poetry command to run, for example ``("poetry",)``.
    :return: the python interpreter of the environment, or None when the location
             is not a poetry project with an environment.
    """
    if not (Path(location) / PYPROJECT_FILENAME).is_file():
        return None
    try:
        python = process.check_output(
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
        env["VIRTUAL_ENV"] = str(Path(python).parent.parent)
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
