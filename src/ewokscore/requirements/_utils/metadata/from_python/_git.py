import subprocess
from pathlib import Path
from typing import FrozenSet
from typing import List
from typing import Optional

from ...urls import local_path
from ...urls import remove_credentials
from .. import models


def git_info_from_path(path: Path) -> Optional[models.GitInfo]:
    """
    Return GitInfo for a local path, or None if not a git repository.
    """
    try:
        commit = _git(["rev-parse", "HEAD"], path)
    except Exception:
        return None

    try:
        uncommitted_changes = bool(_git(["status", "--porcelain"], path))
    except Exception:
        uncommitted_changes = False

    try:
        subdirectory = _git(["rev-parse", "--show-prefix"], path).rstrip("/") or None
    except Exception:
        subdirectory = None

    remote_url = find_remote(path, commit)
    public_url = remove_credentials(remote_url) if remote_url else None

    return models.GitInfo(
        commit=commit,
        remote=public_url,
        subdirectory=subdirectory,
        uncommitted_changes=uncommitted_changes,
        credentials_removed=public_url != remote_url,
    )


def find_remote(
    path: Path, commit: str, visited: FrozenSet[Path] = frozenset()
) -> Optional[str]:
    """
    Return the URL of a remote that contains the given commit. A remote in a local
    directory is replaced by a remote of that repository.
    """
    try:
        root = Path(_git(["rev-parse", "--show-toplevel"], path))
        remotes = _git_lines(["remote"], path)
        branches = _git_lines(["branch", "-r", "--contains", commit], path)
    except Exception:
        return None

    visited = visited | {root}
    # The remote "origin" comes first
    for remote in sorted(remotes, key=lambda name: name != "origin"):
        if not any(branch.startswith(f"{remote}/") for branch in branches):
            continue
        url = _git(["remote", "get-url", remote], path)
        directory = local_path(url)
        if directory is None:
            return url
        directory = (root / directory).resolve()
        if directory not in visited:
            upstream = find_remote(directory, commit, visited)
            if upstream:
                return upstream

    return None


def _git(cmd: List[str], repo: Path) -> str:
    return subprocess.check_output(  # noqa: S603 - Internal git helper
        ["git"] + cmd, cwd=repo, stderr=subprocess.DEVNULL, text=True
    ).strip()


def _git_lines(cmd: List[str], repo: Path) -> List[str]:
    out = _git(cmd, repo)
    return [line.strip() for line in out.splitlines() if line.strip()]
