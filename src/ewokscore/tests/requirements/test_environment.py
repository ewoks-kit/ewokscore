"""Tests of the python environment layouts."""

import sys
from pathlib import Path

import pytest

from ...requirements import find_environment
from ...requirements import install_requirements
from ...requirements._pixi import PixiManager
from ...requirements._pixi import _python
from ...requirements._utils.files import write_files
from ...requirements._utils.parse import parse_requirements
from .utils import DISTRIBUTIONS
from .utils import PYTHON_VERSION
from .utils import manager_requirements

_INTERPRETERS = [
    ("linux", Path("bin", "python")),
    ("win32", Path("Scripts", "python.exe")),
    ("win32", Path("python.exe")),
]
"""Interpreter locations inside an environment prefix, per platform."""


@pytest.mark.parametrize("subdir", ["", ".venv"])
@pytest.mark.parametrize("platform, relative", _INTERPRETERS)
def test_environment_layout(platform, relative, subdir, monkeypatch, tmp_path):
    """Every interpreter location is found in every environment layout."""
    monkeypatch.setattr(sys, "platform", platform)
    prefix = tmp_path / subdir if subdir else tmp_path
    python = prefix / relative
    python.parent.mkdir(parents=True, exist_ok=True)
    python.touch()

    environment = find_environment(tmp_path)

    assert environment.location == tmp_path
    assert environment.prefix == prefix
    assert environment.python == python


def test_no_environment(tmp_path):
    with pytest.raises(ValueError, match="No python environment found"):
        find_environment(tmp_path)


@pytest.mark.parametrize(
    "names, expected",
    [
        (["default"], "default"),
        (["test"], "test"),
        (["default", "test"], "default"),
        (["test", "docs"], None),
    ],
)
@pytest.mark.skipif(PixiManager().version() is None, reason="pixi is not installed")
def test_pixi_environments(names, expected, tmp_path, caplog):
    """A pixi workspace provides its only environment, or its default environment
    with a warning when it has several. Pixi gives the environments of the
    workspace.
    """
    features = "".join(f"[feature.{name}.dependencies]\n" for name in ("test", "docs"))
    write_files(
        tmp_path,
        {
            "pixi.toml": f"""[workspace]
name = "workspace"
channels = ["conda-forge"]
platforms = ["linux-64", "osx-arm64", "win-64"]

{features}
[environments]
test = ["test"]
docs = ["docs"]
"""
        },
    )
    envs = tmp_path / ".pixi" / "envs"
    for name in names:
        python = _python(envs / name)
        python.parent.mkdir(parents=True, exist_ok=True)
        python.touch()

    if expected is None:
        with pytest.raises(ValueError, match="Several pixi environments"):
            find_environment(tmp_path)
    else:
        assert find_environment(tmp_path).prefix == envs / expected
        assert ("Several pixi environments" in caplog.text) == (len(names) > 1)


def test_pixi_environment_without_pixi(tmp_path):
    """The environment in the workspace is found when pixi is not available."""
    write_files(tmp_path, {"pixi.toml": ""})
    python = _python(tmp_path / ".pixi" / "envs" / "default")
    python.parent.mkdir(parents=True)
    python.touch()

    environment = PixiManager("pixi-does-not-exist").find_environment(tmp_path)

    assert environment.python == python


def _install_clean(env_root: Path) -> None:
    requirements = parse_requirements(
        manager_requirements(
            "pip-venv", distributions=DISTRIBUTIONS, python_version=PYTHON_VERSION
        )
    )
    environment = install_requirements(
        requirements,
        env_name="environment",
        env_root=env_root,
        manager_name="pip-venv",
        clean=True,
    )
    assert environment.exists()


def test_clean_several_pixi_environments(tmp_path):
    """A pixi workspace is removed, also when no environment is the default one."""
    location = tmp_path / "environment"
    for name in ("test", "docs"):
        prefix = location / ".pixi" / "envs" / name
        for _, relative in _INTERPRETERS:
            python = prefix / relative
            python.parent.mkdir(parents=True, exist_ok=True)
            python.touch()

    _install_clean(tmp_path)

    assert not (location / ".pixi").exists()


def test_clean_without_environment(tmp_path, caplog):
    """A directory without a python environment is not removed."""
    marker = tmp_path / "environment" / "marker"
    marker.parent.mkdir()
    marker.touch()

    _install_clean(tmp_path)

    assert marker.exists()
    assert "is not removed" in caplog.text
