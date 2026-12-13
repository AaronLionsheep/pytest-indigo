from dataclasses import replace
from pathlib import Path

import pytest

from pytest_indigo.audit.check import (
    DIFF_LINES,
    REPORTS,
    check,
    gaps,
    reports,
    update,
    version_problems,
)
from pytest_indigo.audit.report import to_json, to_markdown
from pytest_indigo.audit.resolve import (
    AuditResult,
    ClassResult,
    Gate,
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


# MARK: version_problems()
def gated(*gates: Gate, unknown: list[str] | None = None) -> AuditResult:
    """A class member with ``gates``, and a module member with the first gate."""
    return AuditResult(
        modules=[
            ModuleResult(
                "indigo.utils",
                present=True,
                members=[
                    replace(member("run", Status.IMPLEMENTED), gates=gates[:1]),
                ],
            )
        ],
        classes=[
            ClassResult(
                "indigo.Device",
                runtime=object,
                via="indigo.Device",
                members=[replace(member("go", Status.IMPLEMENTED), gates=gates)],
            )
        ],
        unknown_versions=unknown or [],
    )


class TestVersionProblems:
    def test_none(self):
        assert version_problems(result(Status.IMPLEMENTED)) == []

    def test_enforced_gates_pass(self):
        assert (
            version_problems(
                gated(Gate(None, "3.7", "3.7"), Gate("event_data", "3.8", "3.8"))
            )
            == []
        )

    def test_not_enforceable_passes(self):
        assert version_problems(gated(Gate(None, "3.0", None, "An enum."))) == []

    def test_map_entry_the_mock_does_not_enforce(self):
        assert version_problems(gated(Gate(None, "3.7", None))) == [
            "Added by a later API version, but the mock doesn't enforce it. Add `@min_api_version`:",
            "  indigo.utils.run: added in 3.7",
            "  indigo.Device.go: added in 3.7",
        ]

    def test_parameter_the_mock_does_not_enforce(self):
        assert "  indigo.Device.go.event_data: added in 3.7" in version_problems(
            gated(Gate("event_data", "3.7", None))
        )

    def test_gate_with_a_different_version(self):
        assert version_problems(gated(Gate(None, "3.7", "3.6"))) == [
            "The mock enforces a different API version than `api_versions.toml`:",
            "  indigo.utils.run: the mock enforces 3.6, the map says 3.7",
            "  indigo.Device.go: the mock enforces 3.6, the map says 3.7",
        ]

    def test_gate_the_map_does_not_list(self):
        lines = version_problems(gated(Gate("level", None, "2.4")))

        assert lines[0] == (
            "The mock enforces an API version that `api_versions.toml` doesn't list. Add it, with its source:"
        )
        assert "  indigo.Device.go.level: the mock enforces 2.4" in lines

    def test_map_key_the_stubs_do_not_have(self):
        assert version_problems(
            gated(unknown=["indigo.Nope.x", "indigo.Device.go.nope"])
        ) == [
            "`api_versions.toml` names members or parameters that the stubs don't have:",
            "  indigo.Nope.x",
            "  indigo.Device.go.nope",
        ]

    def test_every_problem_is_reported(self):
        lines = version_problems(
            gated(Gate(None, "3.7", None), Gate("a", "1.0", "2.0"), unknown=["x"])
        )

        assert sum(line.endswith(":") for line in lines) == 3

    def test_check_includes_them(self, stubs):
        update(passing_result := gated(Gate(None, "3.7", None)), stubs)

        problems = check(passing_result, stubs)

        assert problems[0].startswith("Added by a later API version")
