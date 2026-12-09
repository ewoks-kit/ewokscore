import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import settings
from hypothesis import strategies
from hypothesis_jsonschema import from_schema
from packaging.version import Version

from ..graph import load_graph
from ..graph.schema import LATEST_VERSION
from ..graph.schema.model import EwoksGraph
from .graph_schemas import GRAPH_SCHEMAS
from .graph_schemas import graph_schema_file

_SAVE_INSTRUCTIONS = (
    "In the ewokscore source tree, with ewokscore installed in development mode, run "
    "'python -m ewokscore.tests.graph_schemas' and commit the file it saves in "
    "src/ewokscore/tests/graph_schemas. For a new schema version: after the "
    "ewokscore release, save workflows in ewoks with the 'Save workflows' GitHub "
    "workflow (see doc/howtoguides/change_schema.rst)."
)


def test_latest_graph_schema() -> None:
    filename = graph_schema_file(LATEST_VERSION)
    assert filename.exists(), (
        f"No JSON schema of the workflow model for schema {LATEST_VERSION}. "
        f"{_SAVE_INSTRUCTIONS}"
    )
    with open(filename, encoding="utf-8") as fh:
        saved_graph_schema = json.load(fh)
    assert EwoksGraph.model_json_schema() == saved_graph_schema, (
        f"The JSON schema of the workflow model differs from {filename.name}. After "
        "a final ewokscore release, the workflows that a schema version accepts must "
        "not change. Such a change goes into a new schema version, with a conversion "
        f"function from the previous version. For other changes: {_SAVE_INSTRUCTIONS}"
    )


_OLDER_GRAPH_SCHEMA_FILES = sorted(
    filename
    for filename in GRAPH_SCHEMAS.glob("schema-*.json")
    if Version(filename.stem.split("-")[1]) < LATEST_VERSION
)


@pytest.mark.parametrize(
    "filename", _OLDER_GRAPH_SCHEMA_FILES, ids=lambda filename: filename.name
)
@settings(deadline=None)
@given(data=strategies.data())
def test_convert_requirements(filename: Path, data: strategies.DataObject) -> None:
    """Requirements of an older schema version are valid after conversion to the
    latest schema version. Schema 1.0 has no requirements."""
    with open(filename, encoding="utf-8") as fh:
        graph_schema = json.load(fh)
    properties = graph_schema["$defs"]["EwoksGraphAttributes"]["properties"]
    graph_attributes = {"id": "test", "schema_version": filename.stem.split("-")[1]}
    if "requirements" in properties:
        requirements_schema = {
            **properties["requirements"],
            "$defs": graph_schema["$defs"],
        }
        graph_attributes["requirements"] = data.draw(from_schema(requirements_schema))
    graph = {"graph": graph_attributes, "nodes": [], "links": []}

    EwoksGraph(**load_graph(graph).dump())
