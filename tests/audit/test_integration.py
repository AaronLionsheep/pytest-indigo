"""Run the audit against the repository's real stubs and the real ``IndigoMock``."""

import json
import re
from collections import Counter

import pytest

from pytest_indigo.audit import DEFAULT_STUBS, ClassResult, Status, run, summarize
from pytest_indigo.audit.layout import GROUPS, OTHER, arrange
from pytest_indigo.audit.report import to_json, to_markdown
from pytest_indigo.audit.stubs import Kind
from pytest_indigo.indigo.base.element import BaseElem
from pytest_indigo.indigo.device.models import Device
from pytest_indigo.indigo.folder import Folder, FolderCmds
from pytest_indigo.indigo.server import ServerInfo


@pytest.fixture(scope="module")
def classes() -> dict[str, ClassResult]:
    return {klass.name: klass for klass in run().classes}


# MARK: run()
class TestRun:
    def test_default_stubs_exist(self):
        assert (DEFAULT_STUBS / "__init__.pyi").is_file()

    def test_package_module_is_present(self):
        result = run(DEFAULT_STUBS)

        assert result.modules[0].name == "indigo"
        assert result.modules[0].present

    def test_exported_class(self, classes):
        assert classes["indigo.Device"].runtime is Device
        assert classes["indigo.Device"].via == "indigo.Device"

    def test_base_class(self, classes):
        assert classes["indigo.BaseElem"].runtime is BaseElem
        assert classes["indigo.BaseElem"].via == "base of indigo.Device"

    def test_subclass_of_an_exported_base(self, classes):
        assert classes["indigo.Folder"].runtime is Folder
        assert classes["indigo.Folder"].via == "subclass of indigo.BaseElem"

    def test_class_reached_through_an_attribute(self, classes):
        assert classes["indigo.FolderCmds"].runtime is FolderCmds
        assert classes["indigo.FolderCmds"].via == "indigo.devices.folders"

    def test_not_implemented_member(self, classes):
        server_info = classes["indigo.ServerInfo"]
        members = {m.name: m.status for m in server_info.members}

        assert server_info.runtime is ServerInfo
        assert members["getSerialPorts"] is Status.NOT_IMPLEMENTED


def github_anchors(markdown: str) -> list[str]:
    """The anchor GitHub gives every heading, in document order: repeated anchors get -1, -2, ..."""
    seen: Counter[str] = Counter()
    anchors = []
    for line in markdown.splitlines():
        if line.startswith("#"):
            text = line.lstrip("#").strip().lower()
            anchor = re.sub(r"[^\w\- ]", "", text).replace(" ", "-")
            anchors.append(f"{anchor}-{seen[anchor]}" if seen[anchor] else anchor)
            seen[anchor] += 1
    return anchors


@pytest.fixture(scope="module")
def audit_result():
    return run()


@pytest.fixture(scope="module")
def arranged(audit_result):
    return arrange(audit_result)


# MARK: arrange()
class TestArrange:
    def test_everything_is_placed(self, arranged):
        assert OTHER not in [group.title for group in arranged]

    def test_groups_are_the_defined_groups(self, arranged):
        assert [g.title for g in arranged] == [g.title for g in GROUPS]

    def test_entry_titles_are_unique(self):
        titles = [entry.title for group in GROUPS for entry in group.entries]

        assert len(titles) == len(set(titles))

    def test_group_totals_add_up_to_what_the_markdown_totals(
        self, audit_result, arranged
    ):
        listed = [member for group in arranged for member in group.members()]
        markdown = to_markdown(audit_result, stubs="indigo-stubs/")
        per_group = [summarize(group.members()) for group in arranged]

        assert sum(g["total"] for g in per_group) == len(listed)
        assert f"| **Total** | **{len(listed)}** |" in markdown
        for status in Status:
            assert sum(g[status.value] for g in per_group) == sum(
                m.status is status for m in listed
            )

    def test_only_hidden_exports_are_left_out(self, audit_result, arranged):
        entries = [entry for group in GROUPS for entry in group.entries]
        claimed = {name for entry in entries for name in entry.members}
        access_paths = {
            entry.stub_class
            for entry in entries
            if entry.stub_class and not entry.named_after_class
        }
        hidden = [
            f"{module.name}.{member.name}"
            for module in audit_result.modules
            for member in module.members
            if member.kind is Kind.CLASS
            and f"{module.name}.{member.name}" in access_paths - claimed
        ]
        listed = [m.name for group in arranged for m in group.members()]

        assert hidden
        assert not set(listed) & set(hidden)
        assert len(audit_result.members()) - len(listed) == len(hidden)

    def test_json_counts_the_hidden_exports(self, audit_result, arranged):
        listed = sum(len(group.members()) for group in arranged)
        data = json.loads(to_json(audit_result, stubs="indigo-stubs/"))

        assert data["summary"]["total"] == len(audit_result.members())
        assert data["summary"]["total"] > listed

    def test_devices_entry_has_the_module_row_and_the_list_members(
        self, audit_result, arranged
    ):
        entry = next(
            e
            for group in arranged
            for e in group.entries
            if e.title == "indigo.devices"
        )
        names = [m.name for m in entry.members]
        device_list = next(
            c for c in audit_result.classes if c.name == "indigo.DeviceList"
        )

        # The exported `DeviceList` class is an access path's implementation detail, so it isn't listed
        assert names[0] == "indigo.devices"
        assert "indigo.DeviceList" not in names
        assert names[1:] == [m.name for m in device_list.members]
        assert entry.klass is device_list

    def test_dimmer_device_lists_its_own_class(self, arranged):
        entry = next(
            e
            for group in arranged
            for e in group.entries
            if e.title == "indigo.DimmerDevice"
        )

        assert "indigo.DimmerDevice" in [m.name for m in entry.members]

    def test_dimmer_commands_do_not_list_their_class(self, arranged):
        entry = next(
            e
            for group in arranged
            for e in group.entries
            if e.title == "indigo.dimmer.*"
        )

        assert "indigo.DimmerDeviceCmds" not in [m.name for m in entry.members]

    def test_dimmer_device_inherits_relay_device(self, arranged):
        entry = next(
            e
            for group in arranged
            for e in group.entries
            if e.title == "indigo.DimmerDevice"
        )

        assert "indigo.RelayDevice" in entry.inherits


# MARK: signature drift
class TestSignatureDrift:
    def test_folder_create_name_default(self, audit_result):
        folder_cmds = next(
            c for c in audit_result.classes if c.name == "indigo.FolderCmds"
        )
        create = next(m for m in folder_cmds.members if m.name == "create")

        assert "`name` defaults to `''`, the stub's has no default" in create.drift

    def test_markdown_lists_it(self, audit_result):
        markdown = to_markdown(audit_result, stubs="indigo-stubs/")

        assert (
            "- `create`: `name` defaults to `''`, the stub's has no default."
            in markdown
        )
        assert "Signature drift: " in markdown

    def test_json_has_it(self, audit_result):
        data = json.loads(to_json(audit_result, stubs="indigo-stubs/"))
        folder_cmds = next(
            c for c in data["classes"] if c["name"] == "indigo.FolderCmds"
        )
        create = next(m for m in folder_cmds["members"] if m["name"] == "create")

        assert "`name` defaults to `''`, the stub's has no default" in create["drift"]
        assert data["summary"]["drift"] >= 1


# MARK: to_markdown()
class TestMarkdown:
    def test_every_link_matches_a_heading_anchor(self, audit_result):
        markdown = to_markdown(audit_result, stubs="indigo-stubs/")
        anchors = set(github_anchors(markdown))
        links = re.findall(r"\]\(#([^)]+)\)", markdown)

        assert links
        assert set(links) <= anchors

    def test_heading_anchors_are_unique(self, audit_result):
        anchors = github_anchors(to_markdown(audit_result, stubs="indigo-stubs/"))

        assert len(anchors) == len(set(anchors))

    def test_no_consecutive_blank_lines(self, audit_result):
        assert "\n\n\n" not in to_markdown(audit_result, stubs="indigo-stubs/")
