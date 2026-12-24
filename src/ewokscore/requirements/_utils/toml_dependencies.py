"""Dependencies of a TOML manifest: `name = spec` entries in which the
specification is a version constraint, an URL or a git reference. Poetry and pixi
use the same syntax.
"""

import json
import logging
from typing import Dict
from typing import List
from typing import Sequence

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
    """Version, URL or git reference of a dependency."""
    if requirement.url:
        reference = _reference(requirement.url)
        items = ", ".join(
            f"{key} = {json.dumps(val)}" for key, val in reference.items()
        )
        return f"{{ {items} }}"
    if requirement.specifier:
        return json.dumps(str(requirement.specifier))
    return '"*"'


def _reference(url: str) -> Dict[str, str]:
    """Fields for a direct reference URL."""
    url, _, fragment = url.partition("#")
    subdirectory = {}
    others = []
    for part in fragment.split("&"):
        key, _, value = part.partition("=")
        if key == "subdirectory":
            subdirectory = {key: value}
        elif part:
            others.append(part)

    if url.startswith("git+"):
        repository, _, revision = url[len("git+") :].rpartition("@")
        if repository:
            return {"git": repository, "rev": revision, **subdirectory}
        return {"git": revision, **subdirectory}

    if others:
        url = f"{url}#{'&'.join(others)}"
    return {"url": url, **subdirectory}
