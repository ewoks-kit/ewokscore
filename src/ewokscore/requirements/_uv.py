import json
import os
import sys
from pathlib import Path
from typing import Dict
from typing import List
from typing import Literal
from typing import Mapping
from typing import Optional
from typing import Sequence
from typing import Union

from pydantic import Field

from ._commands import uv
from ._utils import requirements_txt
from ._utils.base_manager import BaseManager
from ._utils.base_manager import BaseManagerInfo
from ._utils.base_manager import BaseRequirements
from ._utils.files import read_files
from ._utils.files import temporary_files
from ._utils.files import write_files
from ._utils.metadata import models
from .environment import Environment
from .environment import python_executable

_PYPROJECT_FILENAME = "pyproject.toml"
_LOCK_FILENAME = "uv.lock"
_CONSTRAINTS_FILENAME = "constraints.txt"
_PROJECT_NAME = "ewoks-workflow-requirements"


class UvManagerInfo(BaseManagerInfo):
    name: Literal["uv"] = Field(
        default="uv",
        description="Environments described and created by a `uv` project.",
        examples=["uv"],
    )


class UvRequirements(BaseRequirements):
    manager: UvManagerInfo


class UvManager(BaseManager):
    """Uses the `uv` project interface: `uv lock` describes an environment with a
    `pyproject.toml` and a `uv.lock` file, `uv sync` reproduces the environment
    from those files.

    When the current environment is the `.venv` of a uv project, its
    `pyproject.toml` and `uv.lock` are stored as the manager files. Otherwise no
    files are stored and the stored python distributions describe the
    environment.

    The location of an environment is a uv project. The prefix is the `.venv`
    directory of the project, except for `create_native_environment`: then uv
    decides, and the prefix can be outside the project.

    The command invokes uv. For example `UvManager("/path/to/uv")`.
    """

    NAME = "uv"
    PRIORITY = 1
    REQUIREMENTS_MODEL = UvRequirements
    COMMAND_EXAMPLE = "uv"
    ENVIRONMENT_SUBDIR = ".venv"
    CAN_INSTALL_IN_PLACE = True

    def __init__(self, *command: str) -> None:
        if not command:
            command = ("uv",)
        super().__init__(*command)

    def version(self) -> Optional[str]:
        """Returns None when this manager is not available."""
        return uv.version(self._cmd_args)

    def is_active(self) -> bool:
        """Manager is explicitly active."""
        return (
            "UV" in os.environ
            or _created_by_uv(Path(sys.prefix))
            or _is_project(Path(sys.prefix).parent)
        )

    @classmethod
    def installed_distribution(cls, distribution: models.Distribution) -> bool:
        """The distribution was installed by this package manager."""
        installer = cls._installer(distribution)
        # PyPI distributions of a pixi workspace are installed by the uv that pixi
        # vendors ("uv-pixi")
        return "uv" in installer and "pixi" not in installer

    def create_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """
        :raises RuntimeError: creation failed
        """
        return self._create_environment(super().environment(location), python_version)

    def create_native_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """uv decides where the prefix is, like for `uv sync`.

        :raises RuntimeError: creation failed
        """
        # The project that the environment belongs to (see `environment`)
        write_files(location, {_PYPROJECT_FILENAME: _pyproject([], "")})
        uv.create_project_venv(self._cmd_args, location, _python(python_version))
        return self.environment(location)

    def _create_environment(
        self, environment: Environment, python_version: Optional[str]
    ) -> Environment:
        uv.create_venv(self._cmd_args, environment.prefix, _python(python_version))
        return environment

    def environment(self, location: Union[str, Path]) -> Environment:
        """Environment of the project at this location. The prefix is the `.venv`
        directory of the project or, when the project has none, the environment
        that `uv sync` uses for the project."""
        environment = super().environment(location)
        if environment.exists() or not _is_project(environment.location):
            return environment
        prefix = self._project_prefix(environment.location)
        return Environment(
            location=environment.location, python=python_executable(prefix)
        )

    def _project_prefix(self, project: Path) -> Path:
        """Prefix of the environment that `uv sync` uses for this project."""
        try:
            return uv.project_prefix(self._cmd_args, project)
        except RuntimeError:
            # Older uv versions have no JSON output: the documented rule of `uv sync`
            return project / os.environ.get(
                "UV_PROJECT_ENVIRONMENT", self.ENVIRONMENT_SUBDIR
            )

    def _gather_files(
        self, distributions: List[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        project = self._current_project()
        if project is not None:
            files = read_files(project, _PYPROJECT_FILENAME, _LOCK_FILENAME)
            if len(files) == 2:
                return files
        # No uv project: no files
        return super()._gather_files(distributions, python_version)

    def _current_project(self) -> Optional[Path]:
        """uv project of the current environment. Returns None when there is none.
        The environment can be the `.venv` of the project or the environment that
        `uv sync` uses for the project. The project is the workspace that uv finds
        from the current directory (`uv workspace dir`)."""
        prefix = Path(sys.prefix)
        candidates = [prefix.parent]
        try:
            candidates.append(uv.workspace_directory(self._cmd_args))
        except RuntimeError:
            # Not in a uv workspace, or uv before 0.10
            pass
        for project in candidates:
            if not _is_project(project):
                continue
            prefixes = (
                project / self.ENVIRONMENT_SUBDIR,
                self._project_prefix(project),
            )
            if prefix.resolve() in [p.resolve() for p in prefixes]:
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
            uv.lock(self._cmd_args, directory)
            lock = read_files(directory, _LOCK_FILENAME)

        return {**files, **lock}

    def _install_files(
        self, files: Mapping[str, str], environment: Environment
    ) -> None:
        if self._owns(environment):
            write_files(environment.location, _workspace_root(files))
            uv.sync(self._cmd_args, environment.location, environment.prefix)
            return

        # An environment that is not a uv project can only be filled through the
        # pip-compatible interface of uv: `uv sync` always targets '<project>/.venv'
        with temporary_files(files) as directory:
            filename = directory / requirements_txt.REQUIREMENTS_FILENAME
            uv.export_requirements(self._cmd_args, directory, filename)
            uv.pip_install(self._cmd_args, environment.python, "-r", filename)

    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        if self._owns(environment):
            # Versions can change when the project does not pin them
            uv.add(
                self._cmd_args, environment.location, environment.prefix, *specifiers
            )
            return

        constraints = requirements_txt.version_constraints(
            requirements.python.distributions
        )
        if not constraints:
            uv.pip_install(self._cmd_args, environment.python, *specifiers)
            return
        with temporary_files({_CONSTRAINTS_FILENAME: "\n".join(constraints)}) as tmpdir:
            uv.pip_install(
                self._cmd_args,
                environment.python,
                *specifiers,
                "--constraint",
                tmpdir / _CONSTRAINTS_FILENAME,
            )


def _pyproject(requirements: Sequence[str], python_version: str) -> str:
    """Content of a `pyproject.toml` file for a project that is not a package."""
    dependencies = "".join(f"    {json.dumps(req)},\n" for req in requirements)
    if python_version:
        python = f'requires-python = "=={python_version}"\n'
    else:
        python = ""
    return f"""[project]
name = {json.dumps(_PROJECT_NAME)}
version = "0.0.0"
{python}dependencies = [
{dependencies}]

[tool.uv]
package = false
"""


def _workspace_root(files: Mapping[str, str]) -> Dict[str, str]:
    """Project files that make the project the root of its own workspace. Otherwise
    uv makes the project a member of a workspace in a parent directory, with the
    lock file and the environment of that workspace."""
    pyproject = files.get(_PYPROJECT_FILENAME)
    if pyproject is None or "[tool.uv.workspace]" in pyproject:
        return dict(files)
    return {**files, _PYPROJECT_FILENAME: f"{pyproject}\n[tool.uv.workspace]\n"}


def _python(python_version: Optional[str]) -> str:
    """Python request for `uv venv`."""
    # Without a python request, uv selects one of its own interpreters
    return python_version or sys.executable


def _is_project(directory: Path) -> bool:
    """Directory is a uv project."""
    if (directory / _LOCK_FILENAME).is_file():
        return True
    pyproject = read_files(directory, _PYPROJECT_FILENAME).get(_PYPROJECT_FILENAME, "")
    return "[tool.uv" in pyproject


def _created_by_uv(prefix: Path) -> bool:
    """Environment is a virtual environment created by uv."""
    try:
        with open(prefix / "pyvenv.cfg", "r", encoding="utf-8") as fh:
            return any(line.split("=")[0].strip() == "uv" for line in fh)
    except OSError:
        return False
