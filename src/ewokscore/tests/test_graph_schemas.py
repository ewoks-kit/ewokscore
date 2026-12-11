import functools
import hashlib
import json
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
from ..graph.schema import get_versions
from ..graph.schema.model import EwoksGraph
from ..graph.schema.models import MODELS


def test_schema_versions_have_models() -> None:
    missing = [
        str(schema_version)
        for schema_version in get_versions()
        if Version("1.0") <= schema_version <= LATEST_VERSION
        and schema_version not in MODELS
    ]
    assert not missing, (
        f"No model for schema versions {missing} in ewokscore.graph.schema.models "
        "(see doc/howtoguides/change_schema.rst)."
    )
    assert issubclass(EwoksGraph, MODELS[LATEST_VERSION])


_FINGERPRINTS = {
    Version("1.0"): "5e6c3baf536b61da",
    Version("1.1"): "1b49af26279ee209",
    Version("1.2"): "7930948ddb83dd3f",
    Version("1.3"): "51d97ce0d46dafb8",
    Version("1.4"): "2278dab81dbed351",
}


@pytest.mark.parametrize("schema_version", sorted(MODELS), ids=str)
def test_model_fingerprint(schema_version: Version) -> None:
    fingerprint = _fingerprint(MODELS[schema_version].model_json_schema())
    assert _FINGERPRINTS.get(schema_version) == fingerprint, (
        f"The model of schema {schema_version} changed: its fingerprint is now "
        f"{fingerprint!r}. After a final ewokscore release, the workflows that a "
        "schema version accepts must not change: put the change in a new schema "
        "version. Otherwise, put the new fingerprint in _FINGERPRINTS (see "
        "doc/howtoguides/change_schema.rst)."
    )


_OLDER_SCHEMA_VERSIONS = sorted(
    schema_version for schema_version in MODELS if schema_version < LATEST_VERSION
)


@pytest.mark.parametrize("schema_version", _OLDER_SCHEMA_VERSIONS, ids=str)
@settings(deadline=None)
@given(data=strategies.data())
def test_convert_workflow(schema_version: Version, data: strategies.DataObject) -> None:
    """A workflow of an older schema version is valid after conversion to the latest
    schema version, unless the rules of the latest schema version reject it."""
    workflow = data.draw(_workflows(schema_version))
    MODELS[schema_version].model_validate(workflow)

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
def _workflows(schema_version: Version) -> strategies.SearchStrategy[dict]:
    """Workflows of the model of `schema_version`. Links and node aliases refer to
    existing nodes."""
    graph_schema = MODELS[schema_version].model_json_schema()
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
        graph = {**draw(attributes), "schema_version": str(schema_version)}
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


def _fingerprint(graph_schema: Any) -> str:
    """Hash of a JSON schema without its descriptions."""
    data = json.dumps(_without_descriptions(graph_schema), sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def _without_descriptions(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _without_descriptions(item)
            for key, item in value.items()
            if not (key == "description" and isinstance(item, str))
        }
    if isinstance(value, list):
        return [_without_descriptions(item) for item in value]
    return value
