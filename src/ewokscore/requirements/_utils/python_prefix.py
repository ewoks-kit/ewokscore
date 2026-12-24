import os
from pathlib import Path


def is_conda_environment(prefix: Path) -> bool:
    """Environment with conda packages, created by conda or pixi."""
    return (prefix / "conda-meta").is_dir()


def is_pixi_environment(prefix: Path) -> bool:
    """Environment created by pixi, inside or outside the workspace."""
    return (prefix / "conda-meta" / "pixi").is_file()


def is_virtual_environment(prefix: Path) -> bool:
    return (prefix / "pyvenv.cfg").is_file()


def is_activated_virtual_environment(prefix: Path) -> bool:
    """Virtual environment that is activated, for example by `uv run`."""
    activated = os.environ.get("VIRTUAL_ENV")
    if not activated or not is_virtual_environment(prefix):
        return False
    return Path(activated).resolve() == prefix.resolve()
