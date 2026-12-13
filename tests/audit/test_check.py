from pathlib import Path

import pytest

from pytest_indigo.audit.check import (
    DIFF_LINES,
    REPORTS,
    check,
    gaps,
    reports,
    update,
)
from pytest_indigo.audit.report import to_json, to_markdown
from pytest_indigo.audit.resolve import (
    AuditResult,
    ClassResult,
    MemberResult,
    ModuleResult,
    Status,
)
from pytest_indigo.audit.stubs import Kind


def member(name: str, status: Status) -> MemberResult:
    return MemberResult(name, Kind.METHOD, status)


def result(*statuses: Status) -> AuditResult:
    """A module member and a class member per status."""
    return AuditResult(
        modules=[
            ModuleResult(
                "indigo",
                present=True,
                members=[member(f"run_{s.value}", s) for s in statuses],
            )
        ],
        classes=[
            ClassResult(
                "indigo.Device",
                runtime=object,
                via="indigo.Device",
                members=[member(s.value, s) for s in statuses],
            )
        ],
    )


@pytest.fixture()
def stubs(tmp_path: Path) -> Path:
    path = tmp_path / "indigo-stubs"
    path.mkdir()
    return path


@pytest.fixture()
def passing() -> AuditResult:
    return result(
        Status.IMPLEMENTED,
        Status.PARTIAL,
        Status.NOT_IMPLEMENTED,
        Status.NOT_IN_INDIGO,
    )


class TestReports:
    def test_paths_and_text(self, passing, stubs):
        assert reports(passing, stubs) == {
            stubs.parent / "INDIGO_COVERAGE.md": to_markdown(
                passing, stubs="indigo-stubs/"
            ),
            stubs.parent / "INDIGO_COVERAGE.json": to_json(
                passing, stubs="indigo-stubs/"
            ),
        }
        assert REPORTS == ("INDIGO_COVERAGE.md", "INDIGO_COVERAGE.json")


class TestGaps:
    def test_none(self, passing):
        assert gaps(passing) == []

    def test_empty_and_missing_members(self):
        found = gaps(result(Status.IMPLEMENTED, Status.EMPTY, Status.MISSING))

        assert found == [
            "indigo.run_empty: empty",
            "indigo.run_missing: missing",
            "indigo.Device.empty: empty",
            "indigo.Device.missing: missing",
        ]


class TestCheck:
    def test_passes(self, passing, stubs):
        update(passing, stubs)

        assert check(passing, stubs) == []

    def test_one_gap(self, stubs):
        audit = AuditResult(
            modules=[ModuleResult("indigo", True, [member("run", Status.EMPTY)])],
            classes=[],
        )
        update(audit, stubs)

        assert check(audit, stubs) == [
            (
                "1 member is empty or missing. Implement them, or add `@not_implemented` with "
                "`python -m pytest_indigo.audit --scaffold`:"
            ),
            "  indigo.run: empty",
        ]

    def test_several_gaps(self, stubs):
        audit = result(Status.EMPTY, Status.MISSING)
        update(audit, stubs)

        assert check(audit, stubs)[0].startswith("4 members are empty or missing.")

    def test_missing_reports(self, passing, stubs):
        assert check(passing, stubs) == [
            "INDIGO_COVERAGE.md is missing. Write it with `python -m pytest_indigo.audit --update`.",
            "INDIGO_COVERAGE.json is missing. Write it with `python -m pytest_indigo.audit --update`.",
        ]

    def test_out_of_date_report(self, passing, stubs):
        update(passing, stubs)
        json = stubs.parent / "INDIGO_COVERAGE.json"
        json.write_text(json.read_text().replace('"total": 8', '"total": 9'))

        problems = check(passing, stubs)

        assert problems[0] == (
            "INDIGO_COVERAGE.json is out of date. Update it with `python -m pytest_indigo.audit --update` "
            "and commit it:"
        )
        assert "  --- INDIGO_COVERAGE.json (committed)" in problems
        assert "  +++ INDIGO_COVERAGE.json (audit)" in problems
        assert '  -    "total": 9,' in problems
        assert '  +    "total": 8,' in problems

    def test_long_diff_is_cut_short(self, passing, stubs):
        update(passing, stubs)
        markdown = stubs.parent / "INDIGO_COVERAGE.md"
        markdown.write_text("")

        problems = check(passing, stubs)
        diff = problems[1:]

        assert len(diff) == DIFF_LINES + 1
        assert diff[-1].startswith("  ... ")
        assert diff[-1].endswith(" more lines")


class TestUpdate:
    def test_writes_missing_reports(self, passing, stubs):
        changed = update(passing, stubs)

        assert changed == [stubs.parent / name for name in REPORTS]
        assert check(passing, stubs) == []

    def test_only_writes_changed_reports(self, passing, stubs):
        update(passing, stubs)
        (stubs.parent / "INDIGO_COVERAGE.md").write_text("old")

        assert update(passing, stubs) == [stubs.parent / "INDIGO_COVERAGE.md"]
        assert update(passing, stubs) == []
