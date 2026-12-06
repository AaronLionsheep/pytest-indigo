import json

import pytest

from pytest_indigo.audit.report import (
    WORD_JOINER,
    coverage,
    summarize,
    to_json,
    to_markdown,
)
from pytest_indigo.audit.resolve import (
    AuditResult,
    ClassResult,
    MemberResult,
    ModuleResult,
    Status,
)
from pytest_indigo.audit.stubs import Kind


class Runtime: ...


def member(name: str, status: Status, kind: Kind = Kind.METHOD) -> MemberResult:
    return MemberResult(name, kind, status)


@pytest.fixture()
def result() -> AuditResult:
    return AuditResult(
        modules=[
            ModuleResult(
                "indigo",
                present=True,
                members=[member("run", Status.IMPLEMENTED)],
            ),
            ModuleResult(
                "indigo.utils",
                present=False,
                members=[member("helper", Status.MISSING)],
            ),
        ],
        classes=[
            ClassResult(
                "indigo.Device",
                Runtime,
                "indigo.Device",
                [
                    member("name", Status.IMPLEMENTED, Kind.PROPERTY),
                    member("todo", Status.NOT_IMPLEMENTED),
                    member("partial", Status.PARTIAL),
                    member("empty", Status.EMPTY),
                ],
            ),
            ClassResult(
                "indigo.BaseElem",
                Runtime,
                "base of indigo.Device",
                [member("id", Status.IMPLEMENTED, Kind.ATTRIBUTE)],
            ),
            ClassResult("indigo.Gone", None, None, [member("x", Status.MISSING)]),
            ClassResult(
                "indigo.PluginBase.Thread", Runtime, "nested in indigo.PluginBase", []
            ),
        ],
    )


# MARK: summarize()
class TestSummarize:
    def test_counts_every_status(self):
        summary = summarize(
            [
                member("a", Status.IMPLEMENTED),
                member("b", Status.IMPLEMENTED),
                member("c", Status.PARTIAL),
                member("d", Status.NOT_IMPLEMENTED),
                member("e", Status.EMPTY),
                member("f", Status.MISSING),
            ]
        )

        assert summary == {
            "total": 6,
            "missing": 1,
            "empty": 1,
            "not_implemented": 1,
            "partial": 1,
            "implemented": 2,
            "coverage": 0.3333,
        }

    def test_no_members_is_fully_covered(self):
        summary = summarize([])

        assert summary["total"] == 0
        assert summary["coverage"] == 1.0

    def test_all_implemented(self):
        assert summarize([member("a", Status.IMPLEMENTED)])["coverage"] == 1.0

    def test_none_implemented(self):
        assert summarize([member("a", Status.MISSING)])["coverage"] == 0.0


# MARK: coverage()
class TestCoverage:
    @staticmethod
    def of(implemented: int, total: int) -> str:
        """The coverage text, without the word joiners between the squares."""
        text = coverage({"total": total, "implemented": implemented})
        return text.replace(WORD_JOINER, "")

    @pytest.mark.parametrize(
        ("implemented", "total", "expected"),
        [
            (4, 4, "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100%"),
            (99, 100, "🟩🟩🟩🟩🟩🟩🟩🟩🟩⬜ 99%"),
            (80, 100, "🟩🟩🟩🟩🟩🟩🟩🟩⬜⬜ 80%"),
            (79, 100, "🟨🟨🟨🟨🟨🟨🟨⬜⬜⬜ 79%"),
            (25, 100, "🟨🟨⬜⬜⬜⬜⬜⬜⬜⬜ 25%"),
            (24, 100, "🟥🟥⬜⬜⬜⬜⬜⬜⬜⬜ 24%"),
            (1, 31, "🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 3%"),
            (0, 5, "🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0%"),
        ],
    )
    def test_levels(self, implemented, total, expected):
        assert self.of(implemented, total) == expected

    def test_rounds_down_so_only_full_coverage_shows_100(self):
        assert self.of(999, 1000) == "🟩🟩🟩🟩🟩🟩🟩🟩🟩⬜ 99%"

    def test_first_square_always_shows_the_colour(self):
        assert self.of(0, 5).startswith("🟥⬜")

    def test_no_members_is_fully_covered(self):
        assert self.of(0, 0) == "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100%"

    def test_squares_are_joined_so_the_bar_cannot_wrap(self):
        bar = coverage({"total": 5, "implemented": 0}).split(" ")[0]

        assert bar == WORD_JOINER.join("🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜")


# MARK: to_json()
class TestToJson:
    def test_ends_with_newline(self, result):
        assert to_json(result, stubs="indigo-stubs/").endswith("}\n")

    def test_structure(self, result):
        data = json.loads(to_json(result, stubs="indigo-stubs/"))

        assert list(data) == ["stubs", "summary", "modules", "classes"]
        assert data["stubs"] == "indigo-stubs/"
        assert data["summary"]["total"] == 8
        assert data["summary"]["implemented"] == 3

    def test_modules(self, result):
        data = json.loads(to_json(result, stubs="indigo-stubs/"))

        assert data["modules"] == [
            {
                "name": "indigo",
                "present": True,
                "members": [{"name": "run", "kind": "method", "status": "implemented"}],
            },
            {
                "name": "indigo.utils",
                "present": False,
                "members": [{"name": "helper", "kind": "method", "status": "missing"}],
            },
        ]

    def test_classes(self, result):
        data = json.loads(to_json(result, stubs="indigo-stubs/"))
        device, base, gone, thread = data["classes"]

        assert device["name"] == "indigo.Device"
        assert device["runtime"] == f"{__name__}.Runtime"
        assert device["via"] == "indigo.Device"
        assert [m["status"] for m in device["members"]] == [
            "implemented",
            "not_implemented",
            "partial",
            "empty",
        ]
        assert device["members"][0]["kind"] == "property"
        assert base["via"] == "base of indigo.Device"
        assert base["members"][0]["kind"] == "attribute"
        assert gone["runtime"] is None
        assert gone["via"] is None
        assert thread["members"] == []


# MARK: to_markdown()
class TestToMarkdown:
    @pytest.fixture()
    def lines(self, result) -> list[str]:
        """The report's lines, without the word joiners in the bars, so expectations stay readable."""
        text = to_markdown(result, stubs="indigo-stubs/")
        return text.replace(WORD_JOINER, "").splitlines()

    def test_ends_with_single_newline(self, result):
        text = to_markdown(result, stubs="indigo-stubs/")

        assert text.endswith("No public members.\n")
        assert not text.endswith("\n\n")

    def test_intro(self, lines):
        assert lines[0] == "# Indigo API coverage"
        assert lines[2] == (
            "Generated by `python -m pytest_indigo.audit` from the stubs in "
            "`indigo-stubs/`. Don't edit it by hand."
        )

    def test_legend(self, lines):
        start = lines.index("Coverage is the share of members that are implemented:")

        assert lines[start + 2 : start + 6] == [
            "- 🟩 Mostly covered: 80% or more",
            "- 🟨 Partially covered: 25% to 79%",
            "- 🟥 Poorly or not covered: below 25%",
            "",
        ]

    def test_status_table(self, lines):
        start = lines.index("## Summary") + 2

        assert lines[start : start + 9] == [
            "| Status | Members |",
            "|---|---:|",
            "| Implemented | 3 |",
            "| Partial | 1 |",
            "| Not implemented | 1 |",
            "| Empty | 1 |",
            "| Missing | 2 |",
            "| **Total** | **8** |",
            "",
        ]

    def test_summary_table(self, lines):
        start = lines.index("| Name | Coverage | Implemented |")

        assert lines[start : start + 7] == [
            "| Name | Coverage | Implemented |",
            "|---|---|---:|",
            "| **Total** | 🟨🟨🟨⬜⬜⬜⬜⬜⬜⬜ 37% | 3 / 8 |",
            "| [`indigo`](#indigo) | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% | 1 / 1 |",
            "| [`indigo.utils`](#indigoutils) | 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0% | 0 / 1 |",
            "| [`indigo.Device`](#indigodevice) | 🟨🟨⬜⬜⬜⬜⬜⬜⬜⬜ 25% | 1 / 4 |",
            "| [`indigo.BaseElem`](#indigobaseelem) | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% | 1 / 1 |",
        ]

    def test_class_without_members_has_full_coverage(self, lines):
        assert (
            "| [`indigo.PluginBase.Thread`](#indigopluginbasethread) "
            "| 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% | 0 / 0 |"
        ) in lines

    def test_module_sections(self, lines):
        start = lines.index("## `indigo`")

        assert lines[start : start + 7] == [
            "## `indigo`",
            "",
            "Coverage: 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100%: 1 implemented, 0 partial, 0 not implemented, 0 empty, 0 missing.",
            "",
            "| Member | Kind | Status |",
            "|---|---|---|",
            "| `run` | method | Implemented |",
        ]

    def test_missing_module_is_flagged(self, lines):
        start = lines.index("## `indigo.utils`")

        assert lines[start : start + 6] == [
            "## `indigo.utils`",
            "",
            "Coverage: 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0%: 0 implemented, 0 partial, 0 not implemented, 0 empty, 1 missing.",
            "",
            "Not in the mock.",
            "",
        ]
        assert "| `helper` | method | Missing |" in lines

    def test_present_module_is_not_flagged(self, lines):
        start = lines.index("## `indigo`")

        assert "Not in the mock." not in lines[start : start + 6]

    def test_class_section_and_labels(self, lines):
        start = lines.index("## `indigo.Device`")

        assert lines[start : start + 14] == [
            "## `indigo.Device`",
            "",
            "Coverage: 🟨🟨⬜⬜⬜⬜⬜⬜⬜⬜ 25%: 1 implemented, 1 partial, 1 not implemented, 1 empty, 0 missing.",
            "",
            f"Mocked by `{__name__}.Runtime`, found through `indigo.Device`.",
            "",
            "| Member | Kind | Status |",
            "|---|---|---|",
            "| `name` | property | Implemented |",
            "| `todo` | method | Not implemented |",
            "| `partial` | method | Partial |",
            "| `empty` | method | Empty |",
            "",
            "## `indigo.BaseElem`",
        ]

    def test_via_formats_the_name(self, lines):
        assert (
            f"Mocked by `{__name__}.Runtime`, found through base of `indigo.Device`."
            in lines
        )
        assert (
            f"Mocked by `{__name__}.Runtime`, found through nested in `indigo.PluginBase`."
            in lines
        )

    def test_class_not_in_the_mock(self, lines):
        start = lines.index("## `indigo.Gone`")

        assert lines[start : start + 5] == [
            "## `indigo.Gone`",
            "",
            "Coverage: 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0%: 0 implemented, 0 partial, 0 not implemented, 0 empty, 1 missing.",
            "",
            "Not in the mock.",
        ]
        assert "| `x` | method | Missing |" in lines

    def test_no_public_members(self, lines):
        start = lines.index("## `indigo.PluginBase.Thread`")

        # No coverage line: the section goes straight from the resolution to the note
        assert lines[start + 2].startswith("Mocked by")
        assert lines[start + 4] == "No public members."
        assert "| Member | Kind | Status |" not in lines[start + 4 :]
