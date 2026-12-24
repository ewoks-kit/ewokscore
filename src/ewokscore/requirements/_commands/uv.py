"""Commands of uv."""

import json
from pathlib import Path
from typing import Dict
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


def create_project_venv(command: Command, project: Path, python: str) -> None:
    """Create an environment for the project. uv decides where the prefix is.

    :param python: python version or interpreter.
    :raises RuntimeError: command failed
    """
    _process.check_call(*command, "venv", "--python", python, "--project", project)


def workspace_directory(command: Command) -> Path:
    """Directory of the workspace that uv finds from the current directory.

    :raises RuntimeError: not in a uv workspace, or uv before 0.10
    """
    return Path(_process.check_output(*command, "workspace", "dir").strip())


def project_prefix(command: Command, project: Path) -> Path:
    """Prefix of the environment that `uv sync` uses for the project.

    :raises RuntimeError: prefix unknown, for example an older uv version
    """
    output = _process.check_output(
        *command,
        "sync",
        "--dry-run",
        "--quiet",
        "--output-format",
        "json",
        "--preview-features",
        "json-output",
        "--project",
        project,
    )
    try:
        return Path(json.loads(output)["sync"]["environment"]["path"])
    except (ValueError, KeyError, TypeError) as ex:
        raise RuntimeError("No environment in the output of 'uv sync'") from ex


def lock(command: Command, project: Path) -> None:
    """
    :raises RuntimeError: the dependencies cannot be resolved
    """
    _process.check_call(*command, "lock", "--project", project)


def sync(command: Command, project: Path, prefix: Path) -> None:
    """Install the lock file of the project in the environment with this prefix.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command,
        "sync",
        "--frozen",
        "--no-install-project",
        "--project",
        project,
        extra_env=_project_env(prefix),
    )


def add(command: Command, project: Path, prefix: Path, *specifiers: str) -> None:
    """Add dependencies to the project and install them in the environment with this
    prefix.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command,
        "add",
        "--project",
        project,
        *specifiers,
        extra_env=_project_env(prefix),
    )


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


def _project_env(prefix: Path) -> Dict[str, str]:
    return {"UV_PROJECT_ENVIRONMENT": str(prefix)}
