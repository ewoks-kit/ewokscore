"""Tests of the installed python distributions."""

import json
import subprocess
from importlib import metadata
from pathlib import Path
from typing import Optional

import pytest

from ...requirements import install_requirements
from ...requirements._utils.metadata import from_python
from ...requirements._utils.parse import parse_requirements
from ...requirements._utils.urls import remove_credentials
from .utils import manager_requirements


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://host/repo.git", "https://host/repo.git"),
        ("https://user:p@ss@host/repo.git", "https://host/repo.git"),
        ("git+https://token@host/repo.git@123", "git+https://host/repo.git@123"),
        ("ssh://git@host:2222/repo.git", "ssh://git@host:2222/repo.git"),
        ("ssh://user:secret@host/repo.git", "ssh://user@host/repo.git"),
        ("git@host:group/repo.git", "git@host:group/repo.git"),
        ("file:///dir/a@b", "file:///dir/a@b"),
    ],
)
def test_remove_credentials(url, expected):
    text = "six==1.17.0\nmypackage @ {}\n"
    assert remove_credentials(text.format(url)) == text.format(expected)


@pytest.mark.parametrize("credentials", ["", "user:secret@"])
def test_editable_git_clone(credentials, tmp_path, caplog):
    """The path can have special characters. The credentials of the remote are not
    saved, which is logged as a warning."""
    clone = _git_clone(tmp_path, f"https://{credentials}host/repo.git")

    distribution = _distribution(tmp_path, _editable(clone))

    assert distribution.git.remote == "https://host/repo.git"
    assert distribution.git.credentials_removed == bool(credentials)
    warned = "The credentials in the URL of mypackage are not saved" in caplog.text
    assert warned == bool(credentials)
    assert "secret" not in caplog.text


@pytest.mark.parametrize(
    "info", [{"vcs_info": {"vcs": "git", "commit_id": "123"}}, {"archive_info": {}}]
)
@pytest.mark.parametrize("files", [{}, {"requirements.txt": "mypackage==1.0"}])
def test_install_warnings(info, files, tmp_path, caplog):
    """The user sees the warnings before the confirmation of the installation, also
    when the files of the package manager are installed."""
    direct_url = {"url": "https://user:secret@host/mypackage", **info}
    distribution = _distribution(tmp_path, direct_url)
    requirements = parse_requirements(
        manager_requirements("pip-venv", files=files, distributions=[distribution])
    )
    caplog.clear()

    def refuse(_: str) -> None:
        raise InterruptedError

    with pytest.raises(InterruptedError):
        install_requirements(
            requirements, env_name="test", env_root=tmp_path, confirm=refuse
        )

    assert "access to 'https://host/mypackage' may be needed" in caplog.text


def _editable(directory: Path) -> dict:
    return {"url": directory.as_uri(), "dir_info": {"editable": True}}


def _distribution(tmp_path: Path, direct_url: Optional[dict] = None):
    """Installed distribution with a `direct_url.json` file (PEP 610)."""
    dist_info = tmp_path / "mypackage-1.0.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: mypackage\nVersion: 1.0\n"
    )
    if direct_url:
        (dist_info / "direct_url.json").write_text(json.dumps(direct_url))
    return from_python._distribution_from_metadata(metadata.PathDistribution(dist_info))


def _git_clone(tmp_path: Path, remote: str) -> Path:
    """Git repository with a commit that is also in its remote."""
    clone = tmp_path / "a clone"
    clone.mkdir()
    author = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
    for arguments in (
        ["init", "--quiet"],
        [*author, "commit", "--quiet", "--allow-empty", "--message", "test"],
        ["remote", "add", "origin", remote],
        ["update-ref", "refs/remotes/origin/main", "HEAD"],
    ):
        subprocess.check_call(  # noqa: S603 - Fixed arguments
            ["git", *arguments],  # noqa: S607
            cwd=clone,
        )
    return clone
