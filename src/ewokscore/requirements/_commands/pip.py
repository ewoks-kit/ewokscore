"""Commands of the pip of a python interpreter."""

import re
from pathlib import Path
from typing import Mapping
from typing import Optional
from typing import Union

from . import _process
from ._process import Command


def version(python: Union[str, Path]) -> Optional[str]:
    """Returns None without pip."""
    try:
        output = _process.check_output(python, "-m", "pip", "--version")
    except RuntimeError:
        return None
    # For example "pip 24.0 from /usr/lib/python3/dist-packages/pip (python 3.12)"
    match = re.match(r"pip (\S+)", output)
    if not match:
        return None
    return match.group(1)


def freeze(python: Union[str, Path]) -> str:
    """Installed distributions in `requirements.txt` format.

    :raises RuntimeError: command failed
    """
    return _process.check_output(python, "-m", "pip", "freeze")


def list_config(python: Union[str, Path]) -> str:
    """Lines like `global.index-url='https://pypi.org/simple'`.

    :raises RuntimeError: command failed
    """
    return _process.check_output(python, "-m", "pip", "config", "list")


def install(
    python: Union[str, Path],
    *arguments: Union[str, Path],
    extra_env: Mapping[str, Optional[str]],
    launcher: Command = (),
) -> None:
    """
    :param launcher: command that runs pip in the activated environment, for example
                     `conda run`.
    :raises RuntimeError: command failed
    """
    _process.check_call(
        *launcher, python, "-m", "pip", "install", *arguments, extra_env=extra_env
    )
