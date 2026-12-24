"""Commands of a python interpreter."""

from pathlib import Path
from typing import Union

from . import _process


def run_code(python: Union[str, Path], code: str, *arguments: str) -> str:
    """Output of the code, without leading and trailing whitespace.

    :raises RuntimeError: command failed
    """
    return _process.check_output(python, "-c", code, *arguments).strip()


def version(python: Union[str, Path]) -> str:
    """
    :raises RuntimeError: not a python interpreter
    """
    return run_code(python, "import platform; print(platform.python_version())")


def create_venv(python: Union[str, Path], prefix: Path) -> None:
    """Create a virtual environment with the python version of this interpreter.

    :raises RuntimeError: command failed
    """
    _process.check_call(python, "-m", "venv", prefix)
