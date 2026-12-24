import json
import logging
import platform
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Any
from typing import Dict
from typing import Optional
from urllib.parse import urlparse
from urllib.request import url2pathname

from ...urls import remove_credentials
from .. import models
from . import _git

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
    return dict(
        system=_system_metadata(),
        python={**_python_metadata(), "distributions": distributions},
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
        vcs_info = direct_url["vcs_info"]
        if vcs_info.get("vcs") == "git":
            commit_id = vcs_info.get("commit_id")
            if commit_id:
                git_info = models.GitInfo(
                    commit=commit_id,
                    remote=url,
                    subdirectory=subdirectory,
                    uncommitted_changes=False,
                    credentials_removed=credentials_removed,
                )
                has_info = True

    if not has_info and "dir_info" in direct_url:
        if url.startswith("file://") or "://" not in url:
            path = _path_from_url(url)
            if path.exists():
                git_info = _git.git_info_from_path(path)
                has_info = git_info is not None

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

    source = git_info or archive_info
    if source and source.credentials_removed:
        logger.warning(
            "The credentials in the URL of %s are not saved: access to '%s' may be "
            "needed to install it",
            name,
            git_info.remote if git_info else url,
        )

    can_install_elsewhere = archive_info or (git_info and git_info.remote)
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
        archive=archive_info,
        installer=installer,
        local_source=local_source,
    )


def _path_from_url(url: str) -> Path:
    if url.startswith("file://"):
        return Path(url2pathname(urlparse(url).path))
    return Path(url)
