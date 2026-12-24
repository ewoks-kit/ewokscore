"""Tests that apply to all package managers."""

import sys
from pathlib import Path
from typing import Iterator
from typing import Set

import pytest

from ...graph import load_graph
from ...requirements import _clear_caches
from ...requirements import add_requirements
from ...requirements import generate_requirements
from ...requirements import install_requirements
from ...requirements._commands import interpreter
from ...requirements._utils import base_manager
from ...requirements._utils import detect
from ...requirements._utils._supported import get_supported_managers
from ...requirements._utils.detect import get_in_place_installer
from ...requirements._utils.detect import get_manager
from ...requirements._utils.files import write_files
from ...requirements._utils.metadata import models
from ...requirements._utils.parse import parse_requirements
from ...requirements.environment import EWOKS_ENVIRONMENTS_ROOT
from ...requirements.environment import Environment
from .managers import ManagerCase
from .utils import DISTRIBUTIONS
from .utils import PYTHON_MINOR_VERSION
from .utils import PYTHON_VERSION
from .utils import assert_installed
from .utils import assert_not_installed
from .utils import current_metadata
from .utils import manager_requirements


def test_available(manager):
    version = manager.version()
    assert version
    assert version[0].isdigit()


def test_not_available(manager_case, monkeypatch):
    monkeypatch.setattr(manager_case.MANAGER_CLS, "version", lambda self: None)
    with pytest.raises(ValueError, match="not available"):
        get_manager(manager_name=manager_case.NAME)


def test_select_manager(manager_case):
    manager = get_manager(
        manager_name=manager_case.NAME, manager_command=manager_case.command()
    )
    assert isinstance(manager, manager_case.MANAGER_CLS)


_VENV = {"env/pyvenv.cfg": "home = /usr/bin\n"}
_UV_VENV = {"env/pyvenv.cfg": "home = /usr/bin\nuv = 0.9.0\n"}
_CONDA = {"env/conda-meta/history": ""}
_PIXI = {"env/conda-meta/history": "", "env/conda-meta/pixi": "{}"}
_LOCK_FILES = {"uv.lock": "", "poetry.lock": ""}


@pytest.mark.parametrize(
    "files, expected",
    [
        pytest.param(_VENV, set(), id="venv"),
        pytest.param(_UV_VENV, {"uv"}, id="uv"),
        pytest.param(_CONDA, {"conda"}, id="conda"),
        pytest.param(_PIXI, {"pixi"}, id="pixi"),
        pytest.param({**_CONDA, **_LOCK_FILES}, {"conda"}, id="conda-in-project"),
        pytest.param({**_PIXI, **_LOCK_FILES}, {"pixi"}, id="pixi-in-project"),
    ],
)
def test_is_active(files, expected, monkeypatch, tmp_path):
    """Only the package manager of the running python is active, also when other
    environments are activated. This does not depend on the priorities."""
    write_files(tmp_path, files)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "env"))
    for name in _ACTIVATION_VARIABLES:
        monkeypatch.setenv(name, str(tmp_path / "other"))

    assert _active_managers() == expected


@pytest.mark.parametrize(
    "variable, expected", [("UV", {"uv"}), ("POETRY_ACTIVE", {"poetry"})]
)
def test_is_active_run(variable, expected, monkeypatch, tmp_path):
    """`uv run` and `poetry shell` activate the environment of the running python."""
    write_files(tmp_path, _VENV)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "env"))
    for name in _ACTIVATION_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(variable, "1")
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "env"))

    assert _active_managers() == expected


_ACTIVATION_VARIABLES = (
    "CONDA_PREFIX",
    "PIXI_ENVIRONMENT_NAME",
    "PIXI_PROJECT_ROOT",
    "POETRY_ACTIVE",
    "UV",
    "VIRTUAL_ENV",
)


def _active_managers() -> Set[str]:
    return {
        name
        for name, manager_cls in get_supported_managers().items()
        if manager_cls().is_active()
    }


def test_detect_manager(manager_case, uncached_distribution_count, monkeypatch):
    """The package manager that installed the distributions is detected when no
    package manager is active."""
    for manager_cls in get_supported_managers().values():
        monkeypatch.setattr(manager_cls, "is_active", lambda self: False)
    distributions = [
        dist.model_copy(update={"installer": manager_case.INSTALLER})
        for dist in DISTRIBUTIONS
    ]
    monkeypatch.setattr(
        detect,
        "current_requirements",
        lambda: current_metadata(distributions, PYTHON_VERSION),
    )

    manager = get_manager()

    assert isinstance(manager, manager_case.MANAGER_CLS)


@pytest.fixture
def uncached_distribution_count() -> Iterator[None]:
    """The distributions of the current python environment are counted once."""
    detect._manager_distribution_count.cache_clear()
    yield
    detect._manager_distribution_count.cache_clear()


def test_gather_requirements(manager, manager_case, monkeypatch):
    """Requirements are gathered from the current python environment."""
    metadata = current_metadata(DISTRIBUTIONS, PYTHON_VERSION)
    monkeypatch.setattr(base_manager, "current_requirements", lambda: metadata)

    requirements = manager.gather_requirements()

    assert isinstance(requirements, manager_case.MANAGER_CLS.REQUIREMENTS_MODEL)
    assert requirements.manager.name == manager_case.NAME
    assert requirements.manager.version
    assert requirements.python.version == PYTHON_VERSION
    assert requirements.python.distributions == DISTRIBUTIONS
    assert isinstance(requirements.manager.files, dict)


@pytest.mark.parametrize(
    "bootstrap, expected",
    [
        (None, dict()),
        (
            {"ewoks": "7.0.0", "ewoksorange": "6.0.0"},
            {"ewoks": "7.0.0", "ewoksorange": "6.0.0"},
        ),
    ],
)
def test_add_requirements_bootstrap(bootstrap, expected, monkeypatch):
    """The bootstrap distributions are recorded only when given."""
    metadata = current_metadata(DISTRIBUTIONS, PYTHON_VERSION)
    monkeypatch.setattr(base_manager, "current_requirements", lambda: metadata)
    graph = load_graph({"graph": {"id": "test"}})

    assert add_requirements(graph, manager_name="pip-venv", bootstrap=bootstrap) == (
        "pip-venv"
    )

    assert graph.graph.graph["requirements"]["python"]["bootstrap"] == expected


def test_generate_requirements(monkeypatch):
    """The requirements that `add_requirements` adds to a workflow."""
    metadata = current_metadata(DISTRIBUTIONS, PYTHON_VERSION)
    monkeypatch.setattr(base_manager, "current_requirements", lambda: metadata)
    bootstrap = {"ewoks": "7.0.0"}
    graph = load_graph({"graph": {"id": "test"}})

    requirements = generate_requirements(manager_name="pip-venv", bootstrap=bootstrap)
    add_requirements(graph, manager_name="pip-venv", bootstrap=bootstrap)

    assert requirements == graph.graph.graph["requirements"]
    assert requirements["manager"]["name"] == "pip-venv"


def test_generate_requirements_cached(monkeypatch):
    metadata = current_metadata(DISTRIBUTIONS, PYTHON_VERSION)
    monkeypatch.setattr(base_manager, "current_requirements", lambda: metadata)
    calls = []
    gather_requirements = base_manager.BaseManager.gather_requirements

    def counted(self):
        calls.append(self.NAME)
        return gather_requirements(self)

    monkeypatch.setattr(base_manager.BaseManager, "gather_requirements", counted)

    first = generate_requirements(manager_name="pip-venv", bootstrap={"ewoks": "7"})
    second = generate_requirements(manager_name="pip-venv")

    assert calls == ["pip-venv"]
    # The bootstrap of one caller is not cached for the next one
    assert second["python"]["bootstrap"] == dict()
    first["python"].pop("bootstrap")
    second["python"].pop("bootstrap")
    assert first == second

    _clear_caches()
    generate_requirements(manager_name="pip-venv")
    assert calls == ["pip-venv", "pip-venv"]


def test_create_environment(manager_case, environment):
    if manager_case.CREATES_ENVIRONMENT:
        assert environment.exists()
        if manager_case.CHANNEL_PYTHON:
            assert environment.python_version().startswith(f"{PYTHON_MINOR_VERSION}.")
        else:
            assert environment.python_version() == PYTHON_VERSION
        assert Environment.from_location(environment.location) == environment
        assert_not_installed(environment, DISTRIBUTIONS)
    else:
        # The environment is created when the requirements are installed
        assert not environment.exists()


def test_install_native(manager, manager_case, environment):
    """Install with the files generated by the package manager itself."""
    requirements = _requirements(manager_case, native=True)
    assert manager.is_native(requirements, environment)

    manager.install_files(requirements, environment)

    assert_installed(environment, DISTRIBUTIONS)


def test_install_distributions(manager, manager_case, environment):
    """Without files, the python distributions are installed."""
    requirements = _requirements(manager_case, native=False)
    assert not manager.is_native(requirements, environment)

    manager.install_distributions(requirements, environment)

    assert_installed(environment, DISTRIBUTIONS)


def test_install_distributions_other_python(manager, manager_case, environment):
    """The distributions are installed for the python of the environment, also when
    the requirements have another python version."""
    if not environment.exists():
        pytest.skip(f"{manager_case.NAME} creates the environment when it installs")
    requirements = parse_requirements(
        manager_requirements(
            manager_case.NAME,
            distributions=DISTRIBUTIONS,
            python_version=f"{PYTHON_MINOR_VERSION}.999",
        )
    )

    manager.install_distributions(requirements, environment)

    assert_installed(environment, DISTRIBUTIONS)


def test_install_nothing(manager, manager_case, tmp_path):
    """Nothing is installed so the environment is not needed."""
    requirements = parse_requirements(manager_requirements(manager_case.NAME))
    environment = Environment.at_location(tmp_path)

    with pytest.raises(ValueError, match="No distributions provided to install"):
        manager.install_distributions(requirements, environment)


def test_install_files_failure(fast_manager_case, env_root, monkeypatch):
    """The python distributions are installed when the files of the package manager
    cannot be installed. Both installations are confirmed."""
    requirements = _requirements(fast_manager_case, native=True)

    def install_files(self, requirements, environment) -> None:
        raise RuntimeError("cannot install the files")

    monkeypatch.setattr(fast_manager_case.MANAGER_CLS, "install_files", install_files)
    confirmations = []

    environment = install_requirements(
        requirements,
        env_name="environment",
        env_root=env_root,
        manager_name=fast_manager_case.NAME,
        manager_command=fast_manager_case.command(),
        confirm=confirmations.append,
    )

    assert_installed(environment, DISTRIBUTIONS)
    assert len(confirmations) == 2
    assert "Manager:" in confirmations[0]
    assert "Distributions:" in confirmations[1]
    assert "package manager failed" in confirmations[1]


def test_install_existing_environment(manager_case, env_root):
    """An existing environment is installed in, not created again."""
    requirements = _requirements(manager_case, native=False)
    options = {
        "env_name": "environment",
        "env_root": env_root,
        "manager_name": manager_case.NAME,
        "manager_command": manager_case.command(),
    }
    environment = install_requirements(requirements, **options)
    marker = environment.location / "marker.txt"
    marker.touch()

    environment = install_requirements(requirements, **options)

    assert marker.exists()
    assert_installed(environment, DISTRIBUTIONS)


@pytest.mark.parametrize(
    "variable,value",
    [
        ("PIP_USER", "1"),
        ("PIP_CONFIG_FILE", "[global]\ntarget = {tmp_path}/target\n"),
        ("PIP_CONFIG_FILE", "[install]\nprefix = {tmp_path}/prefix\n"),
    ],
    ids=["user", "target", "prefix"],
)
def test_install_with_pip_location_config(
    manager_case, env_root, tmp_path, monkeypatch, variable, value
):
    """The distributions are installed in the environment, also when the pip
    configuration says to install elsewhere."""
    if variable == "PIP_CONFIG_FILE":
        config_file = tmp_path / "pip.conf"
        config_file.write_text(value.format(tmp_path=tmp_path))
        value = str(config_file)
    monkeypatch.setenv(variable, value)
    requirements = _requirements(manager_case, native=False)

    environment = install_requirements(
        requirements,
        env_name="environment",
        env_root=env_root,
        manager_name=manager_case.NAME,
        manager_command=manager_case.command(),
    )

    module = interpreter.run_code(environment.python, "import six; print(six.__file__)")
    assert environment.prefix in Path(module).parents


@pytest.mark.parametrize("other_python", [False, True])
def test_install_existing_environment_other_python(
    fast_manager, fast_manager_case, env_root, other_python, caplog
):
    """A warning is logged when the environment has another python version than
    the requirements."""
    location = fast_manager.environment_location("environment", env_root)
    environment = fast_manager.create_environment(location)
    if not environment.exists():
        pytest.skip(
            f"{fast_manager_case.NAME} creates the environment when it installs"
        )
    stored = environment.python_version()
    if other_python:
        stored = f"{PYTHON_MINOR_VERSION}.999"
    requirements = parse_requirements(
        manager_requirements(
            fast_manager_case.NAME, distributions=DISTRIBUTIONS, python_version=stored
        )
    )

    install_requirements(
        requirements,
        env_name="environment",
        env_root=env_root,
        manager_name=fast_manager_case.NAME,
        manager_command=fast_manager_case.command(),
    )

    assert (f"instead of Python {stored}:" in caplog.text) == other_python


def test_install_not_confirmed(fast_manager_case, env_root):
    """Nothing is created when an installation is not confirmed. The confirmation
    mentions why the python distributions are installed."""
    requirements = _requirements(fast_manager_case, native=False)
    confirmations = []

    def confirm(description: str) -> None:
        confirmations.append(description)
        raise _Abort()

    with pytest.raises(_Abort):
        install_requirements(
            requirements,
            env_name="environment",
            env_root=env_root,
            manager_name=fast_manager_case.NAME,
            manager_command=fast_manager_case.command(),
            confirm=confirm,
        )

    assert not (env_root / "environment").exists()
    assert "do not provide files" in confirmations[0]


def test_install_without_name(fast_manager_case):
    """A root directory and cleaning do not define an environment on their own."""
    requirements = parse_requirements(manager_requirements(fast_manager_case.NAME))

    with pytest.raises(ValueError, match="requires an environment name"):
        install_requirements(requirements, env_root="/root/of/the/environments")

    with pytest.raises(ValueError, match="requires an environment name"):
        install_requirements(requirements, clean=True)


@pytest.mark.parametrize(
    "native_dirs,with_env_root", [(False, False), (True, False), (True, True)]
)
def test_install_location(
    fast_manager_case, native_dirs, with_env_root, tmp_path, caplog
):
    """Named environments are created in `env_root`, in ~/.ewoks/envs or, with
    `native_dirs`, where the package manager creates them."""
    if with_env_root:
        root = env_root = tmp_path
    elif native_dirs:
        env_root = None
        root = fast_manager_case.manager().environments_root()
    else:
        env_root = None
        root = EWOKS_ENVIRONMENTS_ROOT.expanduser()
    confirmations = []

    def confirm(description: str) -> None:
        confirmations.append(description)
        raise _Abort()

    with pytest.raises(_Abort):
        install_requirements(
            _requirements(fast_manager_case, native=False),
            env_name="environment",
            env_root=env_root,
            manager_name=fast_manager_case.NAME,
            manager_command=fast_manager_case.command(),
            confirm=confirm,
            native_dirs=native_dirs,
        )

    assert f"'{root / 'environment'}'" in confirmations[0]
    assert ("'native_dirs' is ignored" in caplog.text) == with_env_root


def test_clean_native_dirs(fast_manager_case, tmp_path, monkeypatch):
    """`clean=True` with `native_dirs=True` removes the location (`./environment`)
    and the python environment, then creates them again. The python environment is
    inside the location, except for poetry: the location is the project and the
    python environment is in `virtualenvs.path`."""
    monkeypatch.chdir(tmp_path)
    arguments = dict(
        env_name="environment",
        manager_name=fast_manager_case.NAME,
        manager_command=fast_manager_case.command(),
        native_dirs=True,
    )
    requirements = _requirements(fast_manager_case, native=False)
    environment = install_requirements(requirements, **arguments)
    marker = environment.prefix / "marker"
    marker.touch()

    environment = install_requirements(requirements, clean=True, **arguments)

    assert environment.exists()
    assert not marker.exists()


def test_environment_location(manager, tmp_path):
    """The package manager provides the location of a named environment."""
    default = manager.environment_location("myenv")
    assert default.is_absolute()
    assert default.name == "myenv"
    assert default.parent == manager.environments_root().expanduser()

    in_root = manager.environment_location("myenv", tmp_path)
    assert in_root == tmp_path / "myenv"


def test_install_in_place_not_supported(manager_case, monkeypatch):
    """A package manager that is explicitly requested is not replaced."""
    monkeypatch.setattr(manager_case.MANAGER_CLS, "CAN_INSTALL_IN_PLACE", False)
    requirements = parse_requirements(manager_requirements(manager_case.NAME))

    with pytest.raises(ValueError, match="cannot install in the current"):
        install_requirements(requirements, manager_name=manager_case.NAME)


def test_in_place_installer(manager_case, monkeypatch):
    """A package manager that cannot install in the current environment is not
    used to do so, even if that means none is available."""
    monkeypatch.setattr(manager_case.MANAGER_CLS, "CAN_INSTALL_IN_PLACE", False)

    try:
        manager = get_in_place_installer()
    except RuntimeError as e:
        err_msg = (
            "No package manager available that can "
            "install in the current python environment"
        )
        assert str(e) == err_msg
        return

    assert manager.CAN_INSTALL_IN_PLACE
    assert not isinstance(manager, manager_case.MANAGER_CLS)


def test_add_distributions(manager, manager_case, environment):
    """A distribution is added to an environment without changing the versions of
    the requirements installed in it."""
    # The requirements: six, which python-dateutil depends on
    requirements = _pinned_requirements(manager_case, "six", "1.16.0")
    manager.install_distributions(requirements, environment)

    manager.ensure_distributions(
        requirements, environment, ["python-dateutil==2.9.0.post0"]
    )

    assert environment.distribution_version("python-dateutil") == "2.9.0.post0"
    assert environment.distribution_version("six") == "1.16.0"


def test_add_distributions_conflict(manager, manager_case, environment):
    """A distribution that needs other versions of the requirements is not added."""
    # The requirements: zipp 3.19.2, while importlib-metadata 8.5.0 needs zipp>=3.20
    requirements = _pinned_requirements(manager_case, "zipp", "3.19.2")
    manager.install_distributions(requirements, environment)

    with pytest.raises(RuntimeError):
        manager.ensure_distributions(
            requirements, environment, ["importlib-metadata==8.5.0"]
        )

    assert environment.distribution_version("zipp") == "3.19.2"


def test_add_distributions_unpinned_project(
    fast_manager, fast_manager_case, fast_environment, caplog
):
    """A distribution added to a project that does not pin the requirements can
    change their versions, which is logged as a warning."""
    if fast_manager_case.NAME != "uv":
        pytest.skip("the project is a uv project")
    # The project depends on any zipp version and locks zipp 3.19.2, while
    # importlib-metadata 8.5.0 needs zipp>=3.20
    zipp = [models.Distribution(name="zipp", version="3.19.2")]
    files = fast_manager._files_from_distributions(zipp, PYTHON_VERSION)
    files["pyproject.toml"] = files["pyproject.toml"].replace(
        '"zipp==3.19.2"', '"zipp"'
    )
    requirements = parse_requirements(
        manager_requirements(
            fast_manager_case.NAME,
            files=files,
            distributions=zipp,
            python_version=PYTHON_VERSION,
        )
    )
    fast_manager.install_files(requirements, fast_environment)
    assert fast_environment.distribution_version("zipp") == "3.19.2"

    fast_manager.ensure_distributions(
        requirements, fast_environment, ["importlib-metadata==8.5.0"]
    )

    assert fast_environment.distribution_version("zipp") != "3.19.2"
    assert "zipp 3.19.2 -> " in caplog.text


def _pinned_requirements(manager_case: ManagerCase, name: str, version: str):
    """Requirements of one distribution, without the files of the package manager."""
    return parse_requirements(
        manager_requirements(
            manager_case.NAME,
            distributions=[models.Distribution(name=name, version=version)],
            python_version=PYTHON_VERSION,
        )
    )


def _requirements(manager_case: ManagerCase, native: bool):
    python_version = PYTHON_VERSION
    if native:
        files = manager_case.native_files(DISTRIBUTIONS, python_version)
        if not files:
            pytest.skip(f"{manager_case.NAME} cannot generate its requirement files")
    else:
        files = None
    return parse_requirements(
        manager_requirements(
            manager_case.NAME,
            files=files,
            distributions=DISTRIBUTIONS,
            python_version=python_version,
        )
    )


class _Abort(Exception):
    pass
