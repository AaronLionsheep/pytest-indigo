"""
The version map: which Indigo plugin API version added each member and parameter, read from ``api_versions.toml``.

Keys are the coverage audit's member names, such as ``indigo.ServerInfo.waitUntilIdle``, with an optional parameter
name, such as ``indigo.ActionGroupCmds.execute.event_data``.
"""

import tomllib
from dataclasses import dataclass
from importlib import resources
from typing import Any

from semver import Version

FIELDS = ("added", "source", "changed", "note")
REQUIRED = ("added", "source")
VERSION_FIELDS = ("added", "changed")


@dataclass(frozen=True)
class ApiVersion:
    key: str
    added: str
    """The api version that added the member or parameter."""
    source: str
    """The release notes page it came from, or text saying it was checked against a real server."""
    changed: str | None = None
    """The api version that changed it, when that matters."""
    note: str | None = None


def load() -> dict[str, ApiVersion]:
    """The version map that ships with pytest-indigo, by key."""
    text = resources.files("pytest_indigo").joinpath("api_versions.toml").read_text()
    return parse(text)


def parse(text: str) -> dict[str, ApiVersion]:
    """
    Read a version map from TOML text.

    Raises ``ValueError`` naming the entry when a field is missing or unknown, isn't text, or a version doesn't parse.
    """
    entries = {}
    for key, fields in tomllib.loads(text).items():
        if not isinstance(fields, dict):
            raise ValueError(  # noqa: TRY004
                f"{key!r} must be a table with {' and '.join(REQUIRED)}"
            )
        _validate(key, fields)
        entries[key] = ApiVersion(key, **fields)
    return entries


def _validate(key: str, fields: dict[str, Any]) -> None:
    if unknown := sorted(set(fields) - set(FIELDS)):
        raise ValueError(f"{key!r} has unknown fields: {', '.join(unknown)}")
    if missing := [name for name in REQUIRED if name not in fields]:
        raise ValueError(f"{key!r} is missing: {', '.join(missing)}")

    for name, value in fields.items():
        if not isinstance(value, str) or not value:
            raise ValueError(f"{key!r} field {name!r} must be a non-empty string")

    for name in VERSION_FIELDS:
        if name in fields:
            try:
                Version.parse(fields[name], optional_minor_and_patch=True)
            except ValueError:
                raise ValueError(
                    f"{key!r} field {name!r} is not a version: {fields[name]!r}"
                ) from None
