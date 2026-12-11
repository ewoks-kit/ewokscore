"""Model of a workflow of any schema version, validated as the latest schema version."""

import copy
from typing import Any

from packaging.version import Version
from pydantic import model_validator

from . import LATEST_VERSION
from . import normalize_schema_version
from . import update_workflow_schema
from .models import MODELS
from .models import v1_4


class EwoksGraph(v1_4.EwoksGraph):
    @model_validator(mode="before")
    @classmethod
    def _upgrade(cls, data: Any) -> Any:
        """Convert a workflow of an older schema version to the latest schema version.
        Validate each step with the model of its schema version."""
        if not isinstance(data, dict) or not isinstance(data.get("graph"), dict):
            return data
        schema_version = data["graph"].get("schema_version")
        if schema_version and Version(schema_version) == LATEST_VERSION:
            return data

        workflow = copy.deepcopy(data)
        normalize_schema_version(workflow)
        schema_version = Version(workflow["graph"]["schema_version"])
        while schema_version != LATEST_VERSION:
            if schema_version in MODELS:
                model = MODELS[schema_version].model_validate(workflow)
                workflow = model.model_dump(by_alias=True)
            update_workflow_schema(workflow)
            schema_version = Version(workflow["graph"]["schema_version"])
        return workflow
