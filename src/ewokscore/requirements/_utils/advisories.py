"""Security problems of package managers.

When a new problem is published, add an `Advisory`. When it concerns pip, also add
the `PipRelease` that fixes it. When it concerns certificates, also add the first line
of each compromised certificate to `COMPROMISED_CERTIFICATES`.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from typing import Tuple

from packaging.version import Version

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Advisory:
    """Security problem of all versions of a tool before `fixed_version`."""

    tool: str
    fixed_version: str
    problem: str
    url: str


@dataclass(frozen=True)
class PipRelease:
    """Wheel of a pip version. The hash makes the download with an older pip secure."""

    version: str
    minimum_python: str
    url: str
    sha256: str


class InsecureInstallerError(RuntimeError):
    """The installation needs a tool with a known security problem."""


_EMUDHRA = "trusts compromised certificates: its downloads can be intercepted"
_EMUDHRA_URL = "https://discuss.python.org/t/109576"

ADVISORIES: Tuple[Advisory, ...] = (
    Advisory("pip", "26.2.2", _EMUDHRA, _EMUDHRA_URL),
    Advisory("pixi", "0.82.1", _EMUDHRA, _EMUDHRA_URL),
)

COMPROMISED_CERTIFICATES: Tuple[str, ...] = (
    # emSign ECC Root CA - G3
    "MIICTjCCAdOgAwIBAgIKPPYHqWhwDtqLhDAKBggqhkjOPQQDAzBrMQswCQYDVQQG",
    # AAA Certificate Services
    "MIIEMjCCAxqgAwIBAgIBATANBgkqhkiG9w0BAQUFADB7MQswCQYDVQQGEwJHQjEb",
)

PIP_RELEASES: Tuple[PipRelease, ...] = (
    PipRelease(
        version="26.2.2",
        minimum_python="3.10",
        url="https://files.pythonhosted.org/packages/3f/06/3e4420302363fbb71be3c7f35ce042f54bfca330e3e66b3a2e3c4cca579f/pip-26.2.2-py3-none-any.whl",
        sha256="fd7f4dfa8190e014013b9f08f3e973f4e4c26ffd179a204895533a7254813a70",
    ),
)


def find_advisory(tool: str, version: str) -> Optional[Advisory]:
    """Advisory that applies to this version, the one with the highest fixed version."""
    advisories = [
        advisory
        for advisory in ADVISORIES
        if advisory.tool == tool and Version(version) < Version(advisory.fixed_version)
    ]
    return max(advisories, key=lambda a: Version(a.fixed_version), default=None)


def find_pip_release(python_version: str) -> Optional[PipRelease]:
    """Newest known pip release without advisories that supports this python."""
    releases = [
        release
        for release in PIP_RELEASES
        if Version(python_version) >= Version(release.minimum_python)
        and find_advisory("pip", release.version) is None
    ]
    return max(releases, key=lambda r: Version(r.version), default=None)


def refuse_version(
    advisory: Advisory, version: str, advice: str, allow_insecure: bool
) -> None:
    """
    :raises InsecureInstallerError: unless `allow_insecure`, which only warns
    """
    _refuse(
        f"{advisory.tool} {version} {advisory.problem} ({advisory.url}). {advice}",
        allow_insecure,
    )


def check_certificates(tool: str, filename: Path, allow_insecure: bool) -> None:
    """
    :param filename: PEM file with the certificates that the tool trusts.
    :raises InsecureInstallerError: the file has compromised certificates, unless
                                    `allow_insecure`, which only warns
    """
    lines = set(filename.read_text(encoding="utf-8", errors="replace").splitlines())
    if lines.isdisjoint(COMPROMISED_CERTIFICATES):
        return
    _refuse(
        f"{tool} {_EMUDHRA} ({_EMUDHRA_URL}). Upgrade the package that provides "
        f"'{filename}': certifi, ca-certificates or the certificates of the operating "
        "system.",
        allow_insecure,
    )


def _refuse(message: str, allow_insecure: bool) -> None:
    if not allow_insecure:
        raise InsecureInstallerError(
            f"{message} To install anyway, use 'allow_insecure' ('--allow-insecure')."
        )
    logger.warning(message)
