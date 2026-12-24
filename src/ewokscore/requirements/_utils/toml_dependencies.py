"""Dependencies of a TOML manifest: `name = spec` entries in which the
specification is a version constraint, an URL or a git reference. Poetry and pixi
use the same syntax.
"""

import json
import logging
from typing import Dict
from typing import List
from typing import Sequence
from typing import Union

from packaging.requirements import InvalidRequirement
from packaging.requirements import Requirement

logger = logging.getLogger(__name__)


def dependency_lines(requirements: Sequence[str]) -> List[str]:
    """Dependency entries for requirements in PEP 508 format."""
    lines = []
    for requirement in requirements:
        try:
            parsed = Requirement(requirement)
        except InvalidRequirement:
            logger.warning("Skip invalid requirement %r", requirement)
            continue
        lines.append(f"{json.dumps(parsed.name)} = {_specification(parsed)}")
    return lines


def _specification(requirement: Requirement) -> str:
    """Version, URL or git reference of a dependency, with its extras."""
    fields: Dict[str, Union[str, List[str]]]
    if requirement.url:
        fields = _reference(requirement.url)
    else:
        fields = {"version": str(requirement.specifier) or "*"}
        if not requirement.extras:
            return json.dumps(fields["version"])
    if requirement.extras:
        fields["extras"] = sorted(requirement.extras)
    items = ", ".join(f"{key} = {json.dumps(value)}" for key, value in fields.items())
    return f"{{ {items} }}"


def _reference(url: str) -> Dict[str, Union[str, List[str]]]:
    """URL or git reference of a dependency."""
    if not url.startswith("git+"):
        return {"url": url}
    repository, _, revision = url[len("git+") :].rpartition("@")
    if repository:
        return {"git": repository, "rev": revision}
    return {"git": revision}
