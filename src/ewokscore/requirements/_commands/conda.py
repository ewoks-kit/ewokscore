"""Commands of conda, mamba and micromamba."""

import json
from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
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
    info = _info(command)
    # 'envs_dirs' for conda, 'envs directories' for mamba and micromamba
    directories = info.get("envs_dirs") or info.get("envs directories")
    if not directories:
        raise RuntimeError("No environment directories in the output of 'conda info'")
    return [Path(directory) for directory in directories]


def export_environment(command: Command, prefix: str) -> str:
    """Content of an `environment.yml` file that describes the environment.

    :raises RuntimeError: command failed
    """
    return _process.check_output(*command, "env", "export", "--prefix", prefix)


def update_environment(command: Command, prefix: Path, filename: Path) -> None:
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
        # `conda env update` has no `--yes` option and never asks
        extra_env={"MAMBA_ALWAYS_YES": "true"},
    )


def run_command(command: Command, prefix: Path) -> Command:
    """Command that runs another command in the activated environment."""
    return (*command, "run", "--prefix", str(prefix))


def python_executable(command: Command) -> Optional[str]:
    """Python interpreter that runs conda. Returns None when it is not a python
    program: only conda and mamba 1 are.

    :raises RuntimeError: command failed
    """
    return _info(command).get("sys.executable")


def conda_ssl_verify(command: Command) -> str:
    """Value of `ssl_verify` in the configuration of conda or mamba 1.

    :raises RuntimeError: command failed
    """
    return _ssl_verify(
        _process.check_output(*command, "config", "--show", "ssl_verify")
    )


def mamba_ssl_verify(command: Command) -> str:
    """Value of `ssl_verify` in the configuration of mamba or micromamba.

    :raises RuntimeError: command failed
    """
    return _ssl_verify(_process.check_output(*command, "config", "list", "ssl_verify"))


def _ssl_verify(output: str) -> str:
    return output.partition("ssl_verify:")[2].strip()


def _info(command: Command) -> Dict[str, Any]:
    output = _process.check_output(*command, "info", "--json")
    try:
        return json.loads(output)
    except ValueError as ex:
        raise RuntimeError("Invalid output of 'conda info'") from ex
