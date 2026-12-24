"""Tests of the installed python distributions."""

import json
import subprocess
from importlib import metadata
from pathlib import Path

import pytest

from ...requirements import install_requirements
from ...requirements._utils import requirements_txt
from ...requirements._utils.metadata import from_python
from ...requirements._utils.metadata.models import Distribution
from ...requirements._utils.parse import parse_requirements
from ...requirements._utils.urls import remove_credentials
from .utils import manager_requirements

_GIT = {"commit": "123", "remote": "https://host/repo.git"}
_ARCHIVE = {"url": "https://host/repo.tar.gz", "hashes": {}}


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
    assert "may not be possible" not in caplog.text


@pytest.mark.parametrize(
    "direct_url, requirement",
    [
        (
            {
                "url": "https://host/repo.git",
                "vcs_info": {"vcs": "git", "commit_id": "123"},
                "subdirectory": "sub",
            },
            "mypackage @ git+https://host/repo.git@123#subdirectory=sub",
        ),
        (
            {
                "url": "https://host/repo.tar.gz",
                "archive_info": {"hashes": {"sha256": "123"}},
                "subdirectory": "sub",
            },
            "mypackage @ https://host/repo.tar.gz#subdirectory=sub&sha256=123",
        ),
    ],
)
def test_subdirectory(direct_url, requirement, tmp_path):
    distribution = _distribution(tmp_path, direct_url)

    assert requirements_txt.manifest_requirements([distribution]) == [requirement]


def test_editable_git_clone_subdirectory(tmp_path):
    project = _git_clone(tmp_path, "https://host/repo.git") / "python" / "mypackage"
    project.mkdir(parents=True)

    distribution = _distribution(tmp_path, _editable(project))

    assert distribution.git.subdirectory == "python/mypackage"


@pytest.mark.parametrize(
    "direct_url",
    [
        {"url": "file:///dir/mypackage-1.0-py3-none-any.whl", "archive_info": {}},
        {"url": "file:///dir/mypackage", "dir_info": {}},
        {"url": "https://host/repo", "vcs_info": {"vcs": "hg", "commit_id": "123"}},
    ],
)
@pytest.mark.parametrize("installer", ["pip", "conda"])
def test_not_available_elsewhere(direct_url, installer, tmp_path, caplog):
    """Conda packages have the path in which they were built: no warning."""
    distribution = _distribution(tmp_path, direct_url, installer)

    assert distribution.git is None
    assert distribution.archive is None
    warned = "may not be possible to install it elsewhere" in caplog.text
    assert warned == (installer != "conda")
    assert distribution.local_source == warned


def test_incomplete_metadata(tmp_path, caplog):
    dist_info = tmp_path / "mypackage-1.0.dist-info"
    dist_info.mkdir()
    dist = metadata.PathDistribution(dist_info)

    assert from_python._distribution_from_metadata(dist) is None
    assert "Skip an installed distribution" in caplog.text


@pytest.mark.parametrize(
    "fields, warning",
    [
        ({"local_source": True}, "a local source"),
        ({"git": {"commit": "123"}}, "a local source"),
        (
            {"git": {**_GIT, "uncommitted_changes": True}},
            "a git repository with uncommitted changes",
        ),
        (
            {"git": {**_GIT, "credentials_removed": True}},
            "access to 'https://host/repo.git' may be needed",
        ),
        (
            {"archive": {**_ARCHIVE, "credentials_removed": True}},
            "access to 'https://host/repo.tar.gz' may be needed",
        ),
    ],
)
@pytest.mark.parametrize("files", [{}, {"requirements.txt": "mypackage==1.0"}])
def test_install_warnings(fields, warning, files, tmp_path, caplog):
    """The user sees the warnings before the confirmation of the installation, also
    when the files of the package manager are installed."""
    distribution = Distribution(name="mypackage", version="1.0", **fields)
    requirements = parse_requirements(
        manager_requirements("pip-venv", files=files, distributions=[distribution])
    )

    def refuse(_: str) -> None:
        raise InterruptedError

    with pytest.raises(InterruptedError):
        install_requirements(
            requirements, env_name="test", env_root=tmp_path, confirm=refuse
        )

    assert warning in caplog.text


def _editable(directory: Path) -> dict:
    return {"url": directory.as_uri(), "dir_info": {"editable": True}}


def _distribution(tmp_path: Path, direct_url: dict, installer: str = "pip"):
    """Installed distribution with a `direct_url.json` file (PEP 610)."""
    dist_info = tmp_path / "mypackage-1.0.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: mypackage\nVersion: 1.0\n"
    )
    (dist_info / "INSTALLER").write_text(installer)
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
