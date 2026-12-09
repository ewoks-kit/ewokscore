import functools
import json
from pathlib import Path
from typing import Any
from typing import Tuple

import pytest
from hypothesis import given
from hypothesis import settings
from hypothesis import strategies
from hypothesis_jsonschema import from_schema
from packaging.version import Version
from pydantic import ValidationError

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
def test_convert_workflow(filename: Path, data: strategies.DataObject) -> None:
    """A workflow of an older schema version is valid after conversion to the latest
    schema version, unless the rules of the latest schema version reject it."""
    workflow = data.draw(_workflows(filename))

    try:
        EwoksGraph.model_validate(workflow)
    except ValidationError:
        latest = {
            **workflow,
            "graph": {**workflow["graph"], "schema_version": str(LATEST_VERSION)},
        }
        with pytest.raises(ValidationError):
            EwoksGraph.model_validate(latest)


@functools.lru_cache(maxsize=None)
def _workflows(filename: Path) -> strategies.SearchStrategy[dict]:
    """Workflows that the JSON schema of `filename` describes. Links and node aliases
    refer to existing nodes."""
    graph_schema = json.loads(filename.read_text(encoding="utf-8"))
    definitions = graph_schema["$defs"]
    if "_Property" in definitions:
        # hypothesis-jsonschema cannot resolve the JSON Schema meta-schema that a
        # parameter must satisfy: generate no extra fields.
        del definitions["_Property"]["$ref"]
        definitions["_Property"]["additionalProperties"] = False
    nodes = from_schema(
        _inline(graph_schema["properties"]["nodes"]["items"], definitions)
    )
    links = from_schema(_inline(definitions["EwoksLink"], definitions))
    attributes = from_schema(_inline(definitions["EwoksGraphAttributes"], definitions))
    schema_version = filename.stem.split("-")[1]

    @strategies.composite
    def workflows(draw: strategies.DrawFn) -> dict:
        node_ids = draw(
            strategies.lists(
                strategies.text(min_size=1, max_size=3),
                min_size=1,
                max_size=3,
                unique=True,
            )
        )
        node_id = strategies.sampled_from(node_ids)
        graph = {**draw(attributes), "schema_version": schema_version}
        for alias in graph.get("input_nodes", []) + graph.get("output_nodes", []):
            alias["node"] = draw(node_id)
        for key in ("workflow_input_schema", "workflow_output_schema"):
            parameters = graph.get(key)
            if parameters:
                # The model requires names of existing parameters. The JSON
                # schema cannot describe this.
                parameters["required"] = [
                    name
                    for name in parameters.get("required", [])
                    if name in parameters["properties"]
                ]
        workflow = {
            "graph": graph,
            "nodes": [{**draw(nodes), "id": id_} for id_ in node_ids],
            "links": [
                {**draw(links), "source": draw(node_id), "target": draw(node_id)}
                for _ in range(draw(strategies.integers(0, 3)))
            ],
        }
        return workflow

    return workflows()


def _inline(schema: Any, definitions: dict, path: Tuple[str, ...] = ()) -> Any:
    """Replace references by their definition. A reference that repeats on its path
    matches nothing, because hypothesis-jsonschema cannot generate recursive
    references."""
    if isinstance(schema, dict):
        if "$ref" in schema:
            name = schema["$ref"].split("/")[-1]
            if name in path:
                return {"not": {}}
            return _inline(definitions[name], definitions, path + (name,))
        return {
            key: _inline(value, definitions, path)
            for key, value in schema.items()
            if key != "discriminator"
        }
    if isinstance(schema, list):
        return [_inline(value, definitions, path) for value in schema]
    return schema
