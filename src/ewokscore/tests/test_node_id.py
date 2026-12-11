import pytest

from ewokscore import execute_graph
from ewokscore.node import node_id_as_string


@pytest.mark.parametrize(
    "node_id,expected",
    [("a", "a"), (12, "12"), (("a", (0, "b")), "a:0:b")],
)
def test_node_id_as_string(node_id, expected):
    assert node_id_as_string(node_id) == expected


def test_execute_node_without_id():
    graph = {
        "graph": {"id": "test"},
        "nodes": [
            {
                "task_type": "method",
                "task_identifier": "builtins.len",
                "default_inputs": [{"name": 0, "value": [1, 2]}],
            }
        ],
    }
    assert execute_graph(graph) == {"return_value": 2}
