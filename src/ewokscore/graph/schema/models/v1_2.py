"""Model of workflow schema version 1.2 (ewokscore 5.0.0). Do not change it:
workflows of this schema version exist. Schema 1.2 adds `cache_if_optional` to the
link attributes."""

import sys
from typing import Literal
from typing import Optional
from typing import Sequence
from typing import Union

if sys.version_info < (3, 9):
    from typing_extensions import Annotated
else:
    from typing import Annotated

from pydantic import BaseModel
from pydantic import Field

from . import v1_0
from . import v1_1
from .v1_0 import NodeId
from .v1_0 import TaskIdentifier


class EwoksNodeAttributes(v1_0.EwoksNodeAttributes):
    default_error_attributes: Optional["EwoksLink"] = None


class EwoksLinkAttributes(v1_0.EwoksLinkAttributes):
    cache_if_optional: bool = False


class EwoksLink(EwoksLinkAttributes):
    source: NodeId
    sub_source: Optional[NodeId] = None
    target: NodeId
    sub_target: Optional[NodeId] = None
    sub_target_attributes: Optional[EwoksNodeAttributes] = None


class _EwoksBaseNode(EwoksNodeAttributes):
    id: NodeId
    label: Optional[str] = None


class EwoksTaskNode(_EwoksBaseNode):
    task_type: Literal[
        "class",
        "method",
        "graph",
        "ppfmethod",
        "script",
        "notebook",
    ]
    task_identifier: TaskIdentifier


class GeneratedNode(_EwoksBaseNode):
    task_type: Literal["generated"]
    task_generator: str


class PpfPortNode(_EwoksBaseNode):
    task_type: Literal["ppfport"]


EwoksNode = Annotated[
    Union[EwoksTaskNode, GeneratedNode, PpfPortNode], Field(discriminator="task_type")
]


class EwoksNodeAlias(EwoksNodeAttributes):
    id: NodeId
    node: NodeId
    sub_node: Optional[NodeId] = None
    link_attributes: Optional[EwoksLinkAttributes] = None


class EwoksGraphAttributes(v1_1.EwoksGraphAttributes):
    schema_version: str = "1.2"
    input_nodes: Sequence[EwoksNodeAlias] = []
    output_nodes: Sequence[EwoksNodeAlias] = []


class EwoksGraph(BaseModel):
    graph: EwoksGraphAttributes
    nodes: Sequence[EwoksNode] = []
    links: Sequence[EwoksLink] = []


def from_previous(workflow: dict) -> None:
    """Convert a workflow of schema version 1.1 to 1.2, in place."""
    workflow["graph"]["schema_version"] = "1.2"
