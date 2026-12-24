import os
import re
import subprocess
from pathlib import Path
from typing import Callable
from typing import Dict
from typing import FrozenSet
from typing import Optional
from typing import Tuple

from ...urls import local_path
from ...urls import remove_credentials
from .. import models


def vcs_info_from_path(path: Path) -> Optional[models.VcsInfo]:
    """
    Return VcsInfo for a local path, or None if not a Mercurial, Subversion or Bazaar
    repository.
    """
    for root in (path, *path.parents):
        if (root / ".git").exists():
            return None
        for system, get_state in _STATE_GETTERS.items():
            if (root / f".{system}").is_dir():
                try:
                    commit, remote, uncommitted_changes = get_state(path, root)
                except (OSError, subprocess.CalledProcessError):
                    return None
                return _vcs_info(
                    system, commit, remote, uncommitted_changes, path.relative_to(root)
                )
    return None


def find_mercurial_remote(
    root: Path, commit: str, visited: FrozenSet[Path] = frozenset()
) -> Optional[str]:
    """
    Return the URL of the remote when it contains the given commit. A remote in a local
    directory is replaced by the remote of that repository.
    """
    try:
        phase = _run(root, "hg", "log", "-r", commit, "-T", "{phase}")
        url = _run(root, "hg", "paths", "default")
    except (OSError, subprocess.CalledProcessError):
        return None

    # A commit that is not public was not pushed
    if phase != "public":
        return None
    directory = local_path(url)
    if directory is None:
        return url
    visited = visited | {root}
    if directory in visited:
        return None
    return find_mercurial_remote(directory, commit, visited)


def find_bazaar_remote(
    root: Path, commit: str, visited: FrozenSet[Path] = frozenset()
) -> Optional[str]:
    """
    Return the URL of the parent branch. A parent in a local directory is replaced by
    its own parent when it contains the given commit.
    """
    # Bazaar does not know which commits were pushed without access to the remote
    try:
        info = _run(root, "bzr", "info")
        revision = _run(root, "bzr", "revision-info", "-r", commit)
    except (OSError, subprocess.CalledProcessError):
        return None
    match = re.search(r"(?:checkout of branch|parent branch): (.+)", info)
    if match is None:
        return None

    url = match.group(1)
    directory = local_path(url)
    if directory is None:
        return url
    visited = visited | {root}
    if directory in visited:
        return None

    # Another branch can use the same number for another commit
    try:
        if _run(directory, "bzr", "revision-info", "-r", commit) != revision:
            return None
    except (OSError, subprocess.CalledProcessError):
        return None
    return find_bazaar_remote(directory, commit, visited)


_State = Tuple[str, Optional[str], bool]
"""Commit, remote repository and whether there are uncommitted changes."""


def _vcs_info(
    system: str,
    commit: str,
    remote: Optional[str],
    uncommitted_changes: bool,
    subdirectory: Path,
) -> models.VcsInfo:
    if remote and local_path(remote) is not None:
        remote = None
    public_url = remove_credentials(remote) if remote else None
    return models.VcsInfo(
        system=system,
        commit=commit,
        remote=public_url,
        subdirectory=subdirectory.as_posix() if subdirectory.parts else None,
        uncommitted_changes=uncommitted_changes,
        credentials_removed=public_url != remote,
    )


def _mercurial_state(path: Path, root: Path) -> _State:
    commit = _run(path, "hg", "log", "-r", ".", "-T", "{node}")
    return (
        commit,
        find_mercurial_remote(root, commit),
        bool(_run(path, "hg", "status", "--quiet")),
    )


def _subversion_state(path: Path, root: Path) -> _State:
    # For example "4168" or "4123:4168M" when the files have different revisions
    revision = re.findall(r"\d+", _run(path, "svnversion"))[-1]
    remote = _run(root, "svn", "info", "--show-item", "url")
    return revision, remote, bool(_run(path, "svn", "status", "--quiet"))


def _bazaar_state(path: Path, root: Path) -> _State:
    revision = _run(path, "bzr", "revno", "--tree")
    changes = _run(path, "bzr", "status", "--short", "--versioned")
    return revision, find_bazaar_remote(root, revision), bool(changes)


_STATE_GETTERS: Dict[str, Callable[[Path, Path], _State]] = {
    "hg": _mercurial_state,
    "svn": _subversion_state,
    "bzr": _bazaar_state,
}


def _run(cwd: Path, *command: str) -> str:
    return subprocess.check_output(  # noqa: S603 - Internal helper
        command,
        cwd=cwd,
        stderr=subprocess.DEVNULL,
        text=True,
        # The output does not depend on the configuration and language of the user
        env={**os.environ, "HGPLAIN": "1", "LANGUAGE": "en"},
    ).strip()
