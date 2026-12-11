"""JSON schemas of the workflow model (`EwoksGraph`), one file per workflow schema
version. When a final ewokscore release has a schema version, change its file only
if the same workflows stay valid. For example, you can change a description (see
doc/howtoguides/change_schema.rst).

File name: `schema-<schema version>.json`. Schemas 1.0 and 1.1 have no model: their
file is the file of the next schema version without the fields that the next schema
version added.

Save the JSON schema of the latest schema version:

.. code-block:: bash

    python -m ewokscore.tests.graph_schemas
"""

import json
from pathlib import Path

from packaging.version import Version

from ...graph.schema import LATEST_VERSION
from ...graph.schema.model import EwoksGraph

GRAPH_SCHEMAS = Path(__file__).parent


def graph_schema_file(schema_version: Version) -> Path:
    return GRAPH_SCHEMAS / f"schema-{schema_version}.json"


def save_graph_schema() -> None:
    """Save the JSON schema of the workflow model of the latest schema version."""
    filename = graph_schema_file(LATEST_VERSION)
    with open(filename, "w", encoding="utf-8") as fh:
        json.dump(EwoksGraph.model_json_schema(), fh, indent=2, sort_keys=True)
        fh.write("\n")
    print(f"Saved {filename}")
