"""Model of workflow schema version 1.0 (ewokscore 0.1 to 0.9). Do not change it:
workflows of this schema version exist. Ewokscore 0 had no model: this is the model
of schema 1.1 without `requirements`.
"""

import sys
from typing import Any
from typing import Dict
from typing import Hashable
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


from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import WithJsonSchema
from pydantic import model_validator

# The task identifier of a graph node can be a graph.
TaskIdentifier = Union[str, Dict[str, Any]]

# A sub-graph node gets a tuple id: Union[Tuple[str, "Id"], str]
NodeId = Annotated[Hashable, WithJsonSchema({"type": "string"})]

# The name of a positional input is an integer.
_InputOutputName = Annotated[Hashable, WithJsonSchema({"type": ["string", "integer"]})]


class EwoksDataMapping(BaseModel):
    source_output: Optional[_InputOutputName] = None
    target_input: _InputOutputName


# A list or dict is not hashable. A value that JSON cannot represent is pickled.
# Pydantic < 2.11 writes the default of a field into a `WithJsonSchema` dict that
# other fields share: use `json_schema_extra`.
_NOT_LIST_OR_DICT = {"not": {"type": ["array", "object"]}}


class EwoksCondition(BaseModel):
    source_output: _InputOutputName
    value: Hashable = Field(json_schema_extra=_NOT_LIST_OR_DICT)


class EwoksInput(BaseModel):
    name: Union[str, int]
    value: Any


class EwoksNodeAttributes(BaseModel):
    default_inputs: Optional[Sequence[EwoksInput]] = None
    force_start_node: bool = False
    conditions_else_value: Hashable = Field(
        default=None, json_schema_extra=_NOT_LIST_OR_DICT
    )
    default_error_node: bool = False
    default_error_attributes: Optional["EwoksLink"] = None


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


class EwoksGraphAttributes(BaseModel):
    id: str
    label: Optional[str] = None
    schema_version: str = "1.0"
    input_nodes: Sequence[EwoksNodeAlias] = []
    output_nodes: Sequence[EwoksNodeAlias] = []


class EwoksGraph(BaseModel):
    graph: EwoksGraphAttributes
    nodes: Sequence[EwoksNode] = []
    links: Sequence[EwoksLink] = []
