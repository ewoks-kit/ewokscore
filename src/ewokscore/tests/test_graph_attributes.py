import pydantic
import pytest

from ewokscore import load_graph
from ewokscore.graph.attributes import get_graph_attributes
from ewokscore.graph.schema import LATEST_VERSION
from ewokscore.tests.test_examples import get_graph
from ewokscore.tests.test_examples import graph_names


@pytest.mark.parametrize("graph_name", graph_names())
def test_get_graph_attributes_of_examples(graph_name):
    graph, _ = get_graph(graph_name)
    taskgraph = load_graph(graph)

    attrs = get_graph_attributes(taskgraph)

    assert attrs.id == taskgraph.graph_id
    assert attrs.schema_version == str(LATEST_VERSION)


def test_get_graph_attributes():
    graph = {
        "graph": {
            "id": "workflow",
            "label": "My workflow",
            "schema_version": "1.3",
            "requirements": ["ewokscore"],
            "input_nodes": [{"id": "in", "node": "task"}],
            "output_nodes": [{"id": "out", "node": "task"}],
            "not_in_schema": "dropped",
        },
        "nodes": [
            {
                "id": "task",
                "task_type": "method",
                "task_identifier": "ewokscore.tests.examples.tasks.simplemethods.add",
            }
        ],
    }

    attrs = get_graph_attributes(load_graph(graph))

    assert attrs.id == "workflow"
    assert attrs.label == "My workflow"
    assert attrs.schema_version == str(LATEST_VERSION)
    assert attrs.requirements == ["ewokscore"]
    assert [alias.id for alias in attrs.input_nodes] == ["in"]
    assert [alias.id for alias in attrs.output_nodes] == ["out"]
    assert attrs.workflow_input_schema is None
    assert attrs.workflow_output_schema is None
    assert "not_in_schema" not in attrs.model_dump()


def test_get_graph_attributes_without_id():
    attrs = get_graph_attributes(load_graph({"graph": {}, "nodes": []}))
    assert attrs.id == "notspecified"


def test_get_graph_attributes_invalid():
    graph = {"graph": {"id": "workflow", "requirements": 1}, "nodes": []}
    with pytest.raises(pydantic.ValidationError):
        get_graph_attributes(load_graph(graph))
