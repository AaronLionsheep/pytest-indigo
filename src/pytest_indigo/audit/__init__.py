"""
Audit how much of Indigo's API the mock covers, by comparing the Indigo stubs with a live ``IndigoMock``.

Run ``python -m pytest_indigo.audit --help`` for the command line.
"""

from pathlib import Path

from pytest_indigo.api_versions import load

from .report import summarize, to_json, to_markdown
from .resolve import (
    AuditResult,
    ClassResult,
    Gate,
    MemberResult,
    ModuleResult,
    Status,
    audit,
)
from .scaffold import Scaffold, ScaffoldError, scaffold
from .stubs import Kind, StubClass, StubMember, StubModule, read_stubs
from .usage import UsageResult, scan
from .usage_report import to_usage_json, to_usage_markdown

DEFAULT_STUBS = Path(__file__).resolve().parents[3] / "indigo-stubs"
"""The stubs in a pytest-indigo checkout. They aren't part of the installed package."""


def run(stubs: Path = DEFAULT_STUBS) -> AuditResult:
    """Audit a fresh ``IndigoMock`` against the stubs at ``stubs``."""
    from pytest_indigo.mock import IndigoMock

    return audit(read_stubs(stubs), IndigoMock(), load())


def run_scaffold(stubs: Path = DEFAULT_STUBS) -> Scaffold:
    """Plan the edits that scaffold a fresh ``IndigoMock`` from the stubs at ``stubs``. Call ``apply()`` to write them."""
    from pytest_indigo.mock import IndigoMock

    mock = IndigoMock()
    return scaffold(stubs, audit(read_stubs(stubs), mock), mock)


def run_usage(paths: list[Path], stubs: Path = DEFAULT_STUBS) -> UsageResult:
    """Scan plugin folders for the Indigo APIs they use, with each API's status in a fresh ``IndigoMock``."""
    from pytest_indigo.mock import IndigoMock

    stub_modules = read_stubs(stubs)
    return scan(paths, stub_modules, audit(stub_modules, IndigoMock()))


__all__ = [
    "DEFAULT_STUBS",
    "AuditResult",
    "ClassResult",
    "Gate",
    "Kind",
    "MemberResult",
    "ModuleResult",
    "Scaffold",
    "ScaffoldError",
    "Status",
    "StubClass",
    "StubMember",
    "StubModule",
    "UsageResult",
    "audit",
    "read_stubs",
    "run",
    "run_scaffold",
    "run_usage",
    "scaffold",
    "scan",
    "summarize",
    "to_json",
    "to_markdown",
    "to_usage_json",
    "to_usage_markdown",
]
