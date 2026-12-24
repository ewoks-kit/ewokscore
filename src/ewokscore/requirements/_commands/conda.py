"""Commands of conda, mamba and micromamba."""

import json
from pathlib import Path
from typing import List
from typing import Mapping
from typing import Optional

from . import _process
from ._process import Command


def version(command: Command) -> Optional[str]:
    """Returns None when conda is not available."""
    # For example "conda 25.11.1" or "2.4.0" for mamba
    return _process.command_version(*command, "--version")


def create(command: Command, prefix: Path, *packages: str) -> None:
    """
    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command, "create", "--yes", "--quiet", "--prefix", prefix, *packages
    )


def environment_directories(command: Command) -> List[Path]:
    """Directories in which conda looks for named environments.

    :raises RuntimeError: directories unknown
    """
    # 'conda config --show envs_dirs' is not supported by mamba
    output = _process.check_output(*command, "info", "--json")
    try:
        info = json.loads(output)
    except ValueError as ex:
        raise RuntimeError("Invalid output of 'conda info'") from ex
    # 'envs_dirs' for conda, 'envs directories' for mamba and micromamba
    directories = info.get("envs_dirs") or info.get("envs directories")
    if not directories:
        raise RuntimeError("No environment directories in the output of 'conda info'")
    return [Path(directory) for directory in directories]


def new_environment_prefix(command: Command, name: str) -> Path:
    """Prefix that conda chooses for a new environment with this name.

    :raises RuntimeError: prefix unknown, for example when the environment exists
    """
    output = _process.check_output(
        *command, "create", "--yes", "--dry-run", "--json", "--name", name
    )
    try:
        return Path(json.loads(output)["prefix"])
    except (ValueError, LookupError, TypeError) as ex:
        raise RuntimeError("No prefix in the output of 'conda create'") from ex


def export_environment(command: Command, prefix: str) -> str:
    """Content of an `environment.yml` file that describes the environment.

    :raises RuntimeError: command failed
    """
    return _process.check_output(*command, "env", "export", "--prefix", prefix)


def update_environment(
    command: Command,
    prefix: Path,
    filename: Path,
    extra_env: Mapping[str, Optional[str]],
) -> None:
    """Install the packages of an `environment.yml` file.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command,
        "env",
        "update",
        "--quiet",
        "--prefix",
        prefix,
        "--file",
        filename,
        extra_env=extra_env,
    )
