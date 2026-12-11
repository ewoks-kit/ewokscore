import pytest

from ..graph import load_graph


def test_graph_link_is_required_conditions1():
    graph = {"id": "test", "schema_version": "1.1"}
    nodes = [
        {"id": "start", "task_type": "method", "task_identifier": "dummy"},
        {"id": "fan", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_false1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_true1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_false2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_true2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "merge", "task_type": "method", "task_identifier": "dummy"},
        {"id": "end", "task_type": "method", "task_identifier": "dummy"},
    ]
    links = [
        {"source": "start", "target": "fan", "map_all_data": True},
        {
            "source": "fan",
            "target": "on_false1",
            "map_all_data": True,
            "conditions": [{"source_output": "result", "value": False}],
        },
        {
            "source": "fan",
            "target": "on_true1",
            "map_all_data": True,
            "conditions": [{"source_output": "result", "value": True}],
        },
        {"source": "on_false1", "target": "on_false2", "map_all_data": True},
        {"source": "on_true1", "target": "on_true2", "map_all_data": True},
        {"source": "on_false2", "target": "merge", "map_all_data": True},
        {"source": "on_true2", "target": "merge", "map_all_data": True},
        {"source": "merge", "target": "end", "map_all_data": True},
    ]
    taskgraph = load_graph({"graph": graph, "nodes": nodes, "links": links})

    assert taskgraph.analysis.link_is_required("start", "fan")
    assert not taskgraph.analysis.link_is_required("fan", "on_false1")
    assert not taskgraph.analysis.link_is_required("fan", "on_true1")
    assert taskgraph.analysis.link_is_required("on_false1", "on_false2")
    assert taskgraph.analysis.link_is_required("on_true1", "on_true2")
    assert not taskgraph.analysis.link_is_required("on_false2", "merge")
    assert not taskgraph.analysis.link_is_required("on_true2", "merge")
    assert not taskgraph.analysis.link_is_required(
        "merge", "end"
    )  # TODO: this should be True because branches merge again


def test_graph_link_is_required_conditions2():
    graph = {"id": "test", "schema_version": "1.1"}
    nodes = [
        {"id": "start", "task_type": "method", "task_identifier": "dummy"},
        {"id": "fan", "task_type": "method", "task_identifier": "dummy"},
        {"id": "always1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_true1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "always2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_true2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "merge", "task_type": "method", "task_identifier": "dummy"},
        {"id": "end_always", "task_type": "method", "task_identifier": "dummy"},
    ]
    links = [
        {"source": "start", "target": "fan", "map_all_data": True},
        {"source": "fan", "target": "always1", "map_all_data": True},
        {
            "source": "fan",
            "target": "on_true1",
            "map_all_data": True,
            "conditions": [{"source_output": "result", "value": True}],
        },
        {"source": "always1", "target": "always2", "map_all_data": True},
        {"source": "on_true1", "target": "on_true2", "map_all_data": True},
        {"source": "always2", "target": "merge", "map_all_data": True},
        {"source": "on_true2", "target": "merge", "map_all_data": True},
        {"source": "merge", "target": "end_always", "map_all_data": True},
    ]
    taskgraph = load_graph({"graph": graph, "nodes": nodes, "links": links})

    assert taskgraph.analysis.link_is_required("start", "fan")
    assert taskgraph.analysis.link_is_required("fan", "always1")
    assert not taskgraph.analysis.link_is_required("fan", "on_true1")
    assert taskgraph.analysis.link_is_required("always1", "always2")
    assert taskgraph.analysis.link_is_required("on_true1", "on_true2")
    assert taskgraph.analysis.link_is_required("always2", "merge")
    assert not taskgraph.analysis.link_is_required("on_true2", "merge")
    assert not taskgraph.analysis.link_is_required(
        "merge", "end_always"
    )  # TODO: this should be True because branches merge again


def test_graph_link_is_required_conditions3():
    graph = {"id": "test", "schema_version": "1.1"}
    nodes = [
        {"id": "required", "task_type": "method", "task_identifier": "dummy"},
        {"id": "metric1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "metric2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "metric3", "task_type": "method", "task_identifier": "dummy"},
        {"id": "metric4", "task_type": "method", "task_identifier": "dummy"},
        {"id": "timeout", "task_type": "method", "task_identifier": "dummy"},
        {"id": "decider", "task_type": "method", "task_identifier": "dummy"},
        {"id": "good", "task_type": "method", "task_identifier": "dummy"},
        {"id": "bad", "task_type": "method", "task_identifier": "dummy"},
    ]
    links = [
        {
            "source": "required",
            "target": "decider",
            "map_all_data": True,
        },
        {
            "source": "metric1",
            "target": "decider",
            "required": False,
            "cache_if_optional": True,
            "data_mapping": [{"source_output": "metric", "target_input": "metric1"}],
        },
        {
            "source": "metric2",
            "target": "decider",
            "required": False,
            "cache_if_optional": True,
            "data_mapping": [{"source_output": "metric", "target_input": "metric2"}],
        },
        {
            "source": "metric3",
            "target": "decider",
            "required": False,
            "cache_if_optional": True,
            "data_mapping": [{"source_output": "metric", "target_input": "metric3"}],
        },
        {
            "source": "metric4",
            "target": "decider",
            "required": False,
            "cache_if_optional": True,
            "data_mapping": [{"source_output": "metric", "target_input": "metric4"}],
        },
        {
            "source": "timeout",
            "target": "decider",
            "required": False,
            "cache_if_optional": True,
            "data_mapping": [{"source_output": "timeout", "target_input": "timeout"}],
        },
        {
            "source": "decider",
            "target": "decider",
            "cache_if_optional": True,
            "data_mapping": [
                {"source_output": "set_disable", "target_input": "disable"}
            ],
            "conditions": [{"source_output": "set_disable", "value": True}],
        },
        {
            "source": "decider",
            "target": "good",
            "data_mapping": [{"source_output": "reason", "target_input": "reason"}],
            "conditions": [{"source_output": "good_enough", "value": True}],
        },
        {
            "source": "decider",
            "target": "bad",
            "data_mapping": [{"source_output": "reason", "target_input": "reason"}],
            "conditions": [{"source_output": "good_enough", "value": False}],
        },
    ]

    taskgraph = load_graph({"graph": graph, "nodes": nodes, "links": links})

    assert taskgraph.analysis.link_is_required("required", "decider")
    assert not taskgraph.analysis.link_is_required("metric1", "decider")
    assert not taskgraph.analysis.link_is_required("metric2", "decider")
    assert not taskgraph.analysis.link_is_required("metric3", "decider")
    assert not taskgraph.analysis.link_is_required("timeout", "decider")
    assert not taskgraph.analysis.link_is_required("decider", "good")
    assert not taskgraph.analysis.link_is_required("decider", "bad")


def test_graph_link_is_required_errors():
    graph = {"id": "test", "schema_version": "1.1"}
    nodes = [
        {"id": "start", "task_type": "method", "task_identifier": "dummy"},
        {"id": "fan", "task_type": "method", "task_identifier": "dummy"},
        {"id": "always1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_true1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_error1", "task_type": "method", "task_identifier": "dummy"},
        {"id": "always2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_true2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "on_error2", "task_type": "method", "task_identifier": "dummy"},
        {"id": "merge", "task_type": "method", "task_identifier": "dummy"},
        {"id": "end_always", "task_type": "method", "task_identifier": "dummy"},
        {"id": "end_on_error", "task_type": "method", "task_identifier": "dummy"},
    ]
    links = [
        {"source": "start", "target": "fan", "map_all_data": True},
        {"source": "fan", "target": "always1", "map_all_data": True},
        {
            "source": "fan",
            "target": "on_true1",
            "map_all_data": True,
            "conditions": [{"source_output": "result", "value": True}],
        },
        {
            "source": "fan",
            "target": "on_error1",
            "map_all_data": True,
            "on_error": True,
        },
        {"source": "always1", "target": "always2", "map_all_data": True},
        {"source": "on_true1", "target": "on_true2", "map_all_data": True},
        {"source": "on_error1", "target": "on_error2", "map_all_data": True},
        {"source": "always2", "target": "merge", "map_all_data": True},
        {"source": "on_true2", "target": "merge", "map_all_data": True},
        {"source": "on_error2", "target": "merge", "map_all_data": True},
        {"source": "merge", "target": "end_always", "map_all_data": True},
        {"source": "on_error2", "target": "end_on_error", "map_all_data": True},
    ]
    taskgraph = load_graph({"graph": graph, "nodes": nodes, "links": links})

    assert taskgraph.analysis.link_is_required("start", "fan")
    assert taskgraph.analysis.link_is_required("fan", "always1")
    assert not taskgraph.analysis.link_is_required("fan", "on_true1")
    assert not taskgraph.analysis.link_is_required("fan", "on_error1")
    assert taskgraph.analysis.link_is_required("always1", "always2")
    assert taskgraph.analysis.link_is_required("on_true1", "on_true2")
    assert taskgraph.analysis.link_is_required("on_error1", "on_error2")
    # `merge` must not wait for `always2` when `fan` fails
    assert not taskgraph.analysis.link_is_required("always2", "merge")
    assert not taskgraph.analysis.link_is_required("on_true2", "merge")
    assert not taskgraph.analysis.link_is_required("on_error2", "merge")
    assert not taskgraph.analysis.link_is_required(
        "merge", "end_always"
    )  # TODO: this should be True because branches merge again
    assert taskgraph.analysis.link_is_required("on_error2", "end_on_error")


@pytest.mark.parametrize(
    "links",
    [
        [("a", "a")],
        [("a", "b"), ("b", "a")],
        [("a", "b"), ("b", "a"), ("b", "c")],
    ],
)
def test_graph_link_is_required_cycle(links):
    nodes = [
        {"id": node_id, "task_type": "method", "task_identifier": "dummy"}
        for node_id in ("a", "b", "c")
    ]
    links = [{"source": source, "target": target} for source, target in links]
    taskgraph = load_graph({"graph": {"id": "test"}, "nodes": nodes, "links": links})

    for link in links:
        assert taskgraph.analysis.link_is_required(link["source"], link["target"])
