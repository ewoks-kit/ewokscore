"""The source of an installed distribution is in `direct_url.json`. These tests fail
when the specification of that file has something that ewokscore does not know:
https://packaging.python.org/en/latest/specifications/direct-url-data-structure/

Pytest does not collect this file by default because it needs internet access and a new
specification makes it fail. Run it with

    pytest --pyargs ewokscore.tests.requirements.check_direct_url_spec
"""

import json
import urllib.request
from typing import Any
from typing import Iterator

_SCHEMA_URL = "https://raw.githubusercontent.com/pypa/packaging.python.org/main/extra/specifications/schemas/direct-url.schema.json"

_SUPPORTED = {
    "url",
    "subdirectory",
    "dir_info",
    "archive_info",
    "hash",
    "hashes",
    "vcs_info",
    "vcs",
    "commit_id",
    "requested_revision",
}

_IGNORED = {
    "editable": "an editable install is reproduced as a normal install",
    "resolved_revision": "the commit is sufficient",
}

_VCS_SYSTEMS = {"git", "hg", "svn", "bzr"}


def test_direct_url_schema() -> None:
    with urllib.request.urlopen(_SCHEMA_URL, timeout=30) as response:  # noqa: S310
        schema = json.load(response)

    properties = set(_values(schema, "properties"))
    assert properties == _SUPPORTED | set(_IGNORED)
    assert set(_values(schema, "enum")) == _VCS_SYSTEMS


def _values(schema: Any, keyword: str) -> Iterator[str]:
    """Items of all occurrences of a JSON schema keyword."""
    if isinstance(schema, dict):
        yield from schema.get(keyword, [])
        schema = list(schema.values())
    if isinstance(schema, list):
        for item in schema:
            yield from _values(item, keyword)
