from typing import Dict
from typing import List
from typing import Optional

from pydantic import BaseModel
from pydantic import Field


class SystemInfo(BaseModel):
    system: str = Field(description="Operating system name.", examples=["Linux"])
    release: str = Field(
        description="Operating system release.", examples=["5.15.0-139-generic"]
    )
    version: str = Field(
        description="Operating system version.",
        examples=["#149-Ubuntu SMP Fri Apr 11 19:19:52 UTC 2025"],
    )
    machine: str = Field(description="Machine type.", examples=["x86_64"])
    processor: str = Field(description="Processor name.", examples=["x86_64"])


class PythonInfo(BaseModel):
    version: str = Field(description="Python version.", examples=["3.12.11"])
    implementation: str = Field(
        description="Python implementation.", examples=["CPython"]
    )
    compiler: str = Field(
        description="Compiler used to build python.", examples=["GCC 11.4.0"]
    )
    build: str = Field(
        description="Build number and date of the python interpreter.",
        examples=["main, Jun 11 2025 10:57:12"],
    )
    bootstrap: Dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Version of each distribution needed to load the workflow and install "
            "its requirements."
        ),
        examples=[{"ewoks": "7.0.0", "ewoksorange": "6.0.0"}],
    )
    package_indexes: List[str] = Field(
        default_factory=list,
        description=(
            "Package indexes in the pip configuration, other than PyPI. They are not "
            "used to install the distributions, unless the user configures them."
        ),
        examples=[["https://host/simple"]],
    )
    distributions: List["Distribution"] = Field(
        default_factory=list,
        description=(
            "Installed python distributions. Any package manager can reproduce the "
            "environment with the files of the package manager that generated the "
            "requirements."
        ),
    )


class GitInfo(BaseModel):
    commit: str = Field(
        description="Commit from which the distribution was installed.",
        examples=["249ea97730a0134de4ecd1b7f136cc48bc0ec2de"],
    )
    remote: Optional[str] = Field(
        default=None,
        description=(
            "Repository from which the distribution was installed. Without a "
            "repository the distribution cannot be installed elsewhere."
        ),
        examples=["https://github.com/ewoks-kit/ewokscore.git"],
    )
    subdirectory: Optional[str] = Field(
        default=None,
        description=(
            "Directory of the python project in the repository, when it is not the "
            "root directory."
        ),
        examples=["python/mypackage"],
    )
    uncommitted_changes: bool = Field(
        default=False,
        description=(
            "The repository had uncommitted changes, so the commit does not "
            "describe the installed distribution completely."
        ),
        examples=[False],
    )
    credentials_removed: bool = Field(
        default=False,
        description=(
            "The URL had credentials, which are not saved. Access to the URL may be "
            "needed to install the distribution."
        ),
        examples=[False],
    )


class VcsInfo(GitInfo):
    system: str = Field(
        description=(
            "Version control system: `hg` (Mercurial), `svn` (Subversion) or `bzr` "
            "(Bazaar)."
        ),
        examples=["hg"],
    )


class ArchiveInfo(BaseModel):
    url: str = Field(
        description=(
            "Archive from which the distribution was installed. The fragment "
            "`#subdirectory=<directory>` gives the directory of the python project "
            "when it is not the root directory."
        ),
        examples=["https://host/ewokscore-5.1.0-py3-none-any.whl"],
    )
    hashes: Dict[str, str] = Field(
        description="Hashes of the archive, by algorithm name.",
        examples=[{"sha256": "5f8e9c1a"}],
    )
    credentials_removed: bool = Field(
        default=False,
        description=(
            "The URL had credentials, which are not saved. Access to the URL may be "
            "needed to install the distribution."
        ),
        examples=[False],
    )


class Distribution(BaseModel):
    name: str = Field(description="Distribution name.", examples=["ewokscore"])
    version: str = Field(
        description="Distribution version, empty when unknown.", examples=["5.1.0"]
    )
    git: Optional[GitInfo] = Field(
        default=None,
        description="Set when the distribution was installed from a git repository.",
    )
    vcs: Optional[VcsInfo] = Field(
        default=None,
        description=(
            "Set when the distribution was installed from a repository of a version "
            "control system other than git."
        ),
    )
    archive: Optional[ArchiveInfo] = Field(
        default=None,
        description="Set when the distribution was installed from an archive.",
    )
    conda: Optional[ArchiveInfo] = Field(
        default=None,
        description=(
            "Set when the distribution was installed by a conda package. The URL has the "
            "conda channel, the platform, and the name and build of the package."
        ),
    )
    installer: Optional[str] = Field(
        default=None,
        description="Tool that installed the distribution.",
        examples=["pip", "uv", "conda"],
    )
    local_source: bool = Field(
        default=False,
        description=(
            "The distribution was installed from a source that is not available "
            "elsewhere, for example a local file. A distribution with the same name "
            "and version in a package index can be different."
        ),
        examples=[False],
    )
