"""Types of the workflow representation."""

import sys
from dataclasses import dataclass
from typing import Any
from typing import List
from typing import Tuple
from typing import Union

if sys.version_info < (3, 9):
    from typing_extensions import Annotated
else:
    from typing import Annotated

if sys.version_info < (3, 12):
    from typing_extensions import TypeAliasType
else:
    from typing import TypeAliasType

from pydantic import BeforeValidator
from pydantic import Field
from pydantic import GetJsonSchemaHandler
from pydantic import Strict
from pydantic import StrictInt
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema


@dataclass(eq=False)  # Hashable: `Union` hashes its arguments on Python 3.8
class _JsonDiffers:
    """Marks a type whose JSON schema differs from its Python type.

    :param difference: How the JSON value differs from the Python value. It becomes the ``$comment`` of the JSON schema.
    """

    difference: str

    def __get_pydantic_json_schema__(
        self, core_schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        return {**handler(core_schema), "$comment": self.difference}


def _list_to_tuple(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(value)
    return value


NonEmptyStr = Annotated[str, Field(min_length=1)]

# networkx gives an integer id to a node without id.
_GraphNodeIdType = Union[NonEmptyStr, StrictInt]

NodeIdType = TypeAliasType(
    "NodeIdType",
    Union[
        _GraphNodeIdType,
        Annotated[
            Tuple[_GraphNodeIdType, "NodeIdType"],
            Strict(),
            BeforeValidator(_list_to_tuple),  # Accept the JSON form: a list
            _JsonDiffers("A tuple in Python is an array in JSON."),
        ],
    ],
)
"""The id of a node. A node of a sub-graph has the id ``(id of the graph node, id in the sub-graph)``."""

JsonNodeIdType = Union[str, int, List["JsonNodeIdType"]]
"""The JSON form of `NodeIdType`: a tuple is a list."""

# A string is the name of an input. An integer is the position of a positional input.
InputName = Union[NonEmptyStr, Annotated[int, Field(ge=0)]]
