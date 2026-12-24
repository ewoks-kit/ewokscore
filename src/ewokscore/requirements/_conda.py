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

import yaml
from pydantic import Field

from ._commands import conda
from ._utils import certificates
from ._utils import conda_channel
from ._utils import requirements_txt
from ._utils import secure_pip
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

    def pip_python_version(
        self, requirements: BaseRequirements, native: bool, python_version: str
    ) -> Optional[str]:
        if native:
            environment_yml = requirements.manager.files[_ENVIRONMENT_FILENAME]
            _, pip_requirements = _split_pip_section(environment_yml)
            if not pip_requirements:
                return None
        if python_version.isdigit():
            # Only the major version: conda installs the newest python
            return None
        return python_version or platform.python_version()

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

    def environments_root(self) -> Path:
        """First environment directory of conda, in which `conda create --name`
        creates environments so they can be activated by name.
        """
        try:
            return conda.environment_directories(self._cmd_args)[0]
        except RuntimeError as ex:
            logger.warning("Cannot determine where conda creates environments (%s)", ex)
            return super().environments_root()

    def _certificate_file(self) -> Path:
        python = conda.python_executable(self._cmd_args)
        if python:
            ssl_verify = conda.conda_ssl_verify(self._cmd_args)
            return certificates.requests_file(python, ssl_verify)

        # Not a file by default: mamba does not report which file it uses
        filename = Path(conda.mamba_ssl_verify(self._cmd_args))
        if not filename.is_file():
            raise RuntimeError(
                "mamba does not report its certificate file. Upgrade 'ca-certificates' and "
                "the certificates of the operating system. To enable this check, set "
                "'ssl_verify' in the mamba configuration to a certificate file."
            )
        return filename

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
        # The conda dependencies can change the version of pip, so it is checked
        # after their installation
        environment_yml, pip_requirements = _split_pip_section(
            files[_ENVIRONMENT_FILENAME]
        )

        with temporary_files({_ENVIRONMENT_FILENAME: environment_yml}) as directory:
            conda.update_environment(
                self._cmd_args,
                environment.location,
                directory / _ENVIRONMENT_FILENAME,
            )

        if pip_requirements:
            self._pip_install(pip_requirements, environment)

    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        # All versions are pinned so they cannot change
        pinned = requirements_txt.manifest_requirements(
            requirements.python.distributions
        )
        self._pip_install([*pinned, *specifiers], environment)

    def _pip_install(
        self, requirements: Sequence[str], environment: Environment
    ) -> None:
        secure_pip.install(
            environment,
            requirements,
            "--upgrade",
            launcher=conda.run_command(self._cmd_args, environment.prefix),
            allow_insecure=self.allow_insecure,
        )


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


def _split_pip_section(environment_yml: str) -> Tuple[str, List[str]]:
    """The environment file without its `pip` section, and the requirements of that
    section."""
    content = yaml.safe_load(environment_yml)
    dependencies = []
    pip_requirements = []
    for dependency in content["dependencies"]:
        if isinstance(dependency, dict):
            pip_requirements += dependency["pip"]
        else:
            dependencies.append(dependency)
    content["dependencies"] = dependencies
    return yaml.safe_dump(content, sort_keys=False), pip_requirements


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
