"""Workflow requirements."""

import logging
import re
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Callable
from typing import Dict
from typing import List
from typing import Mapping
from typing import Optional
from typing import Sequence
from typing import Tuple
from typing import Union

from ..graph import TaskGraph
from ..hashing import uhash
from ._utils import parse
from ._utils._supported import get_supported_managers
from ._utils.base_manager import BaseManager
from ._utils.base_manager import BaseRequirements
from ._utils.detect import _manager_distribution_count
from ._utils.detect import get_in_place_installer
from ._utils.detect import get_installer
from ._utils.detect import get_manager
from ._utils.metadata import last_resort
from ._utils.metadata.from_python import current_requirements
from .environment import EWOKS_ENVIRONMENTS_ROOT
from .environment import Environment

logger = logging.getLogger(__file__)

_NO_GRAPH_ID = "notspecified"
"""Identifier of a workflow that does not have one."""


def supported_managers() -> Dict[str, str]:
    """Names of the supported package managers with an example command for each."""
    return {
        name: manager_cls.COMMAND_EXAMPLE
        for name, manager_cls in get_supported_managers().items()
    }


def managers_supporting_in_place() -> Tuple[str, ...]:
    """Names of the package managers that can install in the current environment."""
    return tuple(
        name
        for name, manager_cls in get_supported_managers().items()
        if manager_cls.CAN_INSTALL_IN_PLACE
    )


def find_environment(location: Union[str, Path]) -> Environment:
    """Existing workflow environment at this location, of any supported package
    manager.

    :raises ValueError: no python environment found, or several pixi environments
                        and none is the default one
    """
    for manager_cls in get_supported_managers().values():
        environment = manager_cls().find_environment(location)
        if environment is not None:
            return environment
    raise ValueError(f"No python environment found in '{location}'")


def add_requirements(
    graph: TaskGraph,
    manager_name: Optional[str] = None,
    manager_command: Tuple[str, ...] = tuple(),
    bootstrap: Optional[Mapping[str, str]] = None,
) -> str:
    """Add the requirements of the current python environment to a workflow
    definition in-place.

    :param graph: the workflow.
    :param manager_name: package manager that generates the requirements. Default:
                         the package manager of the current python environment.
    :param manager_command: command that runs the package manager. Requires
                            `manager_name`.
    :param bootstrap: version of each distribution needed to load the workflow and
                      install its requirements.
    :returns: name of the package manager that generated the requirements.
    """
    requirements = generate_requirements(
        manager_name=manager_name, manager_command=manager_command, bootstrap=bootstrap
    )
    graph.graph.graph["requirements"] = requirements
    return requirements["manager"]["name"]


def generate_requirements(
    manager_name: Optional[str] = None,
    manager_command: Tuple[str, ...] = tuple(),
    bootstrap: Optional[Mapping[str, str]] = None,
) -> dict:
    """Requirements of the current python environment, as stored in the
    `requirements` graph attribute.

    The result is cached until `install_requirements` installs in the current
    environment.

    :param manager_name: package manager that generates the requirements. Default:
                         the package manager of the current python environment.
    :param manager_command: command that runs the package manager. Requires
                            `manager_name`.
    :param bootstrap: version of each distribution needed to load the workflow and
                      install its requirements.
    """
    requirements = _gather_requirements(manager_name, manager_command)
    if bootstrap:
        python = requirements.python.model_copy(update={"bootstrap": dict(bootstrap)})
        requirements = requirements.model_copy(update={"python": python})
    return requirements.model_dump(mode="json")


@lru_cache
def _gather_requirements(
    manager_name: Optional[str], manager_command: Tuple[str, ...]
) -> BaseRequirements:
    manager = get_manager(manager_name=manager_name, manager_command=manager_command)
    return manager.gather_requirements()


def _clear_caches() -> None:
    _gather_requirements.cache_clear()
    current_requirements.cache_clear()
    _manager_distribution_count.cache_clear()


def get_requirements(graph: TaskGraph) -> BaseRequirements:
    """Extract requirements from a workflow definition."""
    requirements = graph.graph.graph.get("requirements", None)
    no_requirements = not requirements

    if no_requirements:
        logger.warning(
            "BaseRequirements field is empty. Trying to extract requirements automatically..."
        )
        requirements = last_resort.last_resort_requirements(graph)

    requirements = parse.parse_requirements(requirements)

    if no_requirements:
        logger.info(f"Extracted the following requirements: {requirements.__info__()}")

    return requirements


def environment_name(graph: TaskGraph) -> str:
    """Default name of the workflow environment: the workflow identifier, or a hash of
    the workflow when it does not have one.
    """
    name = str(graph.graph_id)
    if name == _NO_GRAPH_ID:
        name = str(uhash(graph.serialize()))[:16]
    return re.sub(r"[^\w.-]", "_", name)[:64] or _NO_GRAPH_ID


def install_requirements(
    requirements: BaseRequirements,
    env_name: Optional[str] = None,
    env_root: Optional[Union[str, Path]] = None,
    manager_name: Optional[str] = None,
    manager_command: Tuple[str, ...] = tuple(),
    python_version: Optional[str] = None,
    extra_distributions: Sequence[str] = tuple(),
    clean: bool = False,
    confirm: Optional[Callable[[str], None]] = None,
    native_dirs: bool = False,
) -> Environment:
    """Install workflow requirements in a workflow environment, or in the current
    python environment.

    The files of the package manager are installed when the requirements contain
    them. Otherwise, or when that installation fails, the python distributions of
    the requirements are installed.

    :param requirements: the requirements to install.
    :param env_name: name of the environment. Without a name, the requirements are
                     installed in the current python environment.
    :param env_root: the location of the environment is `<env_root>/<env_name>`.
                     Default: `~/.ewoks/envs`.
    :param manager_name: package manager that installs the requirements. Default:
                         the package manager that generated the requirements, when
                         it is available.
    :param manager_command: command that runs the package manager. Requires
                            `manager_name`.
    :param python_version: python version of the new environment. Default: the
                           python version of the requirements.
    :param extra_distributions: PEP 508 specifiers to add when the environment does
                                not have them. They can change installed versions
                                when the files of the package manager allow it.
    :param clean: remove the environment (its location and prefix) first when it
                  exists. A directory without a python environment is not removed.
                  Without `clean`, the requirements are installed in the existing
                  environment.
    :param confirm: called with a description of each installation and removal,
                    before it starts.
    :param native_dirs: let the package manager decide where the location and the
                        prefix of the environment are, instead of
                        `~/.ewoks/envs`. Ignored when `env_root` is given.
    :raises ValueError: no environment name or the package manager cannot install in
                        the current environment
    :raises RuntimeError: environment creation or installation failed
    """
    if env_name is None:
        if env_root:
            raise ValueError("An environment root requires an environment name")
        if clean:
            raise ValueError("Cleaning requires an environment name")

    manager = get_installer(
        requirements, manager_name=manager_name, manager_command=manager_command
    )

    if env_name is None:
        if not manager.CAN_INSTALL_IN_PLACE:
            if manager_name:
                raise ValueError(
                    f"Package manager {manager_name!r} cannot install in the current "
                    "python environment"
                )
            manager = get_in_place_installer()
        location = None
        remove: List[Path] = []
        environment = Environment.current()
        destination = "the current python environment"
    else:
        if not env_root:
            if not native_dirs:
                env_root = EWOKS_ENVIRONMENTS_ROOT
        elif native_dirs:
            logger.warning("'native_dirs' is ignored because 'env_root' is given")
            native_dirs = False
        location = manager.environment_location(env_name, env_root)
        if python_version is None:
            python_version = requirements.python.version or None
        environment = manager.environment(location)
        remove = _existing_directories(manager, location) if clean else []
        if clean and location.exists() and not remove:
            logger.warning(
                "'%s' is not removed because it is not a python environment", location
            )
            destination = f"a new workflow environment in '{location}'"
        elif location.exists() and not remove:
            logger.warning(
                "The workflow environment in '%s' already exists: the requirements "
                "are installed in it",
                location,
            )
            destination = f"the existing workflow environment in '{location}'"
        else:
            destination = f"a new workflow environment in '{location}'"

    # The environment is created after the confirmation of the first installation
    native = manager.is_native(requirements, environment)
    if native:
        _confirm(
            confirm,
            requirements.__files_info__(),
            f"This will install the files of the {manager.NAME} package manager "
            f"above in {destination}.",
        )
    else:
        logger.warning(
            "The requirements do not provide files that the %r package manager can "
            "install. The installed python distributions are installed instead.",
            manager.NAME,
        )
        _confirm(
            confirm,
            requirements.__distributions_info__(),
            f"The requirements do not provide files that the {manager.NAME} package "
            "manager can install. This will install the python distributions above "
            f"in {destination} instead.",
        )

    if location is not None:
        if remove:
            if confirm is not None:
                described = " and ".join(f"'{path}'" for path in remove)
                confirm(
                    "This will remove the existing workflow environment in "
                    f"{described}."
                )
            for path in remove:
                shutil.rmtree(path)
        if remove or not environment.exists():
            if native_dirs:
                environment = manager.create_native_environment(
                    location, python_version
                )
            else:
                environment = manager.create_environment(location, python_version)
        _warn_about_python_mismatch(python_version, environment)

    installed = False
    if native:
        files_environment = manager.files_environment(requirements, environment)
        try:
            manager.install_files(requirements, files_environment)
            environment = files_environment
            installed = True
        except Exception:
            logger.exception(
                "Continue with the installed python distributions after failure to "
                "install the files of the %r package manager",
                manager.NAME,
            )
            _confirm(
                confirm,
                requirements.__distributions_info__(),
                f"Installing the files of the {manager.NAME} package manager failed. "
                "This will install the python distributions above in "
                f"{destination} instead.",
            )

    if not installed:
        manager.install_distributions(requirements, environment, python_version)
    environment = manager.installed_environment(environment)

    manager.ensure_distributions(requirements, environment, extra_distributions)

    if env_name is None:
        # The requirements of the current environment changed
        _clear_caches()

    return environment


def _existing_directories(manager: BaseManager, location: Path) -> List[Path]:
    """Directories of the workflow environment at this location. Empty when there is
    none. Another package manager can have created the environment."""
    others = (manager_cls() for manager_cls in get_supported_managers().values())
    for candidate in (manager, *others):
        environments = candidate.find_environments(location)
        if environments:
            directories = [
                path for environment in environments for path in environment.directories
            ]
            return list(dict.fromkeys(directories))
    return []


def _warn_about_python_mismatch(
    python_version: Optional[str], environment: Environment
) -> None:
    """Warn when the environment does not have the requested python version."""
    if not python_version or not environment.exists():
        return
    actual = environment.python_version()
    requested = python_version.split(".")
    if actual.split(".")[: len(requested)] != requested:
        logger.warning(
            "The environment has Python %s instead of Python %s: the requirements "
            "are installed for Python %s",
            actual,
            python_version,
            actual,
        )


def _confirm(
    confirm: Optional[Callable[[str], None]], content: str, action: str
) -> None:
    """Describe an installation and let `confirm` accept or refuse it."""
    if confirm is None:
        return
    confirm(f"{content}\n\n{action}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    import time
    from pprint import pprint

    from ._utils import requirements_txt

    t0 = time.perf_counter()

    try:
        manager = get_manager(manager_name="pip-venv")
        requirements = manager.gather_requirements()

        print()
        print("Model:")
        pprint(requirements.model_dump())
    finally:
        print("Freeze time:", time.perf_counter() - t0)

    pip_freeze = requirements.manager.files[
        requirements_txt.REQUIREMENTS_FILENAME
    ].splitlines()

    dists_freeze = requirements_txt.distributions_requirements(
        requirements.python.distributions
    )
    dists_freeze = [s for s in dists_freeze if not s.startswith("#")]

    print()
    print("pip freeze has these extra's:")
    pprint(set(pip_freeze) - set(dists_freeze))

    print()
    print("native freeze has these extra's:")
    pprint(set(dists_freeze) - set(pip_freeze))
