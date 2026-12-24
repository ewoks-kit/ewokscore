"""Commands of uv."""

from pathlib import Path
from typing import Optional
from typing import Union

from . import _process
from ._process import Command


def version(command: Command) -> Optional[str]:
    """Returns None when uv is not available."""
    # For example "uv 0.12.1 (x86_64-unknown-linux-gnu)"
    return _process.command_version(*command, "--version")


def create_venv(command: Command, prefix: Path, python: str) -> None:
    """
    :param python: python version or interpreter.
    :raises RuntimeError: command failed
    """
    _process.check_call(*command, "venv", "--python", python, prefix)


def lock(command: Command, project: Path) -> None:
    """
    :raises RuntimeError: the dependencies cannot be resolved
    """
    _process.check_call(*command, "lock", "--project", project)


def sync(command: Command, project: Path) -> None:
    """Install the lock file of the project in the environment of the project.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command, "sync", "--frozen", "--no-install-project", "--project", project
    )


def add(command: Command, project: Path, *specifiers: str) -> None:
    """Add dependencies to the project and install them.

    :raises RuntimeError: command failed
    """
    _process.check_call(*command, "add", "--project", project, *specifiers)


def export_requirements(command: Command, project: Path, filename: Path) -> None:
    """Write the lock file of the project in `requirements.txt` format.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command,
        "export",
        "--frozen",
        "--no-hashes",
        "--quiet",
        "--project",
        project,
        "--output-file",
        filename,
    )


def pip_install(command: Command, python: Path, *arguments: Union[str, Path]) -> None:
    """Install in the environment of a python interpreter.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command, "pip", "install", "--no-cache", "--python", python, *arguments
    )
