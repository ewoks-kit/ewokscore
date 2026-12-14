import json

import pydantic
import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from ewokscore import load_graph
from ewokscore.graph.schema.model import EwoksGraph
from ewokscore.tests.requirements.utils import manager_requirements
from ewokscore.tests.serialization import test_sub_graph as sub_graph
from ewokscore.tests.test_examples import get_graph
from ewokscore.tests.test_examples import graph_names


@pytest.mark.parametrize("graph_name", graph_names())
def test_correct_graphs(graph_name):
    graph, _ = get_graph(graph_name)
    taskgraph = load_graph(graph)

    # This should not raise any error
    _ = EwoksGraph(**taskgraph.dump())
    Draft202012Validator(EwoksGraph.model_json_schema()).validate(
        json.loads(taskgraph.dump(representation="json_string"))
    )


def test_incorrect_graph():
    graph_dict = {
        "graph": {"id": "required"},
        "nodes": [
            {
                "id": "node2",
                "task_type": "klass",  # <-- Typo
                "task_identifier": "dummy",
            },
        ],
        "links": [],
    }
    with pytest.raises(
        pydantic.ValidationError,
        match="1 validation error for EwoksGraph\nnodes.0\n",
    ):
        _ = EwoksGraph(**graph_dict)


def test_class_node_without_identifier():
    graph_dict = {
        "graph": {"id": "required"},
        "nodes": [
            {
                "id": "node2",
                "task_type": "class",
                # Missing task_identifier
            },
        ],
        "links": [],
    }
    with pytest.raises(
        pydantic.ValidationError,
        match="1 validation error for EwoksGraph\nnodes.0.class.task_identifier\n",
    ):
        _ = EwoksGraph(**graph_dict)


def test_generated_node_without_generator():
    graph_dict = {
        "graph": {"id": "required"},
        "nodes": [
            {
                "id": "node2",
                "task_type": "generated",
                "task_identifier": "generator.arg",
                # Missing task_generator
            },
        ],
        "links": [],
    }

    with pytest.raises(
        pydantic.ValidationError,
        match="1 validation error for EwoksGraph\nnodes.0.generated.task_generator\n",
    ):
        _ = EwoksGraph(**graph_dict)


@pytest.mark.parametrize(
    "node",
    [
        {"task_type": "class", "task_identifier": "task1", "task_generator": "gen"},
        {"task_type": "ppfport", "task_identifier": "task1"},
        {"task_type": "generated", "task_generator": "gen"},
        {"task_type": "class", "task_identifier": "task1", "default_inputs": None},
        {"task_type": "class", "task_identifier": ""},
        {"task_type": "graph", "task_identifier": ""},
        {"task_type": "graph", "task_identifier": {}},
        {"task_type": "generated", "task_identifier": "arg", "task_generator": ""},
        {
            "task_type": "class",
            "task_identifier": "task1",
            "default_inputs": [{"name": "", "value": 1}],
        },
        {
            "task_type": "class",
            "task_identifier": "task1",
            "default_inputs": [{"name": -1, "value": 1}],
        },
        {
            "task_type": "class",
            "task_identifier": "task1",
            "default_error_node": True,
            "default_error_attributes": {
                "conditions": [{"source_output": "a", "value": 1}]
            },
        },
    ],
)
def test_invalid_node_attributes(node):
    with pytest.raises(pydantic.ValidationError):
        _ = EwoksGraph(graph={"id": "test"}, nodes=[{"id": "node1", **node}])


@pytest.mark.parametrize(
    "node",
    [
        {"task_type": "class", "task_identifier": "task1"},
        {"task_type": "class", "task_identifier": "task1", "task_generator": ""},
        {"task_type": "method", "task_identifier": "task1"},
        {"task_type": "ppfmethod", "task_identifier": "task1"},
        {"task_type": "ppfmethod", "task_identifier": "task1", "task_generator": ""},
        {"task_type": "script", "task_identifier": "task1"},
        {"task_type": "notebook", "task_identifier": "task1"},
        {"task_type": "graph", "task_identifier": "subgraph.json"},
        {"task_type": "graph", "task_identifier": {"graph": {}}},
        {"task_type": "generated", "task_identifier": "arg", "task_generator": "gen"},
        {"task_type": "ppfport", "task_identifier": ""},
        {"task_type": "ppfport"},
        {
            "task_type": "class",
            "task_identifier": "task1",
            "default_inputs": [{"name": "a", "value": 1}],
        },
    ],
)
def test_valid_node_attributes(node):
    _ = EwoksGraph(graph={"id": "test"}, nodes=[{"id": "node1", **node}])


def test_sub_graph_node_ids():
    """Before and after `load_graph` flattens the sub-graphs."""
    graph_dict = sub_graph.graph(
        sub_graph.subgraph(sub_graph.subsubgraph(sub_graph.subsubsubgraph()))
    )
    taskgraph = load_graph(graph_dict)
    json_schema_validator = Draft202012Validator(EwoksGraph.model_json_schema())

    for graph_dict in (graph_dict, taskgraph.dump()):
        _ = EwoksGraph(**graph_dict)
        json_schema_validator.validate(json.loads(json.dumps(graph_dict)))


def test_graph_without_id():
    assert EwoksGraph(graph={}).graph.id == "notspecified"


@pytest.mark.parametrize(
    "node_id,valid",
    [
        ("a", True),
        (("a", "b"), True),
        (("a", ("b", "c")), True),
        (["a", ["b", "c"]], True),
        ({"a", "b"}, False),
        (("a",), False),
        ("", False),
        (("", "b"), False),
        (0, True),
        ((1, ("b", 2)), True),
        (True, False),
    ],
)
def test_node_id(node_id, valid):
    node = {"id": node_id, "task_type": "class", "task_identifier": "task1"}
    target = {"id": node_id, "name": "a"}
    workflow_input_schema = {"properties": {"a": {"x_ewoks_targets": [target]}}}
    graph = {"id": "test", "workflow_input_schema": workflow_input_schema}
    if valid:
        _ = EwoksGraph(graph=graph, nodes=[node])
    else:
        with pytest.raises(pydantic.ValidationError) as exc_info:
            _ = EwoksGraph(graph=graph, nodes=[node])
        assert {error["loc"][:2] for error in exc_info.value.errors()} == {
            ("graph", "workflow_input_schema"),
            ("nodes", 0),
        }


@pytest.mark.parametrize(
    "graph_attrs,link,error",
    [
        ({}, {"source": "a", "target": "x"}, "node 'x' does not exist"),
        ({}, {"source": "x", "target": "a"}, "node 'x' does not exist"),
        ({}, {"source": "a", "target": "b", "sub_source": "out"}, "sub-node"),
        ({}, {"source": "a", "target": "b", "sub_target": "in"}, "sub-node"),
        ({}, {"source": "a", "target": "b", "sub_target_attributes": {}}, "sub-node"),
        ({"input_nodes": [{"id": "in", "node": "x"}]}, None, "does not exist"),
        (
            {"output_nodes": [{"id": "out", "node": "a", "sub_node": "c"}]},
            None,
            "sub-node",
        ),
    ],
)
def test_node_references(graph_attrs, link, error):
    nodes = [
        {"id": node_id, "task_type": "class", "task_identifier": "task1"}
        for node_id in ("a", "b")
    ]
    links = [link] if link else []
    with pytest.raises(pydantic.ValidationError, match=error):
        _ = EwoksGraph(graph={"id": "test", **graph_attrs}, nodes=nodes, links=links)


def test_duplicate_node_ids():
    nodes = [
        {"id": node_id, "task_type": "class", "task_identifier": "task1"}
        for node_id in ("a", 1, "1", "a")
    ]
    with pytest.raises(
        pydantic.ValidationError, match=r"Node ids are not unique: \['a'\]"
    ):
        _ = EwoksGraph(graph={"id": "test"}, nodes=nodes)


@pytest.mark.parametrize(
    "link_attributes",
    [
        {
            "data_mapping": [{"source_output": "a", "target_input": "b"}],
            "map_all_data": True,
        },
        {"conditions": [{"source_output": "a", "value": 1}], "on_error": True},
        {"data_mapping": [{"source_output": 0, "target_input": "b"}]},
        {"conditions": [{"source_output": 0, "value": 1}]},
    ],
)
def test_invalid_link_attributes(link_attributes):
    graph_dict = {
        "graph": {"id": "required"},
        "nodes": [
            {
                "id": "node1",
                "task_type": "class",
                "task_identifier": "task1",
            },
            {
                "id": "node2",
                "task_type": "class",
                "task_identifier": "task2",
            },
        ],
        "links": [{"source": "task1", "target": "task2", **link_attributes}],
    }

    with pytest.raises(
        pydantic.ValidationError,
        match="1 validation error for EwoksGraph\nlinks.0",
    ):
        _ = EwoksGraph(**graph_dict)


@pytest.mark.parametrize("value", ["else", (1, "else"), ["else"]])
def test_condition_values(value):
    node = {
        "id": "node1",
        "task_type": "class",
        "task_identifier": "task1",
        "conditions_else_value": value,
    }
    link = {
        "source": "node1",
        "target": "node2",
        "conditions": [{"source_output": "a", "value": value}],
    }
    graph = EwoksGraph(
        graph={"id": "test"},
        nodes=[node, {"id": "node2", "task_type": "class", "task_identifier": "task2"}],
        links=[link],
    )
    assert graph.nodes[0].conditions_else_value == value
    assert graph.links[0].conditions[0].value == value


def test_wrong_type_in_schema():
    graph_dict = {
        "graph": {
            "id": "required",
            "workflow_input_schema": {"properties": {"a": {"type": "oo"}}},
        },
        "nodes": [
            {
                "id": "node1",
                "task_type": "class",
                "task_identifier": "task1",
            },
        ],
        "links": [],
    }
    with pytest.raises(SchemaError):
        _ = EwoksGraph(**graph_dict)


@pytest.mark.parametrize(
    "target, valid",
    [({"name": "a"}, True), ({"name": 0}, True), ({}, False), ({"name": ""}, False)],
)
def test_ewoks_target_name(target: dict, valid: bool) -> None:
    graph_dict = {
        "graph": {
            "id": "required",
            "workflow_input_schema": {
                "properties": {"a": {"type": "number", "x_ewoks_targets": [target]}}
            },
        },
        "nodes": [
            {
                "id": "node1",
                "task_type": "class",
                "task_identifier": "task1",
            },
        ],
        "links": [],
    }

    if valid:
        _ = EwoksGraph(**graph_dict)
        return
    with pytest.raises(
        pydantic.ValidationError,
        match="graph.workflow_input_schema.properties.a.x_ewoks_targets.0.name",
    ):
        _ = EwoksGraph(**graph_dict)


def test_wrong_required_inputs():
    graph_dict = {
        "graph": {
            "id": "required",
            "workflow_input_schema": {
                "properties": {"a": {"type": "number"}},
                "required": ["not_a"],
            },
        },
        "nodes": [],
        "links": [],
    }

    with pytest.raises(
        pydantic.ValidationError,
        match="1 validation error for EwoksGraph\ngraph.workflow_input_schema\n",
    ):
        _ = EwoksGraph(**graph_dict)


@pytest.mark.parametrize(
    "requirements",
    [["ewokscore==5.1.0"], manager_requirements("pip-venv")],
    ids=["list", "package-manager"],
)
def test_requirements(requirements):
    _ = EwoksGraph(graph={"id": "test", "requirements": requirements})


def test_requirements_unknown_package_manager():
    requirements = manager_requirements("unknown")
    requirements["unknown"] = "value"
    requirements["manager"]["unknown"] = "value"
    graph = EwoksGraph(graph={"id": "test", "requirements": requirements})
    assert graph.graph.requirements.model_dump(exclude_none=True) == requirements
