import sys
from pathlib import Path
from typing import Dict
from typing import List
from typing import Literal
from typing import Mapping
from typing import Optional
from typing import Sequence

from pydantic import Field

from ._commands import interpreter
from ._commands import pip
from ._utils import pip_config
from ._utils import requirements_txt
from ._utils.base_manager import BaseManager
from ._utils.base_manager import BaseManagerInfo
from ._utils.base_manager import BaseRequirements
from ._utils.files import temporary_files
from ._utils.metadata import models
from .environment import Environment

_CONSTRAINTS_FILENAME = "constraints.txt"


class PipVenvManagerInfo(BaseManagerInfo):
    name: Literal["pip-venv"] = Field(
        default="pip-venv",
        description="Environments created with `venv`, requirements installed with `pip`.",
        examples=["pip-venv"],
    )


class PipVenvRequirements(BaseRequirements):
    manager: PipVenvManagerInfo


class PipVenvManager(BaseManager):
    """Creates environments with the `venv` module and installs in them with the
    `pip` module.

    The command is the python interpreter that creates environments. For example
    `PipVenvManager("/path/to/python")`. The current python interpreter is used
    when no command is provided. Unlike other package managers, `venv` cannot
    provide a python version other than the one of this interpreter.
    """

    NAME = "pip-venv"
    PRIORITY = 0
    REQUIREMENTS_MODEL = PipVenvRequirements
    COMMAND_EXAMPLE = "python"
    CAN_INSTALL_IN_PLACE = True
    ONLY_GIT = False

    def __init__(self, *command: str) -> None:
        if not command:
            command = (sys.executable,)
        super().__init__(*command)

    def version(self) -> Optional[str]:
        """Returns None when this manager is not available."""
        return pip.version(self._cmd_args[0])

    def is_active(self) -> bool:
        """Manager is explicitly active."""
        return False

    @classmethod
    def installed_distribution(cls, distribution: models.Distribution) -> bool:
        """The distribution was installed by this package manager."""
        return "pip" in cls._installer(distribution)

    def create_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """
        :raises RuntimeError: creation failed
        """
        environment = self.environment(location)
        interpreter.create_venv(self._cmd_args[0], environment.prefix)
        return environment

    def _gather_files(
        self, distributions: List[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        requirements = requirements_txt.manifest_requirements(
            # A new environment has its own pip
            [dist for dist in distributions if dist.name.lower() != "pip"]
        )
        return {requirements_txt.REQUIREMENTS_FILENAME: "\n".join(requirements)}

    def _files_from_distributions(
        self, distributions: Sequence[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        requirements = requirements_txt.distributions_requirements(distributions)
        return {requirements_txt.REQUIREMENTS_FILENAME: "\n".join(requirements)}

    def _install_files(
        self, files: Mapping[str, str], environment: Environment
    ) -> None:
        """
        :raises ValueError: no requirements to install
        :raises RuntimeError: installation failed
        """
        requirements = files[requirements_txt.REQUIREMENTS_FILENAME].splitlines()
        self._pip_install(requirements, environment)

    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        self._pip_install(
            specifiers,
            environment,
            constraints=requirements_txt.version_constraints(
                requirements.python.distributions
            ),
        )

    def _pip_install(
        self,
        requirements: Sequence[str],
        environment: Environment,
        constraints: Optional[Sequence[str]] = None,
    ) -> None:
        """
        :raises ValueError: no requirements to install
        :raises RuntimeError: installation failed
        """
        arguments = requirements_txt.sanitize(requirements)
        if not arguments:
            raise ValueError("No distributions provided to install")

        files = {requirements_txt.REQUIREMENTS_FILENAME: "\n".join(arguments)}
        if constraints:
            files[_CONSTRAINTS_FILENAME] = "\n".join(constraints)

        with temporary_files(files) as directory:
            options = ["-r", directory / requirements_txt.REQUIREMENTS_FILENAME]
            if constraints:
                options += ["--constraint", directory / _CONSTRAINTS_FILENAME]
            pip.install(
                environment.python,
                "--no-cache-dir",
                *options,
                extra_env=pip_config.install_env(environment.python),
            )
