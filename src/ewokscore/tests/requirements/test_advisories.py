"""Package managers with a known security problem."""

import sys
import venv
from pathlib import Path
from typing import Optional

import pytest
from packaging.version import Version

from ...requirements import install_requirements
from ...requirements._commands import interpreter
from ...requirements._commands import pip
from ...requirements._conda import CondaManager
from ...requirements._pip_venv import PipVenvManager
from ...requirements._pixi import PixiManager
from ...requirements._poetry import PoetryManager
from ...requirements._utils import advisories
from ...requirements._utils import secure_pip
from ...requirements._utils.advisories import InsecureInstallerError
from ...requirements._utils.base_manager import BaseManager
from ...requirements._utils.parse import parse_requirements
from ...requirements.environment import Environment
from .utils import manager_requirements


def test_pip_releases():
    """The pip releases solve all known problems of pip."""
    for release in advisories.PIP_RELEASES:
        assert advisories.find_advisory("pip", release.version) is None


@pytest.mark.parametrize(
    "tool, version, vulnerable",
    [
        ("pip", "26.2.1", True),
        ("pip", "26.2.2", False),
        ("pixi", "0.82.0", True),
        ("uv", "0.1.0", False),
    ],
)
def test_find_advisory(tool: str, version: str, vulnerable: bool):
    assert (advisories.find_advisory(tool, version) is not None) is vulnerable


class _OldPixi(PixiManager):
    def version(self) -> str:
        return "0.82.0"


def test_insecure_version(caplog):
    manager = _OldPixi()
    with pytest.raises(InsecureInstallerError, match="allow_insecure"):
        manager.check_security()

    manager.allow_insecure = True
    manager.check_security()
    assert "trusts compromised certificates" in caplog.text


class _Mamba(CondaManager):
    """mamba with this configuration."""

    def __init__(self, tmp_path: Path, ssl_verify: str) -> None:
        script = tmp_path / "mamba.py"
        script.write_text(
            "import sys\n"
            "if 'info' in sys.argv: print('{}')\n"
            f"elif 'config' in sys.argv: print('ssl_verify:', {ssl_verify!r})\n"
        )
        super().__init__(sys.executable, str(script))


@pytest.mark.parametrize("certificate", advisories.COMPROMISED_CERTIFICATES)
def test_insecure_certificates(tmp_path, caplog, certificate: str):
    filename = tmp_path / "cacert.pem"
    manager = _Mamba(tmp_path, str(filename))

    filename.write_text("-----BEGIN CERTIFICATE-----\nsecure\n")
    manager.check_security()
    assert not caplog.text

    filename.write_text(f"-----BEGIN CERTIFICATE-----\n{certificate}\n")
    with pytest.raises(InsecureInstallerError, match="cacert.pem"):
        manager.check_security()

    manager.allow_insecure = True
    manager.check_security()
    assert "trusts compromised certificates" in caplog.text


def test_unknown_certificates(tmp_path, caplog):
    """The user knows when the certificates are not checked."""
    _Mamba(tmp_path, "<system>").check_security()

    assert "Cannot check whether conda trusts" in caplog.text


def test_unknown_poetry_interpreter(tmp_path, caplog):
    """An old poetry shows only the interpreter of the active environment."""
    script = tmp_path / "poetry.py"
    script.write_text(
        "import sys\n"
        "print('Poetry\\nVersion: 2.2.1\\n\\nVirtualenv\\nExecutable:', sys.executable)\n"
    )
    PoetryManager(sys.executable, str(script)).check_security()

    assert "Upgrade poetry" in caplog.text


def test_unavailable_manager(caplog):
    CondaManager("conda-does-not-exist").check_security()

    assert "Cannot check whether conda trusts" in caplog.text


@pytest.mark.parametrize("manager", [CondaManager("conda"), PoetryManager()])
def test_certificate_file(manager: BaseManager):
    """The file of the installed package managers is found."""
    if manager.version() is None:
        pytest.skip(f"{manager.NAME} is not installed")
    if manager.NAME == "poetry" and Version(manager.version()) < Version("2.3"):
        pytest.skip("this poetry does not report its python interpreter")

    filename = manager._certificate_file()

    assert "BEGIN CERTIFICATE" in filename.read_text(encoding="utf-8")


@pytest.fixture
def old_pip_environment(env_root) -> Environment:
    """Environment with an old pip that cannot install anything."""
    location = env_root / "environment"
    venv.create(location, with_pip=False)
    environment = Environment.at_location(location)
    code = "import sysconfig; print(sysconfig.get_path('purelib'))"
    module = Path(interpreter.run_code(environment.python, code), "pip.py")
    module.write_text(
        "import sys\n"
        "if '--version' not in sys.argv: sys.exit(1)\n"
        "print('pip 23.0.1 from somewhere')\n"
    )
    return environment


def test_pip_cannot_be_upgraded(old_pip_environment, caplog):
    """The python is too old for a secure pip or the upgrade fails."""
    with pytest.raises(InsecureInstallerError, match="pip 23.0.1"):
        secure_pip._secure(old_pip_environment, allow_insecure=False)

    secure_pip._secure(old_pip_environment, allow_insecure=True)
    assert "pip 23.0.1 trusts compromised certificates" in caplog.text


def test_clean_without_secure_pip(env_root):
    """The existing environment is not removed when the new environment cannot have
    a secure pip."""
    if sys.platform == "win32":
        pytest.skip("the fake python is a POSIX shell script")
    python = env_root / "python3.8"
    python.write_text(
        "#!/bin/sh\ncase $* in *--version*) echo pip 23.0.1 ;; *) echo 3.8.20 ;; esac\n"
    )
    python.chmod(0o755)
    location = env_root / "environment"
    venv.create(location, with_pip=False)

    with pytest.raises(InsecureInstallerError, match="Python 3.8.20"):
        install_requirements(
            parse_requirements(manager_requirements("pip-venv")),
            env_name=location.name,
            env_root=env_root,
            manager_name="pip-venv",
            manager_command=(str(python),),
            clean=True,
        )

    assert Environment.at_location(location).exists()


@pytest.mark.parametrize(
    "dependencies, python_version, expected",
    [
        ("[python, {pip: [six]}]", "3.8", "3.8"),
        ("[python, {pip: [six]}]", "3", None),
        ("[python, six]", "3.8", None),
    ],
)
def test_conda_uses_pip(
    dependencies: str, python_version: str, expected: Optional[str]
):
    """conda needs a secure pip only for the pip section."""
    files = {"environment.yml": f"dependencies: {dependencies}"}
    requirements = parse_requirements(manager_requirements("conda", files=files))

    actual = CondaManager("conda").pip_python_version(
        requirements, native=True, python_version=python_version
    )

    assert actual == expected


@pytest.mark.skipif(PipVenvManager().version() is None, reason="pip is not installed")
def test_pip_upgrade(env_root):
    """The pip that `venv` provides can be old."""
    environment = PipVenvManager().create_environment(env_root / "environment")
    if advisories.find_pip_release(environment.python_version()) is None:
        pytest.skip("no secure pip for this python")

    secure_pip.install(environment, ["six==1.17.0"])

    assert Version(pip.version(environment.python)) >= Version("26.2.2")
    assert environment.distribution_version("six") == "1.17.0"
