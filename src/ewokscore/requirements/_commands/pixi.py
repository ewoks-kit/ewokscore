"""Commands of pixi."""

import json
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Dict
from typing import List
from typing import Optional

from .._utils.files import temporary_files
from . import _process
from ._process import Command


def version(command: Command) -> Optional[str]:
    """Returns None when pixi is not available."""
    # For example "pixi 0.63.2"
    return _process.command_version(
        *command, "--version", extra_env=_cache_dir_env(command)
    )


def lock(command: Command, manifest: Path) -> None:
    """
    :raises RuntimeError: the dependencies cannot be resolved
    """
    _process.check_call(
        *command, "lock", "--manifest-path", manifest, extra_env=_cache_dir_env(command)
    )


def install(command: Command, workspace: Path, environment_name: str) -> None:
    """Install an environment of the workspace.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command,
        "install",
        "--manifest-path",
        workspace,
        "--environment",
        environment_name,
        extra_env=_cache_dir_env(command),
    )


def add_pypi(command: Command, workspace: Path, *specifiers: str) -> None:
    """Add python distributions to the workspace, without installing them.

    :raises RuntimeError: command failed
    """
    _process.check_call(
        *command,
        "add",
        "--pypi",
        *specifiers,
        "--manifest-path",
        workspace,
        "--no-install",
        extra_env=_cache_dir_env(command),
    )


def default_channels(command: Command) -> List[str]:
    """Channels that `pixi init` puts in a new workspace.

    :raises RuntimeError: channels unknown
    """
    extra_env = _cache_dir_env(command)
    with temporary_files({}) as directory:
        _ = _process.check_output(*command, "init", directory, extra_env=extra_env)
        output = _process.check_output(
            *command,
            "info",
            "--json",
            "--manifest-path",
            directory,
            extra_env=extra_env,
        )
    try:
        return json.loads(output)["environments_info"][0]["channels"]
    except (ValueError, LookupError):
        raise RuntimeError("Cannot determine the pixi channels") from None


def platform(command: Command) -> str:
    """Platform of this machine, for example `linux-64`.

    :raises RuntimeError: platform unknown
    """
    output = _process.check_output(
        *command, "info", "--json", extra_env=_cache_dir_env(command)
    )
    try:
        return json.loads(output)["platform"]
    except (ValueError, KeyError):
        raise RuntimeError("Cannot determine the pixi platform") from None


def _cache_dir_env(command: Command) -> Dict[str, str]:
    if _has_cache_dir(command):
        return dict()
    return {"PIXI_CACHE_DIR": str(Path(tempfile.gettempdir()) / "pixi-cache")}


@lru_cache
def _has_cache_dir(command: Command) -> bool:
    """Pixi can determine its cache directory. It fails, for example, on a Windows
    service account without `LOCALAPPDATA`."""
    try:
        output = _process.check_output(*command, "info", "--json")
        return bool(json.loads(output).get("cache_dir"))
    except (RuntimeError, ValueError):
        return False
