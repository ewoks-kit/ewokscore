"""Commands of a python interpreter."""

from pathlib import Path
from typing import Union

from . import _process


def run_code(python: Union[str, Path], code: str, isolated: bool = False) -> str:
    """Output of the code, without leading and trailing whitespace.

    :param isolated: ignore `PYTHONPATH`, the user site and the current directory.
    :raises RuntimeError: command failed
    """
    options = ["-I"] if isolated else []
    return _process.check_output(python, *options, "-c", code).strip()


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
