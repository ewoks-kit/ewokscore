import logging
import platform
from abc import abstractmethod
from pathlib import Path
from textwrap import indent
from typing import Dict
from typing import List
from typing import Mapping
from typing import Optional
from typing import Sequence
from typing import Union

from packaging.requirements import Requirement
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_serializer

from ..environment import Environment
from . import process
from .metadata import models
from .metadata.from_python import current_requirements

logger = logging.getLogger(__name__)


class BaseManagerInfo(models.BaseModel):
    # Keep the fields that a newer ewokscore adds
    model_config = ConfigDict(extra="allow")

    name: str = Field(
        description="Package manager that generated the requirements.",
        examples=["pip-venv", "uv", "poetry", "conda", "pixi"],
    )
    version: str = Field(
        description="Version of the package manager.", examples=["25.0.1"]
    )
    files: Dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Content of the files the package manager needs to reproduce the "
            "environment: 'requirements.txt' for pip-venv, 'pyproject.toml' and "
            "'uv.lock' for uv, 'pyproject.toml' and 'poetry.lock' for poetry, "
            "'environment.yml' for conda, 'pixi.toml' and 'pixi.lock' for pixi. "
            "Empty when the package manager could not generate them."
        ),
        examples=[{"requirements.txt": "ewokscore==5.1.0\nnetworkx==3.4.2\n"}],
    )

    @model_serializer(mode="wrap")
    def _files_last(self, handler):
        """The files are long: write them after the other manager fields."""
        data = handler(self)
        if "files" in data:
            # Removing and adding "files" again moves it to the end of the dict
            data["files"] = data.pop("files")
        return data


class BaseRequirements(models.BaseModel):
    # Keep the fields that a newer ewokscore adds
    model_config = ConfigDict(extra="allow")

    bootstrap: Optional[models.BootstrapInfo] = Field(
        default=None,
        description=(
            "What installs the requirements. Not set when the workflow does not say."
        ),
    )
    system: models.SystemInfo = Field(
        description="Operating system on which the requirements were generated."
    )
    python: models.PythonInfo = Field(
        description="Python interpreter for which the requirements were generated."
    )
    distributions: List[models.Distribution] = Field(
        description=(
            "Installed python distributions. Any package manager can reproduce the "
            "environment from this list, also one that does not understand the "
            "files of the package manager that generated the requirements."
        ),
        examples=[[{"name": "networkx", "version": "3.4.2"}]],
    )
    manager: BaseManagerInfo = Field(
        description="Package manager that generated the requirements."
    )

    def __info__(self) -> str:
        return f"{self.__files_info__()}\n{self.__distributions_info__()}"

    def __files_info__(self) -> str:
        """The package manager with the content of the files it needs to reproduce
        the environment."""
        info = (
            f"Manager: {self.manager.name} ({self.manager.version}) "
            f"python={self.python.version} "
            f"distributions={len(self.distributions)}"
        )
        for filename in sorted(self.manager.files):
            content = indent(self.manager.files[filename].strip(), "  ")
            info = f"{info}\n\n{filename}:\n{content}"
        return info

    def __distributions_info__(self) -> str:
        """The installed python distributions."""
        distributions = "\n  ".join(
            f"{dist.name}=={dist.version}" for dist in self.distributions
        )
        return f"Distributions:\n  {distributions}"


class BaseManager:
    """Defines the interface all package managers must implement.

    If `MyManager` is an implementation of this interface then the requirements
    of the current python environment can be obtained like this:

    .. code-block:: python

        manager = MyManager()
        requirements = manager.gather_requirements()

    Those requirements can be reproduced in another python environment like this:

    .. code-block:: python

        manager = MyManager()
        environment = manager.create_environment(Path("/path/to/environment"))
        if manager.is_native(requirements, environment):
            manager.install_files(requirements, environment)
        else:
            manager.install_distributions(requirements, environment)

    An implementation provides `version`, `is_active`, `create_environment`,
    `_files_from_distributions`, `_install_files` and `_add_distributions`. Package managers
    that can inspect a python environment also override `_gather_files`. Package
    managers with extra fields in their manager model also override
    `_gather_extra_fields`. Package managers that keep named environments in a
    directory of their own also override `environments_root`. Package managers that
    are not named after the tool that installs the distributions also override
    `installed_distribution`.
    """

    NAME = NotImplemented
    PRIORITY = NotImplemented
    REQUIREMENTS_MODEL = NotImplemented
    COMMAND_EXAMPLE = NotImplemented  # example of an associated shell command
    ENVIRONMENT_SUBDIR = ""  # environment prefix relative to the location
    CAN_INSTALL_IN_PLACE = False  # can install in the current environment

    def __init__(self, *command: str) -> None:
        if not command:
            raise ValueError(f"{type(self).__name__} needs an associated shell command")
        self._cmd_args = command

    def __repr__(self):
        return f"{type(self).__name__}({', '.join(self._cmd_args)})"

    @abstractmethod
    def version(self) -> Optional[str]:
        """Returns None when this manager is not available."""
        pass

    @abstractmethod
    def is_active(self) -> bool:
        """Manager is explicitly active."""
        pass

    @classmethod
    def installed_distribution(cls, distribution: models.Distribution) -> bool:
        """The distribution was installed by this package manager."""
        return cls.NAME in cls._installer(distribution)

    @staticmethod
    def _installer(distribution: models.Distribution) -> str:
        """Tool that installed the distribution. It can contain more than the name
        of the tool: poetry writes "Poetry 1.8.5".
        """
        return (distribution.installer or "").lower()

    def gather_requirements(self) -> BaseRequirements:
        """
        Return requirements associated to the current python environment.

        :raises RuntimeError: package manager not available
        """
        manager_version = self.version()
        if manager_version is None:
            raise RuntimeError(f"{self.NAME!r} is not available")

        metadata = current_requirements()
        files = self._gather_files(
            metadata["distributions"], metadata["python"]["version"]
        )

        manager = dict(
            name=self.NAME,
            version=manager_version,
            files=files,
            **self._gather_extra_fields(),
        )
        return self.REQUIREMENTS_MODEL(manager=manager, **metadata)

    def environment(self, location: Union[str, Path]) -> Environment:
        """Environment the manager creates at this location."""
        return Environment.at_location(location, self.ENVIRONMENT_SUBDIR)

    def find_environment(self, location: Union[str, Path]) -> Optional[Environment]:
        """Existing environment of this manager at this location. Returns None when
        there is none."""
        environment = self.environment(location)
        if environment.exists():
            return environment
        return None

    def files_environment(
        self, requirements: BaseRequirements, environment: Environment
    ) -> Environment:
        """Environment in which the files of the requirements are installed.
        Package managers whose files describe several environments override this.
        """
        return environment

    def installed_environment(self, environment: Environment) -> Environment:
        """The environment after an installation in it. Package managers that
        decide where the prefix is only when they install override this."""
        return environment

    def environment_location(
        self, name: str, root: Optional[Union[str, Path]] = None
    ) -> Path:
        """Location of the environment with this name, inside a root directory of
        the user or inside the root directory of this package manager.
        """
        return Path(root or self.environments_root()).expanduser() / name

    def environments_root(self) -> Path:
        """Root directory in which the package manager creates named environments:
        the current directory for package managers that do not have one.

        A named environment is an environment that you give by its name instead of
        its path, like `conda create -n <name>`. Its path is `<root>/<name>`.
        """
        return Path.cwd()

    @abstractmethod
    def create_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """Create an empty python environment at this location. The prefix is the
        location or a directory inside it.

        :raises RuntimeError: creation failed
        """
        pass

    def create_native_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """Create an empty python environment at this location. The package manager
        decides where the prefix is, which can be outside the location.

        :raises RuntimeError: creation failed
        """
        return self.create_environment(location, python_version)

    def is_native(
        self, requirements: BaseRequirements, environment: Environment
    ) -> bool:
        """The files of the requirements are the files of this package manager and
        the environment has the layout this package manager creates.
        """
        return (
            isinstance(requirements, self.REQUIREMENTS_MODEL)
            and bool(requirements.manager.files)
            and self._owns(environment)
        )

    def install_files(
        self, requirements: BaseRequirements, environment: Environment
    ) -> None:
        """Install the files of the requirements in an existing environment. The
        requirements must be native (see `is_native`).

        :raises RuntimeError: installation failed
        """
        try:
            self._install_files(requirements.manager.files, environment)
        except Exception as ex:
            logger.error(
                "%s: failed to install the requirement files (%s)",
                type(self).__name__,
                ex,
            )
            raise

    def install_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        python_version: Optional[str] = None,
    ) -> None:
        """Install the python distributions of the requirements in an environment.

        :param requirements: the requirements to install.
        :param environment: the environment to install in.
        :param python_version: python version for which the distributions are
                               selected, when neither the requirements nor the
                               environment provide one. Default: the version of the
                               running python.
        :raises ValueError: no distributions provided to install
        :raises RuntimeError: installation failed
        """
        if not requirements.distributions:
            raise ValueError("No distributions provided to install")
        # Requirements that do not specify a python version are described for the
        # python version of the environment they are installed in.
        if requirements.python.version:
            python_version = requirements.python.version
        elif environment.exists():
            python_version = environment.python_version()
        elif not python_version:
            python_version = platform.python_version()
        try:
            files = self._files_from_distributions(
                requirements.distributions, python_version
            )
            self._install_files(files, environment)
        except Exception as ex:
            logger.error(
                "%s: failed to install the python distributions (%s)",
                type(self).__name__,
                ex,
            )
            raise

    def ensure_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        """Install the distributions that an environment does not have. The
        installed versions are kept, except when the package manager installed project
        files that allow other versions: a warning lists the versions that changed.

        :param requirements: the requirements installed in the environment.
        :param environment: an existing environment.
        :param specifiers: PEP 508 specifiers of the distributions.
        :raises RuntimeError: installation failed
        """
        missing = [
            specifier
            for specifier in specifiers
            if not environment.distribution_version(Requirement(specifier).name)
        ]
        if not missing:
            return
        logger.info("Add %s to %s", ", ".join(missing), environment.location)
        before = environment.distribution_versions()
        self._add_distributions(requirements, environment, missing)
        after = environment.distribution_versions()
        changed = [
            f"{name} {version} -> {after[name]}"
            for name, version in before.items()
            if after.get(name, version) != version
        ]
        if changed:
            logger.warning(
                "Adding %s changed installed versions: %s",
                ", ".join(missing),
                ", ".join(changed),
            )

    def _owns(self, environment: Environment) -> bool:
        """The environment has the layout this package manager creates."""
        return environment.python == self.environment(environment.location).python

    def _gather_files(
        self, distributions: List[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        """Files that describe the current python environment. Package managers
        that can inspect an environment override this. Without files, the stored
        python distributions describe the environment.
        """
        return dict()

    def _gather_extra_fields(self) -> Dict[str, str]:
        """Values of the fields a package manager adds to its manager model,
        besides name, version and files. Package managers that add fields
        override this.
        """
        return dict()

    @abstractmethod
    def _files_from_distributions(
        self, distributions: Sequence[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        """Files the package manager needs to install these python distributions.

        :raises RuntimeError: the files cannot be generated
        """
        pass

    @abstractmethod
    def _install_files(
        self, files: Mapping[str, str], environment: Environment
    ) -> None:
        """Install the files of the package manager in an existing environment.

        :raises RuntimeError: installation failed
        """
        pass

    @abstractmethod
    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        """Install distributions in an environment. The installed versions are
        kept when the files of the package manager pin them.

        :param requirements: the requirements installed in the environment.
        :param environment: an existing environment.
        :param specifiers: PEP 508 specifiers of the distributions.
        :raises RuntimeError: installation failed
        """
        pass

    def _check_output(
        self,
        *args: Union[str, Path],
        extra_env: Optional[Mapping[str, Optional[str]]] = None,
    ) -> str:
        return process.check_output(*self._cmd_args, *args, extra_env=extra_env)

    def _check_call(
        self,
        *args: Union[str, Path],
        extra_env: Optional[Mapping[str, Optional[str]]] = None,
    ) -> None:
        process.check_call(*self._cmd_args, *args, extra_env=extra_env)
