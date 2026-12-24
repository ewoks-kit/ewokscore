import logging
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Dict
from typing import List
from typing import Literal
from typing import Mapping
from typing import Optional
from typing import Sequence
from typing import Tuple
from typing import Union

from pydantic import Field

from ._commands import conda
from ._utils import conda_channel
from ._utils import pip_config
from ._utils import requirements_txt
from ._utils.base_manager import BaseManager
from ._utils.base_manager import BaseManagerInfo
from ._utils.base_manager import BaseRequirements
from ._utils.files import temporary_files
from ._utils.metadata import models
from .environment import Environment

logger = logging.getLogger(__name__)

_ENVIRONMENT_FILENAME = "environment.yml"

_IMPLEMENTATIONS = ("micromamba", "mamba", "conda")


class CondaManagerInfo(BaseManagerInfo):
    name: Literal["conda"] = Field(
        default="conda",
        description="Environments described and created by `conda`.",
        examples=["conda"],
    )


class CondaRequirements(BaseRequirements):
    manager: CondaManagerInfo


class CondaManager(BaseManager):
    """Uses `conda env export` to describe an environment with an
    `environment.yml` file and `conda env update` to reproduce it. Unlike the
    python-only package managers this includes non-python dependencies.

    The command invokes conda. For example `CondaManager("micromamba")`. The
    fastest implementation available is used when no command is provided.
    """

    NAME = "conda"
    PRIORITY = 4
    REQUIREMENTS_MODEL = CondaRequirements
    COMMAND_EXAMPLE = "conda"

    def __init__(self, *command: str) -> None:
        if not command:
            command = _detect_implementation()
        super().__init__(*command)

    def version(self) -> Optional[str]:
        """Returns None when this manager is not available."""
        return conda.version(self._cmd_args)

    def is_active(self) -> bool:
        """Manager is explicitly active."""
        return "CONDA_PREFIX" in os.environ or _is_conda_environment(Path(sys.prefix))

    def create_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """
        :raises RuntimeError: creation failed
        """
        if not python_version:
            python_version = platform.python_version()
        # 'pip' is needed for the pip section of a conda environment file
        conda.create(
            self._cmd_args,
            location,
            f"python={conda_channel.python_specifier(python_version)}",
            "pip",
        )
        return self.environment(location)

    def environment_location(
        self, name: str, root: Optional[Union[str, Path]] = None
    ) -> Path:
        """Without a root directory, conda decides where the environment with this name
        is, like for `conda create --name`."""
        if root:
            return super().environment_location(name, root)
        try:
            return self._named_prefix(name)
        except RuntimeError as ex:
            logger.warning("Cannot determine where conda creates environments (%s)", ex)
            return super().environment_location(name)

    def _named_prefix(self, name: str) -> Path:
        for directory in conda.environment_directories(self._cmd_args):
            prefix = directory / name
            if _is_conda_environment(prefix):
                return prefix
        # Not always in the first directory, for example when it is not writable
        return conda.new_environment_prefix(self._cmd_args, name)

    def _gather_files(
        self, distributions: List[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        if not _is_conda_environment(Path(sys.prefix)):
            logger.warning(
                "The current python environment is not a conda environment. It will "
                "be reproduced from the installed python distributions."
            )
            return dict()
        output = conda.export_environment(self._cmd_args, sys.prefix)
        return {_ENVIRONMENT_FILENAME: _without_environment_location(output)}

    def _files_from_distributions(
        self, distributions: Sequence[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        requirements = requirements_txt.manifest_requirements(distributions)
        return {
            _ENVIRONMENT_FILENAME: _environment_yml(requirements, python_version),
        }

    def _install_files(
        self, files: Mapping[str, str], environment: Environment
    ) -> None:
        # pip installs the `pip` section of the environment file in the environment
        try:
            pip_env = pip_config.install_env(environment.python)
        except RuntimeError:
            # No pip yet: the environment file installs it
            pip_env = {"PIP_USER": "0"}
        with temporary_files(files) as directory:
            conda.update_environment(
                self._cmd_args,
                environment.location,
                directory / _ENVIRONMENT_FILENAME,
                extra_env=pip_env,
            )

    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        # The environment file pins all versions so they cannot change
        pinned = requirements_txt.manifest_requirements(
            requirements.python.distributions
        )
        files = {
            _ENVIRONMENT_FILENAME: _environment_yml(
                [*pinned, *specifiers], requirements.python.version
            )
        }
        self._install_files(files, environment)


def _environment_yml(requirements: Sequence[str], python_version: str) -> str:
    """Content of a conda `environment.yml` file. Python distributions are declared
    in the `pip` section, which is how the conda environment file format expresses
    requirements that come from the python package index. The file has no channels:
    conda uses the channels of its configuration, like `conda create`.
    """
    dependencies = ""
    if python_version:
        dependencies += f"  - python={conda_channel.python_specifier(python_version)}\n"
    dependencies += "  - pip\n"
    if requirements:
        dependencies += "  - pip:\n"
        dependencies += "".join(f"    - {req}\n" for req in requirements)
    return f"""dependencies:
{dependencies}"""


def _detect_implementation() -> Tuple[str, ...]:
    """The command is needed before knowing whether conda is available, so this
    does not execute anything."""
    for name in _IMPLEMENTATIONS:
        if shutil.which(name):
            return (name,)
    return (_IMPLEMENTATIONS[-1],)


def _without_environment_location(environment_yml: str) -> str:
    """Remove the name and the prefix of the exported environment: the location
    of the environment to create is provided separately.
    """
    return "".join(
        f"{line}\n"
        for line in environment_yml.splitlines()
        if not line.startswith(("name:", "prefix:"))
    )


def _is_conda_environment(prefix: Path) -> bool:
    return (prefix / "conda-meta").is_dir()
