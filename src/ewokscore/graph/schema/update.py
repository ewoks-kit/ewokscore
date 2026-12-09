"""Convert a workflow (`{"graph": ..., "nodes": [...], "links": [...]}`) to the next
schema version, in place."""


def v0_update(workflow: dict) -> None:
    """Outdated version"""
    raise RuntimeError("not supported")


def from_v1_0_to_v1_1(workflow: dict) -> None:
    """This version does not have the requirements field."""
    workflow["graph"]["schema_version"] = "1.1"


def from_v1_1_to_v1_2(workflow: dict) -> None:
    """
    v1.1 does not have the __ewoks_serialize__ field.
    It does not support the following link attributes:
     - `cache_if_not_required`
     - `required` when set explicitly to `False`, ignoring graph analysis
    """
    workflow["graph"]["schema_version"] = "1.2"


def from_v1_2_to_v1_3(workflow: dict) -> None:
    """v1.3 adds `workflow_input_schema` and `workflow_output_schema`"""
    workflow["graph"]["schema_version"] = "1.3"


def from_v1_3_to_v1_4(workflow: dict) -> None:
    """v1.4 allows the requirements of a package manager instead of a list of
    requirements"""
    workflow["graph"]["schema_version"] = "1.4"
