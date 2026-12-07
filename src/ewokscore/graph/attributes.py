from typing import TYPE_CHECKING

from .schema.model import EwoksGraphAttributes

if TYPE_CHECKING:
    from .taskgraph import TaskGraph


def get_graph_attributes(graph: "TaskGraph") -> EwoksGraphAttributes:
    """Extract the graph attributes of a workflow definition, validated against
    the latest graph schema. Attributes that are not part of the schema are left
    out.

    :raises pydantic.ValidationError: the graph attributes do not follow the schema.
    """
    graph_attrs = graph.dump(representation="json_dict")["graph"]
    return EwoksGraphAttributes(**graph_attrs)
