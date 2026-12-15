import networkx


def v0_update(graph: networkx.DiGraph) -> None:
    """Outdated version"""
    raise RuntimeError("not supported")


def from_v1_0_to_v1_1(graph: networkx.DiGraph) -> None:
    """This version does not have the requirements field."""
    graph.graph["schema_version"] = "1.1"


def from_v1_1_to_v1_2(graph: networkx.DiGraph) -> None:
    """
    v1.1 does not have the __ewoks_serialize__ field.
    It does not support the following link attributes:
     - `cache_if_not_required`
     - `required` when set explicitly to `False`, ignoring graph analysis
    """
    graph.graph["schema_version"] = "1.2"


def from_v1_2_to_v1_3(graph: networkx.DiGraph) -> None:
    """v1.3 adds `workflow_input_schema` and `workflow_output_schema`"""
    graph.graph["schema_version"] = "1.3"


def from_v1_3_to_v1_4(graph: networkx.DiGraph) -> None:
    """v1.4 allows the requirements of a package manager instead of a list of
    requirements"""
    graph.graph["schema_version"] = "1.4"


def from_v1_4_to_v1_5(graph: networkx.DiGraph) -> None:
    """v1.5 groups the runtime, the bootstrap distributions and the distributions
    of each language under one key per language: for python the key is `python`."""
    requirements = graph.graph.get("requirements")
    if isinstance(requirements, dict):
        python = requirements.setdefault("python", dict())
        if "distributions" in requirements:
            python["distributions"] = requirements.pop("distributions")
        bootstrap = requirements.pop("bootstrap", None)
        if isinstance(bootstrap, dict):
            python["bootstrap"] = bootstrap.get("distributions", dict())
    graph.graph["schema_version"] = "1.5"
