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

from ._commands import interpreter

logger = logging.getLogger(__name__)

EWOKS_ENVIRONMENTS_ROOT = Path("~", ".ewoks", "envs")
"""Default root directory of named environments."""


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

    @property
    def prefix(self) -> Path:
        """Root directory of the python environment. It contains the python
        interpreter and the installed distributions. In a running python interpreter,
        `sys.prefix` gives the prefix.

        For pip-venv and conda, the prefix is the location. For uv and poetry, it is
        the `.venv` directory in the location. For pixi, it is the `.pixi/envs/<name>`
        directory in the location. The configuration of the package manager can also
        put the prefix outside the location, for example
        `poetry config virtualenvs.path`.
        """
        directory = self.python.parent
        if directory.name in ("bin", "Scripts"):
            return directory.parent
        return directory

    @property
    def directories(self) -> Tuple[Path, ...]:
        """The location, and the prefix when it is outside the location."""
        if self.location in (self.prefix, *self.prefix.parents):
            return (self.location,)
        return (self.location, self.prefix)

    def exists(self) -> bool:
        return self.python.is_file()

    def python_version(self) -> str:
        """
        :raises RuntimeError: environment has no python interpreter
        """
        return interpreter.version(self.python)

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
        return interpreter.run_code(self.python, code)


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
