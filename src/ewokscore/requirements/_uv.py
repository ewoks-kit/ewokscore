import json
import os
import re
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

from ._utils import requirements_txt
from ._utils.base_manager import BaseManager
from ._utils.base_manager import BaseManagerInfo
from ._utils.base_manager import BaseRequirements
from ._utils.files import read_files
from ._utils.files import temporary_files
from ._utils.files import write_files
from ._utils.metadata import models
from .environment import Environment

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
        try:
            output = self._check_output("--version")
        except RuntimeError:
            return None
        # For example "uv 0.12.1 (x86_64-unknown-linux-gnu)"
        match = re.search(r"(\d+\.\d+(?:\.\d+)*)", output)
        if not match:
            return None
        return match.group(1)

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
        environment = self.environment(location)
        # Without a python request, uv selects one of its own interpreters
        python = python_version or sys.executable
        self._check_call("venv", "--python", python, environment.prefix)
        return environment

    def _gather_files(
        self, distributions: List[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        project = Path(sys.prefix).parent
        files = read_files(project, _PYPROJECT_FILENAME, _LOCK_FILENAME)
        if len(files) == 2:
            return files
        # No uv project: no files
        return super()._gather_files(distributions, python_version)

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
            self._check_call("lock", "--project", directory)
            lock = read_files(directory, _LOCK_FILENAME)

        return {**files, **lock}

    def _install_files(
        self, files: Mapping[str, str], environment: Environment
    ) -> None:
        if self._owns(environment):
            write_files(environment.location, _workspace_root(files))
            self._sync(environment.location)
            return

        # An environment that is not a uv project can only be filled through the
        # pip-compatible interface of uv: `uv sync` always targets '<project>/.venv'
        with temporary_files(files) as directory:
            filename = directory / requirements_txt.REQUIREMENTS_FILENAME
            self._check_call(
                "export",
                "--frozen",
                "--no-hashes",
                "--quiet",
                "--project",
                directory,
                "--output-file",
                filename,
            )
            self._pip_install(environment, "-r", filename)

    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        if self._owns(environment):
            # Versions can change when the project does not pin them
            self._check_call("add", "--project", environment.location, *specifiers)
            return

        constraints = requirements_txt.version_constraints(
            requirements.python.distributions
        )
        if not constraints:
            self._pip_install(environment, *specifiers)
            return
        with temporary_files({_CONSTRAINTS_FILENAME: "\n".join(constraints)}) as tmpdir:
            self._pip_install(
                environment,
                *specifiers,
                "--constraint",
                tmpdir / _CONSTRAINTS_FILENAME,
            )

    def _sync(self, location: Path) -> None:
        self._check_call(
            "sync", "--frozen", "--no-install-project", "--project", location
        )

    def _pip_install(
        self, environment: Environment, *arguments: Union[str, Path]
    ) -> None:
        self._check_call(
            "pip",
            "install",
            "--no-cache",
            "--python",
            environment.python,
            *arguments,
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


def _is_project(directory: Path) -> bool:
    """Directory is a uv project."""
    return (directory / _LOCK_FILENAME).is_file()


def _created_by_uv(prefix: Path) -> bool:
    """Environment is a virtual environment created by uv."""
    try:
        with open(prefix / "pyvenv.cfg", "r", encoding="utf-8") as fh:
            return any(line.split("=")[0].strip() == "uv" for line in fh)
    except OSError:
        return False
