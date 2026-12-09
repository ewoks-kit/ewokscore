"""Model of workflow schema version 1.4. Do not change it after a final ewokscore
release with this schema version: workflows of this schema version exist. Schema 1.4
allows the requirements of a package manager instead of a list of requirements."""

import sys
from collections import Counter
from typing import Any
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
from pydantic import ConfigDict
from pydantic import Field
from pydantic import WithJsonSchema
from pydantic import model_validator

from ...._types import InputName
from ...._types import NodeIdType
from ...._types import NonEmptyStr
from ....requirements._utils._supported import Requirements


class _Target(BaseModel):
    name: InputName
    id: Optional[NodeIdType] = None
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


class EwoksDataMapping(BaseModel):
    # None or "": all outputs
    source_output: Optional[str] = None
    target_input: InputName


class EwoksCondition(BaseModel):
    source_output: NonEmptyStr
    value: Any


class EwoksInput(BaseModel):
    name: InputName
    value: Any


class EwoksNodeAttributes(BaseModel):
    default_inputs: Sequence[EwoksInput] = []
    force_start_node: bool = False
    conditions_else_value: Any = None
    default_error_node: bool = False
    default_error_attributes: Optional["_EwoksErrorLinkAttributes"] = None


class EwoksLinkAttributes(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "allOf": [
                {
                    "anyOf": [
                        {"properties": {"map_all_data": {"const": False}}},
                        {"properties": {"data_mapping": {"maxItems": 0}}},
                    ]
                },
                {
                    "anyOf": [
                        {"properties": {"on_error": {"const": False}}},
                        {"properties": {"conditions": {"maxItems": 0}}},
                    ]
                },
            ]
        }
    )

    data_mapping: Sequence[EwoksDataMapping] = []  # Exclusive with `map_all_data`
    map_all_data: bool = False
    conditions: Sequence[EwoksCondition] = []
    on_error: bool = False
    required: Optional[bool] = None
    cache_if_optional: bool = False

    @property
    def conditional(self) -> bool:
        return self.on_error or bool(self.conditions)

    @model_validator(mode="after")
    def check_mapping_collision(self) -> Self:
        if self.map_all_data and self.data_mapping:
            raise ValueError(
                "map_all_data cannot be used in conjunction with data_mapping. Use one or the other."
            )
        return self

    @model_validator(mode="after")
    def check_condition_collision(self) -> Self:
        if self.on_error and self.conditions:
            raise ValueError(
                "on_error cannot be used in conjunction with conditions. Use one or the other."
            )
        return self


class _EwoksErrorLinkAttributes(EwoksLinkAttributes):
    conditions: Sequence[EwoksCondition] = Field(
        default=[], max_length=0
    )  # `on_error` is forced


class EwoksLink(EwoksLinkAttributes):
    source: NodeIdType
    sub_source: Optional[NodeIdType] = None
    target: NodeIdType
    sub_target: Optional[NodeIdType] = None
    sub_target_attributes: Optional[EwoksNodeAttributes] = None


class _EwoksBaseNode(EwoksNodeAttributes):
    id: NodeIdType
    label: Optional[str] = None
    task_generator: Optional[Literal[""]] = None  # Empty: ewoksweb saves it


class EwoksTaskNode(_EwoksBaseNode):
    task_type: Literal[
        "class",
        "method",
        "ppfmethod",
        "script",
        "notebook",
    ]
    task_identifier: NonEmptyStr


class GraphNode(_EwoksBaseNode):
    task_type: Literal["graph"]
    task_identifier: Union[
        NonEmptyStr,
        # A graph. Pydantic >= 2.11 adds `"additionalProperties": true` to the JSON schema.
        Annotated[
            Dict[str, Any],
            Field(min_length=1),
            WithJsonSchema({"type": "object", "minProperties": 1}),
        ],
    ]  # A file name or a graph


class GeneratedNode(_EwoksBaseNode):
    task_type: Literal["generated"]
    task_identifier: NonEmptyStr
    task_generator: NonEmptyStr


class PpfPortNode(_EwoksBaseNode):
    task_type: Literal["ppfport"]
    task_identifier: Optional[Literal[""]] = None


EwoksNode = Annotated[
    Union[EwoksTaskNode, GraphNode, GeneratedNode, PpfPortNode],
    Field(discriminator="task_type"),
]


class EwoksNodeAlias(BaseModel):
    id: NodeIdType
    node: NodeIdType
    sub_node: Optional[NodeIdType] = None
    link_attributes: Optional[EwoksLinkAttributes] = None


class EwoksGraphAttributes(BaseModel):
    id: str = "notspecified"
    label: Optional[str] = None
    schema_version: str = "1.4"
    requirements: Union[Requirements, Sequence[str]] = []
    input_nodes: Sequence[EwoksNodeAlias] = []
    output_nodes: Sequence[EwoksNodeAlias] = []
    workflow_input_schema: Optional[EwoksParameterSchema] = None
    workflow_output_schema: Optional[EwoksParameterSchema] = None


class EwoksGraph(BaseModel):
    graph: EwoksGraphAttributes
    nodes: Sequence[EwoksNode] = []
    links: Sequence[EwoksLink] = []

    @model_validator(mode="after")
    def check_unique_node_ids(self) -> Self:
        counts = Counter(node.id for node in self.nodes)
        duplicates = [node_id for node_id, count in counts.items() if count > 1]
        if duplicates:
            raise ValueError(f"Node ids are not unique: {duplicates}")
        return self

    @model_validator(mode="after")
    def check_node_references(self) -> Self:
        nodes_by_id = {node.id: node for node in self.nodes}
        for link in self.links:
            name = f"Link {link.source!r} -> {link.target!r}"
            _check_node_reference(
                nodes_by_id, link.source, link.sub_source is not None, name
            )
            _check_node_reference(
                nodes_by_id,
                link.target,
                link.sub_target is not None or link.sub_target_attributes is not None,
                name,
            )
        for alias in [*self.graph.input_nodes, *self.graph.output_nodes]:
            _check_node_reference(
                nodes_by_id,
                alias.node,
                alias.sub_node is not None,
                f"Node alias {alias.id!r}",
            )
        return self


def _check_node_reference(
    nodes_by_id: Dict[NodeIdType, EwoksNode],
    node_id: NodeIdType,
    has_sub_node: bool,
    name: str,
) -> None:
    node = nodes_by_id.get(node_id)
    if node is None:
        raise ValueError(f"{name}: node {node_id!r} does not exist")
    if has_sub_node and node.task_type != "graph":
        raise ValueError(
            f"{name}: node {node_id!r} has task type {node.task_type!r}, "
            "so it cannot have a sub-node"
        )


def from_previous(workflow: dict) -> None:
    """Convert a workflow of schema version 1.3 to 1.4, in place."""
    workflow["graph"]["schema_version"] = "1.4"
    # Schema 1.4 does not allow `default_inputs=None`.
    attributes = [
        *workflow.get("nodes", []),
        *(link.get("sub_target_attributes") for link in workflow.get("links", [])),
        *workflow["graph"].get("input_nodes", []),
        *workflow["graph"].get("output_nodes", []),
    ]
    for item in attributes:
        if item and item.get("default_inputs", 0) is None:
            del item["default_inputs"]
