"""Tests of the installed python distributions."""

import json
import re
import shutil
import subprocess
from importlib import metadata
from pathlib import Path

import pytest

from ...requirements import install_requirements
from ...requirements._utils import requirements_txt
from ...requirements._utils.metadata import from_python
from ...requirements._utils.metadata.from_python._conda import conda_packages
from ...requirements._utils.metadata.from_python._vcs import vcs_info_from_path
from ...requirements._utils.metadata.models import Distribution
from ...requirements._utils.parse import parse_requirements
from ...requirements._utils.urls import remove_credentials
from .utils import manager_requirements

_GIT = {"commit": "123", "remote": "https://host/repo.git"}
_HASH = "2eab89020da0833dc0d989ba3acd9bcfd15949c8"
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
        (
            # Pip saves the revision number of the local clone as the commit
            {
                "url": "https://host/repo",
                "vcs_info": {
                    "vcs": "hg",
                    "commit_id": "0",
                    "requested_revision": _HASH,
                },
                "subdirectory": "sub",
            },
            f"mypackage @ hg+https://host/repo@{_HASH}#subdirectory=sub",
        ),
        (
            {
                "url": "svn+ssh://user@host/repo/trunk",
                "vcs_info": {"vcs": "svn", "commit_id": "12"},
            },
            "mypackage @ svn+ssh://user@host/repo/trunk@12",
        ),
        (
            {
                "url": "https://host/repo",
                "vcs_info": {"vcs": "bzr", "commit_id": "1.2.3"},
            },
            "mypackage @ bzr+https://host/repo@1.2.3",
        ),
    ],
)
def test_direct_url(direct_url, requirement, tmp_path):
    """The requirement describes the same source as the installed distribution."""
    distribution = _distribution(tmp_path, direct_url)

    assert not distribution.local_source
    assert requirements_txt.manifest_requirements([distribution]) == [requirement]

    parsed = requirements_txt.distribution_from_requirement(requirement)
    assert requirements_txt.manifest_requirements([parsed]) == [requirement]


@pytest.mark.parametrize("system", ["hg", "svn", "bzr"])
def test_editable_clone(system, tmp_path):
    """Editable install from a repository of a version control system other than
    git."""
    clone = _VCS_CLONES[system](tmp_path)
    package = clone / "sub"

    info = vcs_info_from_path(package)

    assert info.system == system
    assert re.fullmatch("[0-9a-f]{40}" if system == "hg" else "1", info.commit)
    assert info.remote is None, "the remote is a local directory"
    assert info.subdirectory == "sub"
    assert not info.uncommitted_changes

    (package / "file.txt").write_text("changed")
    assert vcs_info_from_path(package).uncommitted_changes

    distribution = _distribution(tmp_path, _editable(package))
    assert distribution.vcs.system == system
    assert distribution.local_source


@pytest.mark.parametrize("pushed", [True, False])
@pytest.mark.parametrize("editable", [True, False])
@pytest.mark.parametrize("system", ["git", "hg", "bzr"])
def test_local_repository(system, editable, pushed, tmp_path):
    """The remote of a local repository is saved when it has the commit: the local
    repository is not available elsewhere."""
    if system == "git":
        repository = _git_clone(tmp_path, "https://host/repo")
        _run(tmp_path, "git", "clone", "--quiet", str(repository), "clone")
        if not pushed:
            _run(repository, "git", "update-ref", "-d", "refs/remotes/origin/main")
        commit = _output(repository, "git", "rev-parse", "HEAD")
    elif system == "bzr":
        _ = _bazaar_clone(tmp_path)
        repository = tmp_path / "remote"
        if pushed:
            _run(repository, "bzr", "config", "parent_location=https://host/repo")
        commit = "1"
    else:
        _ = _mercurial_clone(tmp_path)
        repository = tmp_path / "remote"
        (repository / ".hg" / "hgrc").write_text("[paths]\ndefault = https://host/repo")
        phase = "--public" if pushed else "--draft"
        _run(repository, "hg", "phase", "--force", phase, ".")
        commit = _output(repository, "hg", "log", "-r", ".", "-T", "{node}")

    if editable:
        direct_url = _editable(tmp_path / "clone")
    else:
        vcs_info = {"vcs": system, "commit_id": commit, "requested_revision": commit}
        direct_url = {"url": repository.as_uri(), "vcs_info": vcs_info}
    distribution = _distribution(tmp_path, direct_url)

    info = distribution.git or distribution.vcs
    assert info.commit == commit
    assert info.remote == ("https://host/repo" if pushed else None)
    assert distribution.local_source != pushed


def test_editable_bazaar_clone_other_commit(tmp_path):
    """The number of a commit can be the number of another commit in the parent."""
    clone = _bazaar_clone(tmp_path)
    remote = tmp_path / "remote"
    _run(remote, "bzr", "config", "parent_location=https://host/repo")
    _run(clone, "bzr", "whoami", "--branch", "test <test@example.com>")
    for branch in (remote, clone):
        (branch / "sub" / "file.txt").write_text(branch.name)
        _run(branch, "bzr", "commit", "--quiet", "--message", "test")

    info = vcs_info_from_path(clone)

    assert info.commit == "2"
    assert info.remote is None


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
        {"url": "file:///dir/repo", "vcs_info": {"vcs": "git", "commit_id": "123"}},
        {"url": "https://host/repo", "vcs_info": {"vcs": "new", "commit_id": "123"}},
    ],
)
@pytest.mark.parametrize("installer", ["pip", "conda"])
def test_not_available_elsewhere(direct_url, installer, tmp_path, caplog):
    """Conda packages have the path in which they were built: no warning."""
    distribution = _distribution(tmp_path, direct_url, installer)

    assert distribution.git is None or distribution.git.remote is None
    assert distribution.vcs is None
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
            "a repository with uncommitted changes",
        ),
        (
            {"vcs": {**_GIT, "system": "hg", "uncommitted_changes": True}},
            "a repository with uncommitted changes",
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

    with pytest.raises(InterruptedError):
        install_requirements(
            requirements, env_name="test", env_root=tmp_path, confirm=_refuse
        )

    assert warning in caplog.text


def test_conda_packages(tmp_path):
    """The name of a conda package can differ from the name of its distribution."""
    record = {
        "name": "msgpack-python",
        "url": "https://host/t/token/channel/linux-64/msgpack-python-1.1.2-py312_0.conda",
        "sha256": "123",
        "files": [
            "bin/python",
            "lib/python3.12/site-packages/msgpack-1.1.2.dist-info/METADATA",
        ],
    }
    local = {
        "name": "local",
        "url": "file:///dir/linux-64/local-1.0-0.conda",
        "files": ["lib/python3.12/site-packages/local-1.0.dist-info/METADATA"],
    }
    (tmp_path / "conda-meta").mkdir()
    for package in (record, local):
        filename = tmp_path / "conda-meta" / f"{package['name']}.json"
        filename.write_text(json.dumps(package))

    packages = conda_packages(tmp_path)

    assert list(packages) == [("msgpack", "1.1.2")]
    info = packages["msgpack", "1.1.2"]
    url = "https://host/channel/linux-64/msgpack-python-1.1.2-py312_0.conda"
    assert info.url == url
    assert info.hashes == {"sha256": "123"}
    assert info.credentials_removed


def test_install_warnings_other_configuration(tmp_path, caplog):
    """The workflow comes from a computer with another platform and package index."""
    distribution = Distribution(name="mypackage", version="1.0")
    metadata = manager_requirements("pip-venv", distributions=[distribution])
    metadata["system"].update(system="Other", machine="ARM64")
    metadata["python"]["package_indexes"] = ["https://host/simple"]

    with pytest.raises(InterruptedError):
        install_requirements(
            parse_requirements(metadata),
            env_name="test",
            env_root=tmp_path,
            confirm=_refuse,
        )

    assert "were generated on Other aarch64" in caplog.text
    assert "The package index 'https://host/simple'" in caplog.text


def _refuse(_: str) -> None:
    raise InterruptedError


@pytest.mark.parametrize("system", ["hg", "svn", "bzr"])
def test_unsupported_vcs(manager_case, system, tmp_path):
    """The user knows before the confirmation of the installation that the package
    manager does not support the version control system."""
    distribution = Distribution(
        name="mypackage", version="1.0", vcs={**_GIT, "system": system}
    )
    requirements = parse_requirements(
        manager_requirements(manager_case.NAME, files={}, distributions=[distribution])
    )

    if manager_case.NAME in ("pip-venv", "conda"):
        expectation = pytest.raises(InterruptedError)
    else:
        expectation = pytest.raises(RuntimeError, match=rf"mypackage \({system}\)")
    with expectation:
        install_requirements(
            requirements,
            env_name="test",
            env_root=tmp_path,
            manager_name=manager_case.NAME,
            confirm=_refuse,
        )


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
        _run(clone, "git", *arguments)
    return clone


def _mercurial_clone(tmp_path: Path) -> Path:
    remote = _source(tmp_path / "remote")
    _run(remote, "hg", "init")
    _run(remote, "hg", "add", "--quiet")
    _run(remote, "hg", "commit", "--user", "test", "--message", "test")
    _run(tmp_path, "hg", "clone", "--quiet", "remote", "clone")
    return tmp_path / "clone"


def _subversion_clone(tmp_path: Path) -> Path:
    source = _source(tmp_path / "source")
    _run(tmp_path, "svnadmin", "create", "remote")
    url = (tmp_path / "remote").as_uri()
    _run(tmp_path, "svn", "import", "--quiet", "--message", "test", str(source), url)
    _run(tmp_path, "svn", "checkout", "--quiet", url, "clone")
    return tmp_path / "clone"


def _bazaar_clone(tmp_path: Path) -> Path:
    remote = _source(tmp_path / "remote")
    _run(remote, "bzr", "init", "--quiet")
    _run(remote, "bzr", "whoami", "--branch", "test <test@example.com>")
    _run(remote, "bzr", "add", "--quiet")
    _run(remote, "bzr", "commit", "--quiet", "--message", "test")
    _run(tmp_path, "bzr", "branch", "--quiet", "remote", "clone")
    return tmp_path / "clone"


_VCS_CLONES = {
    "hg": _mercurial_clone,
    "svn": _subversion_clone,
    "bzr": _bazaar_clone,
}


def _source(directory: Path) -> Path:
    """Directory with a file in a subdirectory."""
    (directory / "sub").mkdir(parents=True)
    (directory / "sub" / "file.txt").write_text("test")
    return directory


def _output(cwd: Path, *command: str) -> str:
    return subprocess.check_output(  # noqa: S603 - Fixed arguments
        command, cwd=cwd, text=True
    ).strip()


def _run(cwd: Path, *command: str) -> None:
    if shutil.which(command[0]) is None:
        pytest.skip(f"{command[0]} is not installed")
    subprocess.check_call(command, cwd=cwd)  # noqa: S603 - Fixed arguments
