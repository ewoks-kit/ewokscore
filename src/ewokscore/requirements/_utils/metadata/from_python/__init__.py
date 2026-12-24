import json
import logging
import platform
import re
import sys
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Any
from typing import Dict
from typing import Optional

from packaging.utils import canonicalize_name

from ... import pip_config
from ...urls import local_path
from ...urls import remove_credentials
from .. import models
from . import _conda
from . import _git
from . import _vcs

logger = logging.getLogger(__name__)


@lru_cache(1)
def current_requirements() -> Dict[str, Any]:
    """
    Return installed python distributions.
    """
    distributions = [
        distribution
        for distribution in map(_distribution_from_metadata, metadata.distributions())
        if distribution is not None
    ]

    conda_packages = _conda.conda_packages(Path(sys.prefix))
    for distribution in distributions:
        if distribution.installer == "conda":
            key = canonicalize_name(distribution.name), distribution.version
            distribution.conda = conda_packages.get(key)

    return dict(
        system=_system_metadata(),
        python={
            **_python_metadata(),
            "package_indexes": pip_config.package_indexes(),
            "distributions": distributions,
        },
    )


def _system_metadata() -> Dict[str, Any]:
    uname = platform.uname()
    return dict(
        system=uname.system,
        release=uname.release,
        version=uname.version,
        machine=uname.machine,
        processor=uname.processor,
    )


def _python_metadata() -> Dict[str, Any]:
    return dict(
        version=platform.python_version(),
        implementation=platform.python_implementation(),
        compiler=platform.python_compiler(),
        build=", ".join(platform.python_build()),
    )


def _distribution_from_metadata(
    dist: metadata.Distribution,
) -> Optional[models.Distribution]:
    """Returns None when the metadata of the distribution is incomplete, for example
    when its removal failed."""
    name = dist.metadata["Name"] if dist.metadata else None
    version = dist.version if name else None
    if not name or not version:
        logger.warning("Skip an installed distribution without name or version")
        return None

    try:
        installer = dist.read_text("INSTALLER") or ""
        installer = installer.strip()
        if not installer:
            installer = None
    except Exception:
        installer = None

    # PEP 610: Direct URL Origin of installed distributions
    # https://packaging.python.org/en/latest/specifications/direct-url-data-structure/
    git_info = None
    vcs_info = None
    archive_info = None
    try:
        direct_url_text = dist.read_text("direct_url.json")
        direct_url = json.loads(direct_url_text) if direct_url_text else {}
    except Exception:
        direct_url = {}

    original_url = direct_url.get("url", "")
    url = remove_credentials(original_url)
    credentials_removed = url != original_url
    subdirectory = direct_url.get("subdirectory")
    has_info = False

    if not has_info and "vcs_info" in direct_url:
        system = direct_url["vcs_info"].get("vcs")
        commit = _commit(direct_url["vcs_info"])
        remote = _remote(system, original_url, commit)
        public_remote = remove_credentials(remote) if remote else None
        fields = dict(
            commit=commit,
            remote=public_remote,
            subdirectory=subdirectory,
            uncommitted_changes=False,
            credentials_removed=public_remote != remote,
        )
        if commit and system == "git":
            git_info = models.GitInfo(**fields)
            has_info = True
        elif commit and system in ("hg", "svn", "bzr"):
            vcs_info = models.VcsInfo(system=system, **fields)
            has_info = True

    if not has_info and "dir_info" in direct_url:
        if url.startswith("file://") or "://" not in url:
            path = local_path(url) or Path(url)
            if path.exists():
                vcs_info = _vcs.vcs_info_from_path(path)
                if vcs_info is None:
                    git_info = _git.git_info_from_path(path)
                has_info = bool(vcs_info or git_info)

    if not has_info and "archive_info" in direct_url:
        if not url.startswith("file://") and "://" in url:
            archive = direct_url["archive_info"]

            if "hashes" in archive:
                hashes = archive["hashes"]
            elif "hash" in archive:
                # deprecated
                algo, value = archive["hash"].split("=", 1)
                hashes = {algo: value}
            else:
                hashes = {}

            if subdirectory:
                url = f"{url}#subdirectory={subdirectory}"
            archive_info = models.ArchiveInfo(
                url=url, hashes=hashes, credentials_removed=credentials_removed
            )
            has_info = True

    repository = git_info or vcs_info

    source = repository or archive_info
    if source and source.credentials_removed:
        logger.warning(
            "The credentials in the URL of %s are not saved: access to '%s' may be "
            "needed to install it",
            name,
            repository.remote if repository else url,
        )

    can_install_elsewhere = archive_info or (repository and repository.remote)
    # Conda saves the path in which it built the package
    local_source = bool(url) and not can_install_elsewhere and installer != "conda"
    if local_source:
        logger.warning(
            "%s %s was installed from '%s': it may not be possible to install it "
            "elsewhere",
            name,
            version,
            url,
        )

    return models.Distribution(
        name=name,
        version=version,
        git=git_info,
        vcs=vcs_info,
        archive=archive_info,
        installer=installer,
        local_source=local_source,
    )


def _commit(vcs_info: Dict[str, str]) -> Optional[str]:
    # The Mercurial commit saved by pip is a number that can differ between clones
    requested = vcs_info.get("requested_revision") or ""
    if vcs_info.get("vcs") == "hg" and re.fullmatch("[0-9a-f]{40}", requested):
        return requested
    return vcs_info.get("commit_id")


def _remote(system: Optional[str], url: str, commit: Optional[str]) -> Optional[str]:
    """The URL, or the remote of the repository when the URL is a local directory."""
    directory = local_path(url)
    if directory is None:
        return url
    if system == "git" and commit:
        return _git.find_remote(directory, commit)
    # The number of a Mercurial commit is only valid in the local repository
    if system == "hg" and commit and len(commit) == 40:
        return _vcs.find_mercurial_remote(directory, commit)
    if system == "bzr" and commit:
        return _vcs.find_bazaar_remote(directory, commit)
    # A local Subversion repository is the server: it has no remote
    return None
