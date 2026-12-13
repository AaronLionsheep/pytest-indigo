"""
Check the mock against the stubs for CI: no member may be empty or missing, the mock must enforce the api versions of
``api_versions.toml``, and the committed coverage reports must match a fresh audit, so a pull request that changes
coverage shows the change in its diff.
"""

import difflib
from pathlib import Path

from .report import COMMAND, to_json, to_markdown
from .resolve import AuditResult, Status

REPORTS = ("INDIGO_COVERAGE.md", "INDIGO_COVERAGE.json")
"""The committed reports, next to the stubs folder."""

GAPS = (Status.EMPTY, Status.MISSING)
"""Statuses the check fails on. A member that is not implemented raises, so it can't pass silently."""

DIFF_LINES = 40
"""How many lines of an out-of-date report's diff to show."""


def reports(result: AuditResult, stubs: Path) -> dict[Path, str]:
    """Each report's path and its text, from ``result``."""
    name = f"{stubs.name}/"
    markdown, json = (stubs.parent / report for report in REPORTS)
    return {
        markdown: to_markdown(result, stubs=name),
        json: to_json(result, stubs=name),
    }


def gaps(result: AuditResult) -> list[str]:
    """Every empty or missing member, as ``indigo.Device.name: missing``."""
    return [
        f"{owner.name}.{member.name}: {member.status.value}"
        for owner in [*result.modules, *result.classes]
        for member in owner.members
        if member.status in GAPS
    ]


def version_problems(result: AuditResult) -> list[str]:
    """
    How the mock's api version gates and the version map disagree, as lines to print:

    - a map entry the mock doesn't enforce, unless the mock can't, such as for an enum value
    - a gate whose version differs from the map's
    - a gate the map doesn't list
    - a map key that names nothing in the stubs
    """
    unenforced, different, unlisted = [], [], []
    for owner in [*result.modules, *result.classes]:
        for member in owner.members:
            for gate in member.gates:
                name = f"{owner.name}.{member.name}" + (
                    f".{gate.param}" if gate.param else ""
                )
                if gate.added is None:
                    unlisted.append(f"  {name}: the mock enforces {gate.enforced}")
                elif gate.enforced is None:
                    if gate.reason is None:
                        unenforced.append(f"  {name}: added in {gate.added}")
                elif gate.enforced != gate.added:
                    different.append(
                        f"  {name}: the mock enforces {gate.enforced}, the map says {gate.added}"
                    )

    lines = []
    for problems, message in [
        (
            unenforced,
            "Added by a later API version, but the mock doesn't enforce it. Add `@min_api_version`:",
        ),
        (
            different,
            "The mock enforces a different API version than `api_versions.toml`:",
        ),
        (
            unlisted,
            "The mock enforces an API version that `api_versions.toml` doesn't list. Add it, with its source:",
        ),
        (
            [f"  {key}" for key in result.unknown_versions],
            "`api_versions.toml` names members or parameters that the stubs don't have:",
        ),
    ]:
        if problems:
            lines += [message, *problems]
    return lines


def check(result: AuditResult, stubs: Path) -> list[str]:
    """The check's problems, as lines to print. Empty when it passes."""
    lines = []

    found = gaps(result)
    if found:
        members = "1 member is" if len(found) == 1 else f"{len(found)} members are"
        lines += [
            f"{members} empty or missing. Implement them, or add `@not_implemented` with `{COMMAND} --scaffold`:",
            *[f"  {gap}" for gap in found],
        ]

    lines += version_problems(result)

    for path, text in reports(result, stubs).items():
        if not path.is_file():
            lines += [f"{path.name} is missing. Write it with `{COMMAND} --update`."]
            continue
        committed = path.read_text()
        if committed != text:
            lines += [
                f"{path.name} is out of date. Update it with `{COMMAND} --update` and commit it:",
                *_diff(committed, text, path.name),
            ]

    return lines


def update(result: AuditResult, stubs: Path) -> list[Path]:
    """Write the reports, and return the paths that changed."""
    changed = []
    for path, text in reports(result, stubs).items():
        if not path.is_file() or path.read_text() != text:
            path.write_text(text)
            changed.append(path)
    return changed


def _diff(committed: str, fresh: str, name: str) -> list[str]:
    diff = list(
        difflib.unified_diff(
            committed.splitlines(),
            fresh.splitlines(),
            f"{name} (committed)",
            f"{name} (audit)",
            lineterm="",
        )
    )
    lines = [f"  {line}" for line in diff[:DIFF_LINES]]
    if len(diff) > DIFF_LINES:
        lines.append(f"  ... {len(diff) - DIFF_LINES} more lines")
    return lines
