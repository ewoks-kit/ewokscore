import importlib
import json
import logging
import os
from pathlib import Path

import pytest
import yaml

from ..._serialization.common.utils.types import GraphSerializer
from ...bindings import save_graph
from ...graph import load_graph
from ...graph.serialize import locate_workflow
from ..test_examples import get_graph
from ..test_examples import graph_names


@pytest.mark.parametrize("with_ext", [True, False])
@pytest.mark.parametrize("with_representation", [True, False])
@pytest.mark.parametrize("path_format", [str, Path])
def test_graph_discovery_json(with_ext, with_representation, tmp_path, path_format):
    _dump_graph_and_subgraph(tmp_path, "json", with_ext)

    ewoksgraph = load_graph(
        source=path_format("graph"),
        representation="json" if with_representation else None,
        root_dir=path_format(tmp_path),
    )

    assert set(ewoksgraph.graph.nodes) == {"node1", ("node2", "subnode1")}


@pytest.mark.parametrize("with_ext", [True, False])
@pytest.mark.parametrize("with_representation", [True, False])
@pytest.mark.parametrize("path_format", [str, Path])
def test_graph_discovery_yaml(with_ext, with_representation, tmp_path, path_format):
    _dump_graph_and_subgraph(tmp_path, "yaml", with_ext)

    ewoksgraph = load_graph(
        source=path_format("graph"),
        representation="yaml" if with_representation else None,
        root_dir=path_format(tmp_path),
    )

    assert set(ewoksgraph.graph.nodes) == {"node1", ("node2", "subnode1")}


@pytest.mark.parametrize("with_representation", [True, False])
def test_graph_discovery_json_module(with_representation):
    if with_representation:
        source = "ewokscore.tests.examples.loadtest.graph"
        representation = "json_module"
    else:
        source = "graph"
        representation = None

    ewoksgraph = load_graph(
        source=source,
        representation=representation,
        root_module="ewokscore.tests.examples.loadtest",
    )

    assert set(ewoksgraph.graph.nodes) == {"node1", ("node2", "subnode1")}
    assert ewoksgraph.graph.graph["id"] == "ewokscore.tests.examples.loadtest.graph"


def test_locate_workflow_root_dir_and_absolute(tmp_path):
    absolute = str((tmp_path / "graph.json").resolve())
    assert locate_workflow("graph.json", root_dir=tmp_path) == (absolute, None)
    assert locate_workflow(Path("graph.json"), root_dir=tmp_path) == (absolute, None)
    # root_dir wins over root_module
    assert (
        locate_workflow(
            "graph", root_dir=tmp_path, root_module="ewokscore.tests.examples.loadtest"
        )
    ) == (str((tmp_path / "graph").resolve()), None)
    # an absolute path is left unchanged
    assert locate_workflow(absolute, root_dir=tmp_path) == (absolute, None)
    # without a root, the path is relative to the current directory
    assert locate_workflow("graph.json") == (os.path.abspath("graph.json"), None)


def test_locate_workflow_root_module():
    package = importlib.import_module("ewokscore.tests.examples.loadtest")
    assert locate_workflow(
        "graph", root_module="ewokscore.tests.examples.loadtest"
    ) == (
        os.path.abspath(os.path.join(package.__path__[0], "graph")),
        "ewokscore.tests.examples.loadtest",
    )


def test_locate_workflow_warns_on_ignored_root_module(tmp_path, caplog):
    with caplog.at_level(logging.WARNING):
        assert locate_workflow(
            "graph", root_dir=tmp_path, root_module="ewokscore.tests.examples.loadtest"
        ) == (str((tmp_path / "graph").resolve()), None)
    assert "root_module" in caplog.text
    assert "ignored" in caplog.text


@pytest.mark.parametrize("graph_name", graph_names())
@pytest.mark.parametrize("serializer", [None, *GraphSerializer])
def test_graph_save(tmp_path, graph_name, serializer):
    graph_dict, _ = get_graph("demo")
    graph = load_graph(graph_dict, representation="json_dict")
    save_graph(
        graph, destination=tmp_path / f"{graph_name}.json", serializer=serializer
    )
    assert (tmp_path / f"{graph_name}.json").exists()


def _dump_graph_and_subgraph(tmp_path, format, with_ext):
    if format == "yaml":
        dump = yaml.dump

    if format == "json":
        dump = json.dump

    ext = f".{format}" if with_ext else ""
    with open(tmp_path / f"subgraph{ext}", mode="w") as f:
        dump(_SUBGRAPH, f)
    with open(tmp_path / f"graph{ext}", mode="w") as f:
        dump(_GRAPH, f)


_SUBGRAPH = {
    "graph": {
        "id": "subgraph",
        "schema_version": "1.1",
        "input_nodes": [{"id": "in", "node": "subnode1"}],
    },
    "nodes": [
        {
            "id": "subnode1",
            "task_type": "method",
            "task_identifier": "dummy",
            "default_inputs": [
                {"name": "name", "value": "subnode1"},
                {"name": "value", "value": 0},
            ],
        }
    ],
}

_GRAPH = {
    "graph": {"id": "graph", "schema_version": "1.1"},
    "nodes": [
        {
            "id": "node1",
            "task_type": "method",
            "task_identifier": "dummy",
            "default_inputs": [
                {"name": "name", "value": "node1"},
                {"name": "value", "value": 0},
            ],
        },
        {"id": "node2", "task_type": "graph", "task_identifier": "subgraph"},
    ],
    "links": [
        {
            "source": "node1",
            "target": "node2",
            "sub_target": "in",
            "data_mapping": [
                {"target_input": "value", "source_output": "return_value"}
            ],
        }
    ],
}
