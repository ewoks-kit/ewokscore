import json
import logging
import os
import platform
import re
import shutil
import sys
from pathlib import Path
from typing import Dict
from typing import List
from typing import Literal
from typing import Mapping
from typing import Optional
from typing import Sequence
from typing import Tuple
from typing import Union

from pydantic import Field

from ._utils import process
from ._utils import requirements_txt
from ._utils import toml_dependencies
from ._utils.base_manager import BaseManager
from ._utils.base_manager import BaseManagerInfo
from ._utils.base_manager import BaseRequirements
from ._utils.files import read_files
from ._utils.files import temporary_files
from ._utils.files import write_files
from ._utils.metadata import models
from .environment import Environment
from .environment import interpreter_version

logger = logging.getLogger(__name__)

_MINIMUM_VERSION = (1, 8)

_PYPROJECT_FILENAME = "pyproject.toml"
_LOCK_FILENAME = "poetry.lock"


class PoetryManagerInfo(BaseManagerInfo):
    name: Literal["poetry"] = Field(
        default="poetry",
        description="Environments described and created by a `poetry` project.",
        examples=["poetry"],
    )


class PoetryRequirements(BaseRequirements):
    manager: PoetryManagerInfo


class PoetryManager(BaseManager):
    """Uses a poetry project: `poetry lock` describes an environment with a
    `pyproject.toml` and a `poetry.lock` file, `poetry install` reproduces the
    environment from those files.

    When the current environment is the `.venv` of a poetry project, its
    `pyproject.toml` and `poetry.lock` are stored as the manager files. Otherwise
    no files are stored and the stored python distributions describe the
    environment.

    Environments are created with `poetry env use`, which needs an interpreter of
    the requested python version because poetry cannot install one. The location of
    an environment is a poetry project. The prefix is the `.venv` directory of the
    project, except for `create_native_environment`: then the poetry configuration
    decides, and the prefix can be outside the project (`virtualenvs.path`).

    The command invokes poetry. For example `PoetryManager("/path/to/poetry")`.
    """

    NAME = "poetry"
    PRIORITY = 2
    REQUIREMENTS_MODEL = PoetryRequirements
    COMMAND_EXAMPLE = "poetry"
    ENVIRONMENT_SUBDIR = ".venv"

    def __init__(self, *command: str) -> None:
        if not command:
            command = ("poetry",)
        super().__init__(*command)

    def version(self) -> Optional[str]:
        """Returns None when this manager is not available."""
        try:
            output = self._check_output(
                "--version", extra_env=_python_env(sys.executable)
            )
        except RuntimeError:
            return None
        # For example "Poetry (version 2.4.1)"
        match = re.search(r"(\d+\.\d+(?:\.\d+)*)", output)
        if not match:
            return None
        version = match.group(1)
        if _version_tuple(version) < _MINIMUM_VERSION:
            # Older versions have no project without a package to build
            logger.warning(
                "Poetry %s is not supported: version %s or later is required",
                version,
                ".".join(str(part) for part in _MINIMUM_VERSION),
            )
            return None
        return version

    def is_active(self) -> bool:
        """Manager is explicitly active."""
        return "POETRY_ACTIVE" in os.environ or _is_project(Path(sys.prefix).parent)

    def create_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """
        :raises RuntimeError: creation failed
        """
        return self._create_environment(location, python_version, in_project=True)

    def create_native_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """The poetry configuration decides where the prefix is: in
        `virtualenvs.path`, or in the `.venv` directory of the project with
        `virtualenvs.in-project`.

        :raises RuntimeError: creation failed
        """
        return self._create_environment(location, python_version, in_project=False)

    def _create_environment(
        self, location: Path, python_version: Optional[str], in_project: bool
    ) -> Environment:
        # The project that poetry attaches the environment to. Its python version
        # is not constrained yet: the requirements provide it when they are installed.
        write_files(location, {_PYPROJECT_FILENAME: _pyproject([], "")})
        self._check_call(
            "-C",
            location,
            "env",
            "use",
            _base_python(python_version),
            extra_env=_python_env(sys.executable, in_project=in_project),
        )
        return self.environment(location)

    def environment(self, location: Union[str, Path]) -> Environment:
        """Environment of the project at this location. The prefix is the `.venv`
        directory of the project, or the environment that poetry created for the
        project in `virtualenvs.path`."""
        environment = super().environment(location)
        if environment.exists():
            return environment
        python = _project_python(location, self._cmd_args)
        if python is None:
            return environment
        return Environment(location=environment.location, python=python)

    def _gather_files(
        self, distributions: List[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        project = self._current_project()
        if project is not None:
            files = read_files(project, _PYPROJECT_FILENAME, _LOCK_FILENAME)
            if len(files) == 2:
                return files
        # No poetry project: no files
        return super()._gather_files(distributions, python_version)

    def _current_project(self) -> Optional[Path]:
        """Poetry project of the current environment. Returns None when there is
        none. The environment can be the `.venv` of the project or in
        `virtualenvs.path`. Like poetry, the project is searched in the current
        directory and its parents."""
        prefix = Path(sys.prefix)
        candidates = [prefix.parent]
        located = _located_project(Path.cwd())
        if located is not None:
            candidates.append(located)
        for project in candidates:
            if self.environment(project).prefix.resolve() == prefix.resolve():
                return project
        return None

    def _files_from_distributions(
        self, distributions: Sequence[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        """
        :raises RuntimeError: the requirements cannot be resolved
        """
        pyproject = _pyproject(
            requirements_txt.manifest_requirements(distributions), python_version
        )
        files = {_PYPROJECT_FILENAME: pyproject}

        with temporary_files(files) as directory:
            self._check_call(
                "-C",
                directory,
                "lock",
                extra_env=_python_env(sys.executable),
            )
            lock = read_files(directory, _LOCK_FILENAME)

        return {**files, **lock}

    def _install_files(
        self, files: Mapping[str, str], environment: Environment
    ) -> None:
        write_files(environment.location, files)
        self._check_call(
            "-C",
            environment.location,
            "install",
            "--no-root",
            extra_env=_environment_env(environment),
        )

    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        # Versions can change when the project does not pin them
        self._check_call(
            "-C",
            environment.location,
            "add",
            *specifiers,
            extra_env=_environment_env(environment),
        )


def _pyproject(requirements: Sequence[str], python_version: str) -> str:
    """Content of a `pyproject.toml` file for a project that is not a package.

    The dependencies are declared in the `tool.poetry` section instead of a PEP 621
    `project` section, which poetry only understands since version 2.
    """
    python = f"=={python_version}" if python_version else "*"
    dependencies = "".join(
        f"{line}\n" for line in toml_dependencies.dependency_lines(requirements)
    )
    return f"""[tool.poetry]
package-mode = false

[tool.poetry.dependencies]
python = {json.dumps(python)}
{dependencies}"""


def _base_python(python_version: Optional[str]) -> Path:
    """Interpreter poetry creates an environment with."""
    if not python_version or python_version == platform.python_version():
        return Path(sys.executable)
    major_minor = ".".join(python_version.split(".")[:2])
    python = Path(shutil.which(f"python{major_minor}") or sys.executable)
    version = interpreter_version(python)
    if version != python_version:
        logger.warning(
            "poetry cannot provide python %s: creating the environment with "
            "python %s instead",
            python_version,
            version,
        )
    return python


def _version_tuple(version: str) -> Tuple[int, ...]:
    return tuple(int(part) for part in version.split(".") if part.isdigit())


def _environment_env(environment: Environment) -> Dict[str, Optional[str]]:
    """Variables for poetry commands on the project of this environment."""
    in_project = environment.prefix == environment.location / ".venv"
    return _python_env(environment.python, in_project=in_project)


def _project_python(
    location: Union[str, Path], command: Sequence[str] = ("poetry",)
) -> Optional[Path]:
    """Python interpreter of the environment that poetry created for the project at
    this location. Returns None when the location is not a poetry project with an
    environment."""
    if not (Path(location) / _PYPROJECT_FILENAME).is_file():
        return None
    try:
        python = process.check_output(
            *command,
            "-C",
            location,
            "env",
            "info",
            "--executable",
            extra_env=_python_env(sys.executable, in_project=False),
        ).strip()
    except RuntimeError:
        return None
    if not python:
        return None
    return Path(python)


def _python_env(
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


def _located_project(directory: Path) -> Optional[Path]:
    """The project that poetry uses in this directory: the first one in the directory
    or its parents with a `pyproject.toml` file."""
    for project in (directory, *directory.parents):
        if (project / _PYPROJECT_FILENAME).is_file():
            return project
    return None


def _is_project(directory: Path) -> bool:
    """Directory is a poetry project."""
    return (directory / _LOCK_FILENAME).is_file()
