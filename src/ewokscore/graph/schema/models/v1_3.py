"""Model of workflow schema version 1.3 (ewokscore 5.1.0rc6). Do not change it:
workflows of this schema version exist. Schema 1.3 adds `workflow_input_schema` and
`workflow_output_schema`. The default error attributes of a node are link attributes,
not a link."""

import sys
from typing import Dict
from typing import List
from typing import Literal
from typing import Optional
from typing import Sequence
from typing import Union

if sys.version_info < (3, 9):
    from typing_extensions import Annotated
else:
    from typing import Annotated

if sys.version_info < (3, 11):
    from typing_extensions import Self
else:
    from typing import Self

from jsonschema import Draft202012Validator
from pydantic import BaseModel
from pydantic import Field
from pydantic import model_validator

from . import v1_2
from .v1_0 import NodeId
from .v1_0 import TaskIdentifier
from .v1_2 import EwoksLinkAttributes


class _Target(BaseModel):
    name: str
    id: Union[str, int, None] = None
    label: Optional[str] = None
    task_identifier: Optional[str] = None
    all: bool = False


class _Property(
    BaseModel,
    extra="allow",
    json_schema_extra={"$ref": "https://json-schema.org/draft/2020-12/schema"},
):
    x_ewoks_targets: List[_Target] = Field(default_factory=list)


class EwoksParameterSchema(BaseModel, extra="forbid"):
    schema_url: Literal["https://json-schema.org/draft/2020-12/schema"] = Field(
        default="https://json-schema.org/draft/2020-12/schema",
        alias="$schema",
    )

    type: Literal["object"] = "object"

    properties: Dict[str, _Property]
    required: List[str] = Field(
        default_factory=list, json_schema_extra={"uniqueItems": True}
    )

    additionalProperties: Literal[False] = False

    @model_validator(mode="after")
    def validate_json_schema(self) -> Self:
        schema_dict = self.model_dump(by_alias=True)

        # validates that the structure is a valid JSON Schema
        Draft202012Validator.check_schema(schema_dict)

        return self

    @model_validator(mode="after")
    def validate_required(self) -> Self:
        missing = set(self.required) - self.properties.keys()
        if missing:
            raise ValueError(
                f"'required' contains unknown properties: {sorted(missing)}"
            )
        return self


class EwoksNodeAttributes(v1_2.EwoksNodeAttributes):
    default_error_attributes: Optional[EwoksLinkAttributes] = None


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


class EwoksGraphAttributes(v1_2.EwoksGraphAttributes):
    schema_version: str = "1.3"
    input_nodes: Sequence[EwoksNodeAlias] = []
    output_nodes: Sequence[EwoksNodeAlias] = []
    workflow_input_schema: Optional[EwoksParameterSchema] = None
    workflow_output_schema: Optional[EwoksParameterSchema] = None


class EwoksGraph(BaseModel):
    graph: EwoksGraphAttributes
    nodes: Sequence[EwoksNode] = []
    links: Sequence[EwoksLink] = []


def from_previous(workflow: dict) -> None:
    """Convert a workflow of schema version 1.2 to 1.3, in place."""
    workflow["graph"]["schema_version"] = "1.3"
