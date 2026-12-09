"""Model of workflow schema version 1.1 (ewokscore 0.10 to 4). Do not change it:
workflows of this schema version exist. Schema 1.1 adds the `requirements` graph
attribute. Ewokscore 4 had no model: this is the model of schema 1.2 without
`cache_if_optional`.
"""

from typing import Sequence

from pydantic import BaseModel

from . import v1_0
from .v1_0 import EwoksLink
from .v1_0 import EwoksNode


class EwoksGraphAttributes(v1_0.EwoksGraphAttributes):
    schema_version: str = "1.1"
    requirements: Sequence[str] = []


class EwoksGraph(BaseModel):
    graph: EwoksGraphAttributes
    nodes: Sequence[EwoksNode] = []
    links: Sequence[EwoksLink] = []


def from_previous(workflow: dict) -> None:
    """Convert a workflow of schema version 1.0 to 1.1, in place."""
    workflow["graph"]["schema_version"] = "1.1"
