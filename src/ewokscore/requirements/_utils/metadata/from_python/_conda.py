import json
import re
from pathlib import Path
from typing import Dict
from typing import Tuple

from packaging.utils import canonicalize_name

from ...urls import local_path
from ...urls import remove_credentials
from .. import models

_CHANNEL_TOKEN = re.compile(r"(https?://[^/]+)/t/[^/]+/")
_METADATA_FILES = ("METADATA", "PKG-INFO")
_METADATA_SUFFIXES = (".dist-info", ".egg-info")


def conda_packages(prefix: Path) -> Dict[Tuple[str, str], models.ArchiveInfo]:
    """
    Return the conda package of each python distribution (normalized name and version)
    in a conda environment.
    """
    packages = {}
    for filename in (prefix / "conda-meta").glob("*.json"):
        package = json.loads(filename.read_text(encoding="utf-8"))
        url = package.get("url")
        if not url or local_path(url) is not None:
            continue

        public_url = _CHANNEL_TOKEN.sub(r"\1/", remove_credentials(url))
        hashes = {name: package[name] for name in ("sha256", "md5") if name in package}
        info = models.ArchiveInfo(
            url=public_url, hashes=hashes, credentials_removed=public_url != url
        )

        for path in map(Path, package.get("files", [])):
            directory = path.parent
            if path.name in _METADATA_FILES and directory.suffix in _METADATA_SUFFIXES:
                # For example "backports_zstd-1.8.0.dist-info"
                name, _, version = directory.stem.partition("-")
                version, _, _ = version.partition("-")
                packages[canonicalize_name(name), version] = info
    return packages
