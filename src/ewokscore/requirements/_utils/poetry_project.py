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
    """Python interpreter of the environment that poetry created for the project at
    this location. Returns None when the location is not a poetry project with an
    environment."""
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
    python: Union[str, Path], in_project: bool = True
) -> Dict[str, Optional[str]]:
    """Poetry searches `PATH` for a python interpreter, which is not necessarily
    a working one. Make sure it finds this interpreter first. With `in_project`,
    the prefix of a project is its `.venv` directory. Otherwise the poetry
    configuration decides.
    """
    path = os.environ.get("PATH", "")
    env = {
        "PATH": os.pathsep.join([str(Path(python).parent), path]),
        # Poetry uses an active virtual or conda environment, for example the one
        # of `poetry run`, instead of the environment of the project
        "VIRTUAL_ENV": None,
        "CONDA_PREFIX": None,
    }
    if in_project:
        env["POETRY_VIRTUALENVS_IN_PROJECT"] = "true"
    return env
