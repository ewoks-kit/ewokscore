"""Installation with a pip that has no known security problem."""

import logging
from typing import Optional
from typing import Sequence

from .._commands import pip
from .._commands._process import Command
from ..environment import Environment
from . import advisories
from . import pip_config
from . import requirements_txt
from .files import temporary_files

logger = logging.getLogger(__name__)

_CONSTRAINTS_FILENAME = "constraints.txt"


def check_python_version(python_version: str) -> None:
    """
    :raises InsecureInstallerError: every pip version for this python has a known
                                    security problem
    """
    # An old version for which all advisories apply
    advisory = advisories.find_advisory("pip", "0")
    if advisory and advisories.find_pip_release(python_version) is None:
        advisories.refuse_version(
            advisory,
            f"before {advisory.fixed_version}",
            _no_release_advice(python_version),
            allow_insecure=False,
        )


def install(
    environment: Environment,
    requirements: Sequence[str],
    *options: str,
    constraints: Optional[Sequence[str]] = None,
    launcher: Command = (),
    allow_insecure: bool = False,
) -> None:
    """Install with the pip of the environment. A pip with a known security problem
    is upgraded first, except in the current environment.

    :param requirements: lines of a `requirements.txt` file.
    :param options: options of `pip install`.
    :param constraints: lines of a pip constraints file.
    :param launcher: command that runs pip in the activated environment, for example
                     `conda run`.
    :param allow_insecure: only warn when the pip has a known security problem that
                           an upgrade cannot solve.
    :raises InsecureInstallerError: pip has a known security problem
    :raises RuntimeError: installation failed
    """
    _secure(environment, allow_insecure)
    _install(
        environment,
        requirements,
        *options,
        constraints=constraints,
        launcher=launcher,
    )


def _install(
    environment: Environment,
    requirements: Sequence[str],
    *options: str,
    constraints: Optional[Sequence[str]] = None,
    launcher: Command = (),
) -> None:
    files = {requirements_txt.REQUIREMENTS_FILENAME: "\n".join(requirements)}
    if constraints:
        files[_CONSTRAINTS_FILENAME] = "\n".join(constraints)

    with temporary_files(files) as directory:
        arguments = [*options, "-r", directory / requirements_txt.REQUIREMENTS_FILENAME]
        if constraints:
            arguments += ["--constraint", directory / _CONSTRAINTS_FILENAME]
        pip.install(
            environment.python,
            *arguments,
            extra_env=pip_config.install_env(environment.python),
            launcher=launcher,
        )


def _no_release_advice(python_version: str) -> str:
    return (
        f"No pip version for Python {python_version} solves this: use another "
        "package manager, for example uv."
    )


def _secure(environment: Environment, allow_insecure: bool) -> None:
    # The metadata can have another version: conda can replace the files of a pip
    # that pip upgraded
    pip_version = pip.version(environment.python)
    if pip_version is None:
        return
    advisory = advisories.find_advisory("pip", pip_version)
    if advisory is None:
        return

    python_version = environment.python_version()
    release = advisories.find_pip_release(python_version)
    if release is None:
        advice = _no_release_advice(python_version)
        advisories.refuse_version(advisory, pip_version, advice, allow_insecure)
        return

    if environment.python == Environment.current().python:
        advice = (
            f"Upgrade it: {environment.python} -m pip install "
            f'"pip @ {release.url}#sha256={release.sha256}"'
        )
        advisories.refuse_version(advisory, pip_version, advice, allow_insecure)
        return

    logger.info("Upgrade pip %s to %s", pip_version, release.version)
    requirement = f"pip=={release.version} --hash=sha256:{release.sha256}"
    try:
        _install(
            environment,
            [requirement],
            "--no-cache-dir",
            "--force-reinstall",
            "--require-hashes",
        )
    except RuntimeError as ex:
        advice = f"The upgrade to pip {release.version} failed ({ex})."
        advisories.refuse_version(advisory, pip_version, advice, allow_insecure)
