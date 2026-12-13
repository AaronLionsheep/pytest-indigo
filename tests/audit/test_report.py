import json
from dataclasses import replace

import pytest

from pytest_indigo.audit import report
from pytest_indigo.audit.layout import (
    Entry,
    EntryResult,
    Group,
    GroupResult,
    arrange,
)
from pytest_indigo.audit.report import (
    WORD_JOINER,
    _anchors,
    _drift_list,
    _drift_sentence,
    _gate_text,
    _reason_list,
    _title,
    _version_list,
    _versions_sentence,
    coverage,
    summarize,
    to_json,
)
from pytest_indigo.audit.resolve import (
    AuditResult,
    ClassResult,
    Gate,
    MemberResult,
    ModuleResult,
    Status,
)
from pytest_indigo.audit.stubs import Kind


class Runtime: ...


def member(
    name: str, status: Status = Status.IMPLEMENTED, kind: Kind = Kind.METHOD
) -> MemberResult:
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
            "not_in_indigo": 0,
            "coverage": 0.3333,
            "drift": 0,
            "versions": {"mapped": 0, "enforced": 0, "not_enforceable": 0},
        }

    def test_members_not_in_indigo_dont_count_towards_coverage(self):
        summary = summarize(
            [
                member("a", Status.IMPLEMENTED),
                member("b", Status.MISSING),
                member("c", Status.NOT_IN_INDIGO),
            ]
        )

        assert summary["total"] == 3
        assert summary["not_in_indigo"] == 1
        assert summary["coverage"] == 0.5

    def test_only_members_not_in_indigo_is_fully_covered(self):
        assert summarize([member("a", Status.NOT_IN_INDIGO)])["coverage"] == 1.0

    def test_counts_members_with_drift(self):
        summary = summarize(
            [
                replace(member("a", Status.IMPLEMENTED), drift=("missing `x`",)),
                replace(member("b", Status.PARTIAL), drift=("a", "b")),
                member("c", Status.IMPLEMENTED),
            ]
        )

        assert summary["drift"] == 2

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
                "members": [
                    {
                        "name": "run",
                        "kind": "method",
                        "status": "implemented",
                        "drift": [],
                    }
                ],
            },
            {
                "name": "indigo.utils",
                "present": False,
                "members": [
                    {
                        "name": "helper",
                        "kind": "method",
                        "status": "missing",
                        "drift": [],
                    }
                ],
            },
        ]

    def test_reason_is_listed_for_members_not_in_indigo(self, result):
        result.modules[0].members[0] = replace(
            result.modules[0].members[0],
            status=Status.NOT_IN_INDIGO,
            reason="Indigo doesn't define it.",
        )

        data = json.loads(to_json(result, stubs="indigo-stubs/"))

        assert data["modules"][0]["members"][0]["reason"] == "Indigo doesn't define it."
        assert "reason" not in data["modules"][1]["members"][0]

    def test_drift_is_listed_per_member(self, result):
        result.modules[0].members[0] = replace(
            result.modules[0].members[0], drift=("missing `a`", "extra `b`")
        )

        data = json.loads(to_json(result, stubs="indigo-stubs/"))

        assert data["modules"][0]["members"][0]["drift"] == [
            "missing `a`",
            "extra `b`",
        ]
        assert data["summary"]["drift"] == 1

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


# MARK: _title()
class TestTitle:
    @pytest.mark.parametrize(
        ("title", "expected"),
        [
            ("indigo.devices", "`indigo.devices`"),
            ("indigo.dimmer.*", "`indigo.dimmer.*`"),
            ("TriggerDevStateChangeCmds", "`TriggerDevStateChangeCmds`"),
            ("Every element", "Every element"),
            ("The indigo module", "The indigo module"),
        ],
    )
    def test_code_formats_unless_there_is_a_space(self, title, expected):
        assert _title(title) == expected


# MARK: _anchors()
class TestAnchors:
    @staticmethod
    def groups(*layout: tuple[str, ...]) -> list[GroupResult]:
        """Groups from ``(group title, entry title, ...)`` tuples."""
        return [
            GroupResult(title, [EntryResult(entry) for entry in entries])
            for title, *entries in layout
        ]

    def test_github_style(self):
        anchors = _anchors(
            self.groups(
                ("Devices", "indigo.devices", "indigo.dimmer.*", "Every element"),
                ("Dict and List", "indigo.<collection>.folders", "kPluginDebugMode_*"),
            )
        )

        assert anchors == {
            "Devices": "devices",
            "indigo.devices": "indigodevices",
            "indigo.dimmer.*": "indigodimmer",
            "Every element": "every-element",
            "Dict and List": "dict-and-list",
            "indigo.<collection>.folders": "indigocollectionfolders",
            "kPluginDebugMode_*": "kplugindebugmode_",
        }

    def test_repeated_anchors_are_numbered_in_document_order(self):
        anchors = _anchors(
            self.groups(
                ("One", "indigo.device.*", "indigo.Device", "indigo.DEVICE"),
                ("Two", "indigo.device"),
            )
        )

        assert anchors["indigo.device.*"] == "indigodevice"
        assert anchors["indigo.Device"] == "indigodevice-1"
        assert anchors["indigo.DEVICE"] == "indigodevice-2"
        assert anchors["indigo.device"] == "indigodevice-3"

    def test_a_group_and_an_entry_can_collide(self):
        anchors = _anchors(self.groups(("Variables", "Variables")))

        assert anchors == {"Variables": "variables-1"}

    def test_the_summary_heading_counts(self):
        anchors = _anchors(self.groups(("Summary", "summary")))

        assert anchors == {"Summary": "summary-1", "summary": "summary-2"}

    def test_empty(self):
        assert _anchors([]) == {}


# MARK: _drift_sentence()
class TestDriftSentence:
    def test_zero(self):
        assert _drift_sentence(0) == (
            "Signature drift: every member's parameters match the stub's."
        )

    def test_one(self):
        assert _drift_sentence(1) == (
            "Signature drift: 1 member's parameters differ from the stub's, "
            "listed under their entries."
        )

    def test_several(self):
        assert _drift_sentence(2) == (
            "Signature drift: 2 members' parameters differ from the stub's, "
            "listed under their entries."
        )


# MARK: _drift_list()
class TestReasonList:
    def test_no_members_not_in_indigo(self):
        assert _reason_list([member("a"), member("b", Status.MISSING)]) == []

    def test_lists_why_members_are_not_in_indigo(self):
        members = [
            member("a"),
            replace(
                member("b", Status.NOT_IN_INDIGO), reason="Indigo doesn't define it."
            ),
        ]

        assert _reason_list(members) == [
            "",
            "Not in Indigo:",
            "",
            "- `b`: Indigo doesn't define it.",
        ]


class TestDriftList:
    def test_no_members(self):
        assert _drift_list([]) == []

    def test_no_drift(self):
        assert _drift_list([member("a"), member("b")]) == []

    def test_lists_only_members_with_drift(self):
        members = [
            member("a"),
            replace(member("b"), drift=("missing `x`", "extra `y`")),
            replace(
                member("c"), drift=("`z` defaults to `1`, the stub's has no default",)
            ),
        ]

        assert _drift_list(members) == [
            "",
            "Parameters that differ from the stub's:",
            "",
            "- `b`: missing `x`; extra `y`.",
            "- `c`: `z` defaults to `1`, the stub's has no default.",
        ]


# MARK: to_markdown()
GROUPS = (
    Group(
        "Summary",
        (
            Entry(
                "Every element",
                "indigo.BaseElem",
                note="Members of every element.",
            ),
            Entry("indigo.device.*", "indigo.DeviceCmds"),
            Entry("indigo.Device", "indigo.Device"),
        ),
        note="A group that is called Summary.",
    ),
    Group(
        "Utilities",
        (
            Entry("indigo.utils.*", members=("indigo.utils",), module="indigo.utils"),
            Entry("indigo.devices", "indigo.DeviceList"),
            Entry("indigo.Bare", "indigo.Bare"),
        ),
    ),
)


@pytest.fixture()
def markdown_result() -> AuditResult:
    return AuditResult(
        modules=[
            ModuleResult(
                "indigo",
                present=True,
                members=[
                    MemberResult(
                        "devices", Kind.ATTRIBUTE, Status.IMPLEMENTED, "DeviceList"
                    ),
                    MemberResult("debugger", Kind.METHOD, Status.EMPTY),
                    # An export under the access path indigo.devices: left out of the report
                    MemberResult("DeviceList", Kind.CLASS, Status.IMPLEMENTED),
                ],
            ),
            ModuleResult(
                "indigo.utils",
                present=False,
                members=[member("helper", Status.MISSING)],
            ),
        ],
        classes=[
            ClassResult(
                "indigo.BaseElem",
                Runtime,
                "base of indigo.Device",
                [member("id", Status.IMPLEMENTED, Kind.ATTRIBUTE)],
            ),
            ClassResult(
                "indigo.DeviceCmds",
                None,
                None,
                [member("create", Status.MISSING)],
            ),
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
                bases=["indigo.BaseElem", "indigo.DeviceCmds", "indigo.Hidden"],
            ),
            ClassResult(
                "indigo.DeviceList",
                Runtime,
                "indigo.devices",
                [member("iter")],
            ),
            ClassResult("indigo.Bare", Runtime, "nested in indigo.Outer", []),
            ClassResult("indigo.Unplaced", Runtime, "indigo.Unplaced", [member("x")]),
        ],
    )


@pytest.fixture()
def text(markdown_result, monkeypatch) -> str:
    monkeypatch.setattr(report, "arrange", lambda result: arrange(result, GROUPS))
    return report.to_markdown(markdown_result, stubs="indigo-stubs/")


@pytest.fixture()
def lines(text) -> list[str]:
    """The report's lines, without the word joiners in the bars, so expectations stay readable."""
    return text.replace(WORD_JOINER, "").splitlines()


def section(lines: list[str], heading: str, length: int) -> list[str]:
    start = lines.index(heading)
    return lines[start : start + length]


class TestToMarkdown:
    def test_ends_with_single_newline(self, text):
        assert text.endswith("|\n")
        assert not text.endswith("\n\n")

    def test_intro(self, lines):
        assert lines[:6] == [
            "# Indigo API coverage",
            "",
            (
                "Generated by `python -m pytest_indigo.audit --update` from the stubs in "
                "`indigo-stubs/`. Don't edit it by hand."
            ),
            "",
            report.LAYOUT,
            "",
        ]

    def test_status_legend(self, lines):
        start = lines.index("Every member of the stubs has one status:")

        assert lines[start : start + 9] == [
            "Every member of the stubs has one status:",
            "",
            "- 🟢 **Implemented**: works like Indigo.",
            "- 🟡 **Partial**: works in part, and warns with `PartiallyImplementedWarning` when used.",
            "- 🔴 **Not implemented**: raises `NotImplementedException` when used.",
            "- 🔴 **Empty**: the body is only a docstring, `...` or `pass`, so it returns `None` silently.",
            (
                "- 🔴 **Missing**: not in the mock, or only inherited from outside it, such as from the "
                "standard library."
            ),
            (
                "- ⚪ **Not in Indigo**: the stubs declare it, but Indigo doesn't define it either, so the mock "
                "leaves it out. The reason is listed under its entry."
            ),
            "",
        ]

    def test_coverage_legend(self, lines):
        legend = "Coverage is the share of members that are implemented, leaving out members that aren't in Indigo:"
        assert section(lines, legend, 6) == [
            legend,
            "",
            "- 🟩 Mostly covered: 80% or more",
            "- 🟨 Partially covered: 25% to 79%",
            "- 🟥 Poorly or not covered: below 25%",
            "",
        ]

    def test_status_table(self, lines):
        assert section(lines, "## Summary", 15) == [
            "## Summary",
            "",
            "| Status | Members |",
            "|---|---:|",
            "| 🟢 Implemented | 5 |",
            "| 🟡 Partial | 1 |",
            "| 🔴 Not implemented | 1 |",
            "| 🔴 Empty | 2 |",
            "| 🔴 Missing | 2 |",
            "| ⚪ Not in Indigo | 0 |",
            "| **Total** | **11** |",
            "",
            "Signature drift: every member's parameters match the stub's.",
            "",
            "| API | Coverage | Implemented |",
        ]

    def test_summary_table(self, lines):
        assert section(lines, "| API | Coverage | Implemented |", 19) == [
            "| API | Coverage | Implemented |",
            "|---|---|---:|",
            "| **Total** | 🟨🟨🟨🟨⬜⬜⬜⬜⬜⬜ 45% | 5 / 11 |",
            "| **[Summary](#summary-1)** | 🟨🟨🟨⬜⬜⬜⬜⬜⬜⬜ 33% | 2 / 6 |",
            "| [Every element](#every-element) | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% | 1 / 1 |",
            "| [`indigo.device.*`](#indigodevice) | 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0% | 0 / 1 |",
            "| [`indigo.Device`](#indigodevice-1) | 🟨🟨⬜⬜⬜⬜⬜⬜⬜⬜ 25% | 1 / 4 |",
            "| | | |",
            "| **[Utilities](#utilities)** | 🟨🟨🟨🟨🟨🟨⬜⬜⬜⬜ 66% | 2 / 3 |",
            "| [`indigo.utils.*`](#indigoutils) | 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0% | 0 / 1 |",
            "| [`indigo.devices`](#indigodevices) | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% | 2 / 2 |",
            "| [`indigo.Bare`](#indigobare) | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% | 0 / 0 |",
            "| | | |",
            "| **[Other](#other)** | 🟨🟨🟨🟨🟨⬜⬜⬜⬜⬜ 50% | 1 / 2 |",
            "| [`indigo.debugger`](#indigodebugger) | 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0% | 0 / 1 |",
            "| [`indigo.Unplaced`](#indigounplaced) | 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100% | 1 / 1 |",
            "",
            "## Summary",
            "",
        ]

    def test_no_separator_before_the_first_group(self, lines):
        start = lines.index("| API | Coverage | Implemented |")

        assert lines[start + 2 : start + 4] == [
            "| **Total** | 🟨🟨🟨🟨⬜⬜⬜⬜⬜⬜ 45% | 5 / 11 |",
            "| **[Summary](#summary-1)** | 🟨🟨🟨⬜⬜⬜⬜⬜⬜⬜ 33% | 2 / 6 |",
        ]

    def test_separator_rows_only_between_groups(self, lines):
        table = [line for line in lines if line.startswith("|")]

        assert report.SEPARATOR_ROW == "| | | |"
        assert table.count(report.SEPARATOR_ROW) == 2
        for index, line in enumerate(table):
            if line == report.SEPARATOR_ROW:
                assert table[index + 1].startswith("| **[")
                assert not table[index - 1].startswith("| **[")

    def test_group_rows_are_bold_and_entry_rows_are_not(self, lines):
        rows = [line for line in lines if line.startswith("| [") or "**[" in line]
        bold = [row for row in rows if row.startswith("| **[")]

        assert [row.split("|")[1].strip() for row in bold] == [
            "**[Summary](#summary-1)**",
            "**[Utilities](#utilities)**",
            "**[Other](#other)**",
        ]
        assert not any("**" in row for row in rows if row not in bold)

    def test_no_per_group_entry_table(self, text):
        assert "| Entry |" not in text

    def test_group_section(self, lines):
        start = lines.index("## Summary", lines.index("## Summary") + 1)

        assert lines[start : start + 8] == [
            "## Summary",
            "",
            "Coverage: 🟨🟨🟨⬜⬜⬜⬜⬜⬜⬜ 33%: 2 implemented, 1 partial, 1 not implemented, 1 empty, 1 missing.",
            "",
            "A group that is called Summary.",
            "",
            "### Every element",
            "",
        ]

    def test_totals_leave_out_hidden_exports(self, lines):
        # indigo.DeviceList, a class export under the access path indigo.devices, is not listed or counted
        assert "| 🟢 Implemented | 5 |" in lines
        assert "| **Total** | **11** |" in lines
        assert "| `indigo.DeviceList` | class | 🟢 Implemented |" not in lines

    def test_json_still_counts_hidden_exports(self, markdown_result):
        data = json.loads(to_json(markdown_result, stubs="indigo-stubs/"))

        assert data["summary"]["total"] == 12
        assert data["summary"]["implemented"] == 6

    def test_drift_is_summarized_and_listed(self, markdown_result, monkeypatch):
        monkeypatch.setattr(report, "arrange", lambda r: arrange(r, GROUPS))
        device = markdown_result.classes[2]
        device.members[1] = replace(
            device.members[1], drift=("missing `a`", "extra `b`")
        )
        lines = (
            report.to_markdown(markdown_result, stubs="s/")
            .replace(WORD_JOINER, "")
            .splitlines()
        )

        start = lines.index("| **Total** | **11** |")
        assert lines[start + 1 : start + 4] == [
            "",
            "Signature drift: 1 member's parameters differ from the stub's, listed under their entries.",
            "",
        ]
        table_end = lines.index("| `empty` | method | 🔴 Empty |")
        assert lines[table_end : table_end + 6] == [
            "| `empty` | method | 🔴 Empty |",
            "",
            "Parameters that differ from the stub's:",
            "",
            "- `todo`: missing `a`; extra `b`.",
            "",
        ]
        assert lines.count("Parameters that differ from the stub's:") == 1

    def test_members_not_in_indigo_are_listed_and_counted(
        self, markdown_result, monkeypatch
    ):
        monkeypatch.setattr(report, "arrange", lambda r: arrange(r, GROUPS))
        device = markdown_result.classes[2]
        device.members[1] = replace(
            device.members[1],
            status=Status.NOT_IN_INDIGO,
            reason="Indigo doesn't define it.",
        )
        lines = (
            report.to_markdown(markdown_result, stubs="s/")
            .replace(WORD_JOINER, "")
            .splitlines()
        )

        assert "| ⚪ Not in Indigo | 1 |" in lines
        assert "| `todo` | method | ⚪ Not in Indigo |" in lines
        table_end = lines.index("| `empty` | method | 🔴 Empty |")
        assert lines[table_end : table_end + 5] == [
            "| `empty` | method | 🔴 Empty |",
            "",
            "Not in Indigo:",
            "",
            "- `todo`: Indigo doesn't define it.",
        ]
        assert any(line.endswith(", 1 not in Indigo.") for line in lines)

    def test_no_drift_list_when_nothing_drifts(self, text):
        assert "Parameters that differ" not in text

    def test_no_consecutive_blank_lines(self, text):
        assert "\n\n\n" not in text

    def test_group_without_a_note(self, lines):
        assert section(lines, "## Utilities", 4) == [
            "## Utilities",
            "",
            "Coverage: 🟨🟨🟨🟨🟨🟨⬜⬜⬜⬜ 66%: 2 implemented, 0 partial, 0 not implemented, 0 empty, 1 missing.",
            "",
        ]

    def test_entry_with_note_class_and_members(self, lines):
        assert section(lines, "### Every element", 12) == [
            "### Every element",
            "",
            "Coverage: 🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩 100%: 1 implemented, 0 partial, 0 not implemented, 0 empty, 0 missing.",
            "",
            "Members of every element.",
            "",
            f"Stub class `BaseElem`, mocked by `{__name__}.Runtime`, found through base of `indigo.Device`.",
            "",
            "| Member | Kind | Status |",
            "|---|---|---|",
            "| `id` | attribute | 🟢 Implemented |",
            "",
        ]

    def test_entry_without_a_note(self, lines):
        details = section(lines, "### `indigo.device.*`", 5)

        assert "Members of every element." not in details
        assert details[1] == ""
        assert details[2].startswith("Coverage: ")

    def test_class_not_in_the_mock(self, lines):
        assert section(lines, "### `indigo.device.*`", 11) == [
            "### `indigo.device.*`",
            "",
            "Coverage: 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0%: 0 implemented, 0 partial, 0 not implemented, 0 empty, 1 missing.",
            "",
            "Stub class `DeviceCmds`. Not in the mock.",
            "",
            "| Member | Kind | Status |",
            "|---|---|---|",
            "| `create` | method | 🔴 Missing |",
            "",
            "### `indigo.Device`",
        ]

    def test_inherits_links_use_anchors_and_titles(self, lines):
        start = lines.index("### `indigo.Device`")

        assert lines[start + 4 : start + 9] == [
            f"Stub class `Device`, mocked by `{__name__}.Runtime`, found through `indigo.Device`.",
            "",
            (
                "Also has the members of [Every element](#every-element), "
                "[`indigo.device.*`](#indigodevice)."
            ),
            "",
            "| Member | Kind | Status |",
        ]

    def test_single_inherits_link(self, markdown_result, monkeypatch):
        monkeypatch.setattr(report, "arrange", lambda r: arrange(r, GROUPS))
        markdown_result.classes[2].bases = ["indigo.BaseElem"]
        out = report.to_markdown(markdown_result, stubs="s/").replace(WORD_JOINER, "")

        assert "Also has the members of [Every element](#every-element).\n" in out

    def test_no_inherits_line_without_bases(self, text):
        entry = text.split("### `indigo.devices`")[1].split("###")[0]

        assert "Also has the members" not in entry

    def test_missing_module_is_flagged(self, lines):
        assert section(lines, "### `indigo.utils.*`", 9) == [
            "### `indigo.utils.*`",
            "",
            "Coverage: 🟥⬜⬜⬜⬜⬜⬜⬜⬜⬜ 0%: 0 implemented, 0 partial, 0 not implemented, 0 empty, 1 missing.",
            "",
            "Not in the mock.",
            "",
            "| Member | Kind | Status |",
            "|---|---|---|",
            "| `indigo.utils.helper` | method | 🔴 Missing |",
        ]

    def test_module_row_listed_before_class_members(self, lines):
        assert section(lines, "### `indigo.devices`", 12)[8:] == [
            "| `indigo.devices` | attribute | 🟢 Implemented |",
            "| `iter` | method | 🟢 Implemented |",
            "",
            "### `indigo.Bare`",
        ]

    def test_present_module_is_not_flagged(self, lines):
        start = lines.index("### `indigo.devices`")

        assert "Not in the mock." not in lines[start : start + 12]

    def test_entry_without_members(self, lines):
        assert section(lines, "### `indigo.Bare`", 7) == [
            "### `indigo.Bare`",
            "",
            f"Stub class `Bare`, mocked by `{__name__}.Runtime`, found through nested in `indigo.Outer`.",
            "",
            "No public members.",
            "",
            "## Other",
        ]

    def test_other_group(self, lines):
        assert section(lines, "## Other", 6) == [
            "## Other",
            "",
            "Coverage: 🟨🟨🟨🟨🟨⬜⬜⬜⬜⬜ 50%: 1 implemented, 0 partial, 0 not implemented, 1 empty, 0 missing.",
            "",
            "Not placed in a group yet: add these to `GROUPS`.",
            "",
        ]
        assert "### `indigo.debugger`" in lines
        assert "### `indigo.Unplaced`" in lines

    def test_every_summary_link_matches_a_heading(self, lines):
        links = [
            line.split("](#")[1].split(")")[0]
            for line in lines
            if line.startswith("| ") and "](#" in line
        ]

        assert links == [
            "summary-1",
            "every-element",
            "indigodevice",
            "indigodevice-1",
            "utilities",
            "indigoutils",
            "indigodevices",
            "indigobare",
            "other",
            "indigodebugger",
            "indigounplaced",
        ]


# MARK: api versions
class TestGatesJson:
    def test_only_set_fields_are_written(self, result):
        plain = json.loads(to_json(result, stubs="indigo-stubs/"))["modules"][0][
            "members"
        ][0]
        assert not {"added", "enforced", "params", "not_enforceable"} & set(plain)

    def test_member_and_parameter_gates(self, result):
        result.modules[0].members[0] = replace(
            result.modules[0].members[0],
            gates=(
                Gate(None, "3.7", "3.6"),
                Gate("event_data", "3.7", "3.7"),
                Gate("other", None, "3.2"),
                Gate("nope", "1.0", None, "Because."),
            ),
        )

        data = json.loads(to_json(result, stubs="indigo-stubs/"))
        first = data["modules"][0]["members"][0]

        assert first["added"] == "3.7"
        assert first["enforced"] == "3.6"
        assert first["params"] == {
            "event_data": {"added": "3.7", "enforced": "3.7"},
            "other": {"enforced": "3.2"},
            "nope": {"added": "1.0", "not_enforceable": "Because."},
        }
        assert data["summary"]["versions"] == {
            "mapped": 3,
            "enforced": 2,
            "not_enforceable": 1,
        }


class TestVersionsSentence:
    def test_nothing_gated(self):
        assert (
            _versions_sentence({"mapped": 0, "enforced": 0, "not_enforceable": 0}) == []
        )

    def test_all_enforced(self):
        assert _versions_sentence(
            {"mapped": 4, "enforced": 4, "not_enforceable": 0}
        ) == [
            (
                "API versions: 4 members and parameters were added by a later API version, according to "
                "`api_versions.toml`. The mock enforces 4 of them. They are listed under their entries."
            ),
            "",
        ]

    def test_some_not_enforceable(self):
        sentence = _versions_sentence(
            {"mapped": 4, "enforced": 3, "not_enforceable": 1}
        )

        assert "The mock enforces 3 of them, and can't enforce 1." in sentence[0]


class TestVersionList:
    def test_none(self):
        assert _version_list([member("a")]) == []

    def test_lists_members_and_parameters(self):
        members = [
            replace(member("a"), gates=(Gate(None, "1.2", "1.2"),)),
            member("b"),
            replace(member("c"), gates=(Gate("p", "3.7", "3.7"),)),
        ]

        assert _version_list(members) == [
            "",
            "Added by an API version:",
            "",
            "- `a`: added in 1.2, enforced.",
            "- `c` parameter `p`: added in 3.7, enforced.",
        ]


class TestGateText:
    @pytest.mark.parametrize(
        ("gate", "text"),
        [
            (Gate(None, "3.7", "3.7"), "added in 3.7, enforced."),
            (Gate(None, "3.7", "3.6"), "added in 3.7, but the mock enforces 3.6."),
            (Gate(None, "3.7", None), "added in 3.7, not enforced."),
            (
                Gate(None, "3.7", None, "An enum."),
                "added in 3.7, not enforced: An enum.",
            ),
            (
                Gate(None, None, "3.7"),
                "the mock enforces 3.7, but `api_versions.toml` doesn't list it.",
            ),
        ],
    )
    def test_text(self, gate, text):
        assert _gate_text(gate) == text
