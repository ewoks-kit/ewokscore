import ast
import os
import sys
from importlib.util import find_spec
from pathlib import Path
from typing import Dict
from typing import Iterable
from typing import List
from typing import Optional
from typing import Union

from .._commands import pip
from .urls import remove_credentials

_LOCATION_OPTIONS = ("target", "prefix", "root", "user")


def install_env(python: Union[str, Path]) -> Dict[str, Optional[str]]:
    """Variables for `pip install` with the pip of this python, so that pip installs
    in the environment of this python. They keep the pip configuration, except the
    options that install elsewhere.

    :raises RuntimeError: the pip configuration cannot be read
    """
    # Values of the "install" section override values of the "global" section
    options = _options(python, ("global", "install"))

    # The variables replace the configuration files
    extra_env: Dict[str, Optional[str]] = {"PIP_CONFIG_FILE": os.devnull}
    for name, value in options.items():
        if _variable(name) not in os.environ:
            extra_env[_variable(name)] = value
    for name in _LOCATION_OPTIONS:
        extra_env[_variable(name)] = None
    extra_env["PIP_USER"] = "0"
    return extra_env


_PYPI = "https://pypi.org/simple"


def package_indexes() -> List[str]:
    """URLs of the package indexes that the pip of the current environment uses in
    addition to, or instead of PyPI. The credentials are removed.

    :raises RuntimeError: the pip configuration cannot be read
    """
    if find_spec("pip") is None:
        return []
    options = _options(sys.executable, ("global", "install", ":env:"))
    urls = f"{options.get('index-url', '')} {options.get('extra-index-url', '')}"
    indexes = [url.rstrip("/") for url in remove_credentials(urls).split()]
    return [url for url in dict.fromkeys(indexes) if url != _PYPI]


def _options(python: Union[str, Path], sections: Iterable[str]) -> Dict[str, str]:
    """Options in these sections of the pip configuration. The last section takes
    precedence.

    :raises RuntimeError: the pip configuration cannot be read
    """
    output = pip.list_config(python)
    options = {}
    for section in sections:
        for line in output.splitlines():
            key, _, value = line.partition("=")
            if key.startswith(f"{section}."):
                options[key[len(section) + 1 :]] = ast.literal_eval(value)
    return options


def _variable(option: str) -> str:
    return "PIP_" + option.upper().replace("-", "_")
