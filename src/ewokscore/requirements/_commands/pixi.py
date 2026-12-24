"""Commands of pixi."""

import json
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Dict
from typing import List
from typing import Optional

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


def environment_prefixes(command: Command, workspace: Path) -> Dict[str, Path]:
    """Prefix of each environment of the workspace. It may not exist yet.

    :raises RuntimeError: prefixes unknown
    """
    output = _process.check_output(
        *command,
        "info",
        "--json",
        "--manifest-path",
        workspace,
        extra_env=_cache_dir_env(command),
    )
    try:
        environments = json.loads(output)["environments_info"]
        return {env["name"]: Path(env["prefix"]) for env in environments}
    except (ValueError, LookupError, TypeError) as ex:
        raise RuntimeError("Cannot determine the pixi environments") from ex


def default_channels(command: Command) -> List[str]:
    """Channels in the pixi configuration.

    :raises RuntimeError: no channels configured
    """
    output = _process.check_output(
        *command,
        "config",
        "list",
        "default-channels",
        "--json",
        extra_env=_cache_dir_env(command),
    )
    try:
        return json.loads(output)["default-channels"]
    except (ValueError, KeyError):
        raise RuntimeError("No channels in the pixi configuration") from None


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
