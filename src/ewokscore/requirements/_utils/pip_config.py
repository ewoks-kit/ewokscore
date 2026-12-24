import ast
import os
from pathlib import Path
from typing import Dict
from typing import Optional
from typing import Union

from .._commands import pip

ISOLATED_ENV: Dict[str, Optional[str]] = {
    "PIP_USER": "0",
    "PYTHONNOUSERSITE": "1",
    "PYTHONPATH": None,
}
"""Variables for `pip install` so that pip ignores distributions outside the
environment. Otherwise it does not install a distribution that it finds there."""

_LOCATION_OPTIONS = ("target", "prefix", "root", "user")


def install_env(python: Union[str, Path]) -> Dict[str, Optional[str]]:
    """Variables for `pip install` with the pip of this python, so that pip installs
    in the environment of this python. They keep the pip configuration, except the
    options that install elsewhere.

    :raises RuntimeError: the pip configuration cannot be read
    """
    output = pip.list_config(python)
    options = {}
    # Values of the "install" section override values of the "global" section
    for section in ("global", "install"):
        for line in output.splitlines():
            key, _, value = line.partition("=")
            if key.startswith(f"{section}."):
                options[key[len(section) + 1 :]] = ast.literal_eval(value)

    # The variables replace the configuration files
    extra_env: Dict[str, Optional[str]] = {"PIP_CONFIG_FILE": os.devnull}
    for name, value in options.items():
        if _variable(name) not in os.environ:
            extra_env[_variable(name)] = value
    for name in _LOCATION_OPTIONS:
        extra_env[_variable(name)] = None
    extra_env.update(ISOLATED_ENV)
    return extra_env


def _variable(option: str) -> str:
    return "PIP_" + option.upper().replace("-", "_")
