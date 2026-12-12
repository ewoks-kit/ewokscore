import json
import logging
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Dict
from typing import List
from typing import Literal
from typing import Mapping
from typing import Optional
from typing import Sequence
from typing import Union

from packaging.requirements import Requirement
from pydantic import Field

from ._utils import conda_channel
from ._utils import requirements_txt
from ._utils import toml_dependencies
from ._utils.base_manager import BaseManager
from ._utils.base_manager import BaseManagerInfo
from ._utils.base_manager import BaseRequirements
from ._utils.files import read_files
from ._utils.files import temporary_files
from ._utils.files import write_files
from ._utils.metadata import models
from .environment import Environment

logger = logging.getLogger(__name__)

_LOCK_FILENAME = "pixi.lock"
_MANIFEST_FILENAME = "pixi.toml"
_CONFIG_FILENAME = ".pixi/config.toml"
_PYPROJECT_FILENAME = "pyproject.toml"
_WORKSPACE_NAME = "ewoks-workflow-requirements"


class PixiManagerInfo(BaseManagerInfo):
    name: Literal["pixi"] = Field(
        default="pixi",
        description="Environments described and created by a `pixi` workspace.",
        examples=["pixi"],
    )
    pixi_environment_name: str = Field(
        default="default",
        description=(
            "Name of the environment of the pixi workspace in which the "
            "requirements were generated."
        ),
        examples=["default"],
    )


class PixiRequirements(BaseRequirements):
    manager: PixiManagerInfo


class PixiManager(BaseManager):
    """Uses a pixi workspace: `pixi lock` describes an environment with a
    `pixi.toml` and a `pixi.lock` file, `pixi install` reproduces the environment
    from those files. Unlike the python-only package managers this includes
    non-python dependencies.

    When the current environment belongs to a pixi workspace, its manifest and
    `pixi.lock` are stored as the manager files. Otherwise no files are stored and
    the stored python distributions describe the environment.

    The command invokes pixi. For example `PixiManager("/path/to/pixi")`.
    """

    NAME = "pixi"
    PRIORITY = 5
    REQUIREMENTS_MODEL = PixiRequirements
    COMMAND_EXAMPLE = "pixi"

    def __init__(self, *command: str) -> None:
        if not command:
            command = ("pixi",)
        super().__init__(*command)

    def _check_output(
        self,
        *args: Union[str, Path],
        extra_env: Optional[Mapping[str, Optional[str]]] = None,
    ) -> str:
        return super()._check_output(*args, extra_env=_with_cache_dir(extra_env))

    def _check_call(
        self,
        *args: Union[str, Path],
        extra_env: Optional[Mapping[str, Optional[str]]] = None,
    ) -> None:
        super()._check_call(*args, extra_env=_with_cache_dir(extra_env))

    def version(self) -> Optional[str]:
        """Returns None when this manager is not available."""
        try:
            output = self._check_output("--version")
        except RuntimeError:
            return None
        # For example "pixi 0.63.2"
        match = re.search(r"(\d+\.\d+(?:\.\d+)*)", output)
        if not match:
            return None
        return match.group(1)

    def is_active(self) -> bool:
        """Manager is explicitly active."""
        return (
            "PIXI_PROJECT_ROOT" in os.environ
            or "PIXI_ENVIRONMENT_NAME" in os.environ
            or _is_workspace_environment(Path(sys.prefix))
        )

    def create_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """Environment that pixi creates inside the workspace when it installs the
        workspace, also when the pixi configuration of the user keeps environments
        outside the workspace (`detached-environments`)."""
        # The configuration of the workspace has priority over the one of the user
        write_files(location, {_CONFIG_FILENAME: "detached-environments = false\n"})
        return self.environment(location)

    def create_native_environment(
        self, location: Path, python_version: Optional[str] = None
    ) -> Environment:
        """Environment that pixi creates when it installs the workspace. The pixi
        configuration decides whether it is inside the workspace."""
        return self.environment(location)

    def environment(self, location: Union[str, Path]) -> Environment:
        """The default environment of the pixi workspace in `location`."""
        return self._workspace_environment(location, "default")

    def find_environment(self, location: Union[str, Path]) -> Optional[Environment]:
        """The only environment of the pixi workspace in `location`, or its default
        environment when it has several. Returns None when there is none.

        :raises ValueError: several environments and none is the default one
        """
        location = Path(os.path.abspath(location))
        environments = {}
        for name, prefix in sorted(self._workspace_prefixes(location).items()):
            environment = Environment(location=location, python=_python(prefix))
            if environment.exists():
                environments[name] = environment
        if not environments:
            return None
        if len(environments) == 1:
            return list(environments.values())[0]
        env_message = (
            f"Several pixi environments found in '{location}': "
            f"{', '.join(environments)}"
        )
        # Example of a path to pass, other than the default environment
        named_env_paths = [
            environment.prefix
            for name, environment in environments.items()
            if name != "default"
        ]
        example = f"for example '--env {named_env_paths[0]}'"
        if "default" in environments:
            logger.warning(
                f"{env_message}\nUsing the default environment. To use another "
                f"one, rerun with its path in --env, {example}"
            )
            return environments["default"]
        raise ValueError(
            f"{env_message}\nRerun with the path of one of them in --env, {example}"
        )

    def files_environment(
        self, requirements: BaseRequirements, environment: Environment
    ) -> Environment:
        if not isinstance(requirements, PixiRequirements):
            return environment
        name = requirements.manager.pixi_environment_name
        return self._workspace_environment(environment.location, name)

    def installed_environment(self, environment: Environment) -> Environment:
        """Pixi gives the prefix of an environment only when the workspace has its
        manifest, which the installation writes."""
        return self._workspace_environment(
            environment.location, environment.prefix.name
        )

    def _workspace_environment(
        self, location: Union[str, Path], name: str
    ) -> Environment:
        """Environment `name` of the pixi workspace in `location`. It may not exist
        yet. Pixi gives the prefix, which is outside the workspace with
        `detached-environments`. Without a workspace, the prefix is
        `<location>/.pixi/envs/<name>`."""
        location = Path(os.path.abspath(location))
        prefix = self._workspace_prefixes(location).get(name)
        if prefix is None:
            prefix = location / ".pixi" / "envs" / name
        return Environment(location=location, python=_python(prefix))

    def _workspace_prefixes(self, location: Path) -> Dict[str, Path]:
        """Prefix of each environment of the pixi workspace in `location`. Empty
        when there is no workspace."""
        manifests = (_MANIFEST_FILENAME, _PYPROJECT_FILENAME)
        if not any((location / manifest).is_file() for manifest in manifests):
            return dict()
        try:
            output = self._check_output("info", "--json", "--manifest-path", location)
            environments = json.loads(output)["environments_info"]
            return {env["name"]: Path(env["prefix"]) for env in environments}
        except (RuntimeError, ValueError, LookupError, TypeError):
            return dict()

    def _gather_files(
        self, distributions: List[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        prefix = Path(sys.prefix)
        if _is_workspace_environment(prefix):
            # A pixi environment looks like <workspace>/.pixi/envs/<name>
            project = prefix.parents[2]
            # pixi.toml takes precedence over pyproject.toml
            project_files = (_MANIFEST_FILENAME, _PYPROJECT_FILENAME)
            for project_file in project_files:
                files = read_files(project, project_file, _LOCK_FILENAME)
                if len(files) == 2:
                    return files
        # No pixi workspace: no files
        return super()._gather_files(distributions, python_version)

    def _gather_extra_fields(self) -> Dict[str, str]:
        prefix = Path(sys.prefix)
        if not _is_workspace_environment(prefix):
            # The manager model provides the default environment
            return dict()
        # A pixi environment looks like <workspace>/.pixi/envs/<name>
        return {"pixi_environment_name": prefix.name}

    def _files_from_distributions(
        self, distributions: Sequence[models.Distribution], python_version: str
    ) -> Dict[str, str]:
        """
        :raises RuntimeError: the requirements cannot be resolved
        """
        requirements = requirements_txt.manifest_requirements(distributions)
        files = {_MANIFEST_FILENAME: self._manifest(requirements, python_version)}

        with temporary_files(files) as directory:
            self._check_call("lock", "--manifest-path", directory / _MANIFEST_FILENAME)
            lock = read_files(directory, _LOCK_FILENAME)

        return {**files, **lock}

    def _install_files(
        self, files: Mapping[str, str], environment: Environment
    ) -> None:
        write_files(environment.location, files)
        self._install_workspace(environment.location, environment.prefix.name)

    def _add_distributions(
        self,
        requirements: BaseRequirements,
        environment: Environment,
        specifiers: Sequence[str],
    ) -> None:
        # Versions can change when the workspace does not pin them
        self._check_call(
            "add",
            "--pypi",
            *specifiers,
            "--manifest-path",
            environment.location,
            "--no-install",
        )
        self._install_workspace(environment.location, environment.prefix.name)
        for specifier in specifiers:
            name = Requirement(specifier).name
            if not environment.distribution_version(name):
                raise RuntimeError(
                    f"{name} was not installed in the pixi environment "
                    f"'{environment.prefix.name}': add it to one of its features"
                )

    def _install_workspace(self, location: Path, name: str) -> None:
        self._check_call("install", "--manifest-path", location, "--environment", name)

    def _manifest(self, requirements: Sequence[str], python_version: str) -> str:
        """Content of a `pixi.toml` file with python distributions as pypi
        dependencies.
        """
        pypi_dependencies = "".join(
            f"{line}\n" for line in toml_dependencies.dependency_lines(requirements)
        )
        python = conda_channel.python_specifier(python_version)
        return f"""[workspace]
name = {json.dumps(_WORKSPACE_NAME)}
channels = ["conda-forge"]
platforms = [{json.dumps(self._platform())}]

[dependencies]
python = {json.dumps(python)}

[pypi-dependencies]
{pypi_dependencies}"""

    def _platform(self) -> str:
        """Platform of the current environment, for example `linux-64`.

        :raises RuntimeError: platform unknown
        """
        output = self._check_output("info", "--json")
        try:
            return json.loads(output)["platform"]
        except (ValueError, KeyError):
            raise RuntimeError("Cannot determine the pixi platform") from None


def _python(prefix: Path) -> Path:
    """Python interpreter of a conda environment. The environment may not exist yet,
    so the path is built instead of searched for."""
    if sys.platform == "win32":
        return prefix / "python.exe"
    return prefix / "bin" / "python"


def _is_workspace_environment(prefix: Path) -> bool:
    """Environment is managed by a pixi workspace."""
    parts = prefix.parts
    return len(parts) > 2 and parts[-3] == ".pixi" and parts[-2] == "envs"


def _with_cache_dir(
    extra_env: Optional[Mapping[str, Optional[str]]],
) -> Dict[str, Optional[str]]:
    env = dict(extra_env) if extra_env else dict()
    if not os.environ.get("PIXI_CACHE_DIR") and not os.environ.get("RATTLER_CACHE_DIR"):
        env.setdefault(
            "PIXI_CACHE_DIR", str(Path(tempfile.gettempdir()) / "pixi-cache")
        )
    return env
