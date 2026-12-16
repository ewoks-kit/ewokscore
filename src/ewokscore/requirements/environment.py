import json
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict
from typing import Optional
from typing import Tuple
from typing import Union

from ._utils import poetry_project
from ._utils import process

logger = logging.getLogger(__name__)

EWOKS_ENVIRONMENTS_ROOT = Path("~", ".ewoks", "envs")
"""Default root directory of named environments."""

ENVIRONMENT_SUBDIRS: Tuple[str, ...] = (
    "",  # the location is the prefix, for example created by `python -m venv`
    ".venv",  # uv and poetry project
)


@dataclass(frozen=True)
class Environment:
    """Workflow environment: a python environment for a workflow, together with the
    files of the package manager that describe it. For pip-venv and conda, it is
    only the python environment. For uv and poetry, it is a project with its python
    environment. For pixi, it is a workspace with one of its python environments.

    It has a location and a prefix. The location is the directory with the files of
    the package manager. The prefix is the root directory of the python environment.
    """

    location: Path
    """Directory with the files of the package manager, for example `pyproject.toml`:
    the project directory (uv, poetry) or the workspace directory (pixi). For
    pip-venv and conda, it is the prefix."""

    python: Path
    """Python interpreter of the environment."""

    @classmethod
    def current(cls) -> "Environment":
        """Environment of the running python interpreter."""
        return cls(location=Path(sys.prefix), python=Path(sys.executable))

    @classmethod
    def at_location(cls, location: Union[str, Path], subdir: str = "") -> "Environment":
        """Environment with the prefix `<location>/<subdir>`."""
        location = Path(os.path.abspath(location))
        prefix = location / subdir if subdir else location
        return cls(location=location, python=python_executable(prefix))

    @classmethod
    def from_location(cls, location: Union[str, Path]) -> "Environment":
        """Environment at this location. The prefix is the first one found:

        - the location itself;
        - the `.venv` directory of the location;
        - the only environment of a pixi workspace, or its default environment when
          it has several;
        - the environment that poetry created for the project, which can be outside
          the location (`virtualenvs.path`).

        :raises ValueError: no python interpreter found or several pixi environments
                            without a default one
        """
        for subdir in ENVIRONMENT_SUBDIRS:
            environment = cls.at_location(location, subdir)
            if environment.python.is_file():
                return environment

        environments = _pixi_environments(location)
        if len(environments) == 1:
            return list(environments.values())[0]
        if environments:
            env_message = (
                f"Several pixi environments found in '{location}': "
                f"{', '.join(environments)}"
            )
            # Example of a path to pass, other than the default environment
            named_env_paths = [
                environment.prefix
                for name, environment in environments.items()
                if name != "default"
            ]
            example = f"for example '--env {named_env_paths[0]}'"
            if "default" in environments:
                logger.warning(
                    f"{env_message}\nUsing the default environment. To use another "
                    f"one, rerun with its path in --env, {example}"
                )
                return environments["default"]
            raise ValueError(
                f"{env_message}\nRerun with the path of one of them in --env, {example}"
            )

        python = poetry_project.project_python(location)
        if python is not None:
            return cls(location=Path(os.path.abspath(location)), python=python)

        raise ValueError(f"No python environment found in '{location}'")

    @property
    def prefix(self) -> Path:
        """Root directory of the python environment. It contains the python
        interpreter and the installed distributions. In a running python interpreter,
        `sys.prefix` gives the prefix.

        For pip-venv and conda, the prefix is the location. For uv and poetry, it is
        the `.venv` directory in the location. For pixi, it is the `.pixi/envs/<name>`
        directory in the location. Poetry can also put the prefix in a subdirectory
        of the directory that `poetry config virtualenvs.path` shows.
        """
        directory = self.python.parent
        if directory.name in ("bin", "Scripts"):
            return directory.parent
        return directory

    def exists(self) -> bool:
        return self.python.is_file()

    def python_version(self) -> str:
        """
        :raises RuntimeError: environment has no python interpreter
        """
        return interpreter_version(self.python)

    def distribution_version(self, name: str) -> Optional[str]:
        """Returns None when the distribution is not installed.

        :raises RuntimeError: environment has no python interpreter
        """
        code = (
            "import importlib.metadata as m\n"
            f"try: print(m.version({name!r}))\n"
            "except m.PackageNotFoundError: pass"
        )
        return self._python_output(code) or None

    def distribution_versions(self) -> Dict[str, str]:
        """Versions of the installed distributions by name.

        :raises RuntimeError: environment has no python interpreter
        """
        code = (
            "import importlib.metadata as m, json\n"
            "print(json.dumps({d.metadata['Name']: d.version for d in m.distributions()}))"
        )
        return json.loads(self._python_output(code))

    def _python_output(self, code: str) -> str:
        return process.check_output(self.python, "-c", code).strip()


def _pixi_environments(location: Union[str, Path]) -> Dict[str, Environment]:
    """Environments of a pixi workspace by name, which look like
    <workspace>/.pixi/envs/<name>.
    """
    environments = {}
    for prefix in sorted((Path(location) / ".pixi" / "envs").glob("*")):
        subdir = os.path.join(".pixi", "envs", prefix.name)
        environment = Environment.at_location(location, subdir)
        if environment.python.is_file():
            environments[prefix.name] = environment
    return environments


def python_executable(prefix: Path) -> Path:
    """Python interpreter of an environment prefix. The interpreter of a virtual
    environment is returned when the environment does not exist yet.
    """
    relative_paths = _interpreters()
    for relative in relative_paths:
        python = prefix / relative
        if python.is_file():
            return python
    return prefix / relative_paths[0]


def _interpreters() -> Tuple[Path, ...]:
    """Interpreter paths relative to an environment prefix, the first one being where
    a virtual environment has it. On Windows the other environments (a python
    installation, conda and pixi) have it in the prefix itself.
    """
    if sys.platform == "win32":
        return (Path("Scripts", "python.exe"), Path("python.exe"))
    return (Path("bin", "python"),)


def interpreter_version(python: Union[str, Path]) -> str:
    """Version of a python interpreter.

    :raises RuntimeError: not a python interpreter
    """
    return process.check_output(
        python, "-c", "import platform; print(platform.python_version())"
    ).strip()


def create_venv(
    base_python: Union[str, Path], prefix: Path, python_version: Optional[str] = None
) -> None:
    """Create a virtual environment with the `venv` module, which cannot provide
    another python version than the one of the interpreter that creates it.

    :raises RuntimeError: creation failed
    """
    if python_version:
        base_version = interpreter_version(base_python)
        if python_version != base_version:
            logger.warning(
                "'venv' cannot provide python %s: creating the environment with "
                "python %s instead",
                python_version,
                base_version,
            )
    process.check_call(base_python, "-m", "venv", prefix)
