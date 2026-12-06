from pytest_indigo.audit.layout import (
    GROUPS,
    OTHER,
    Entry,
    EntryResult,
    Group,
    GroupResult,
    arrange,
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


def member(
    name: str,
    status: Status = Status.IMPLEMENTED,
    kind: Kind = Kind.METHOD,
    annotation: str | None = None,
) -> MemberResult:
    return MemberResult(name, kind, status, annotation)


def klass(name: str, *members: MemberResult, bases=(), runtime=Runtime) -> ClassResult:
    return ClassResult(
        name, runtime, "indigo.x" if runtime else None, list(members), list(bases)
    )


def module(name: str, *members: MemberResult, present: bool = True) -> ModuleResult:
    return ModuleResult(name, present, list(members))


def result(modules=(), classes=()) -> AuditResult:
    return AuditResult(list(modules), list(classes))


def single(entries: tuple[Entry, ...]) -> tuple[Group, ...]:
    return (Group("Group", entries),)


def names(entry: EntryResult) -> list[str]:
    return [m.name for m in entry.members]


def titles(groups: list[GroupResult]) -> list[str]:
    return [entry.title for group in groups for entry in group.entries]


# MARK: structure
class TestStructure:
    def test_groups_keep_their_order_title_and_note(self):
        groups = (
            Group("Second", (Entry("b"),), note="A note."),
            Group("First", (Entry("a"),)),
        )

        arranged = arrange(result(), groups)

        assert [(g.title, g.note) for g in arranged] == [
            ("Second", "A note."),
            ("First", ""),
        ]

    def test_entries_keep_their_order_title_and_note(self):
        arranged = arrange(result(), single((Entry("b", note="Note b."), Entry("a"))))

        assert [(e.title, e.note) for e in arranged[0].entries] == [
            ("b", "Note b."),
            ("a", ""),
        ]

    def test_entry_has_the_class_result(self):
        device = klass("indigo.Device", member("run"))

        arranged = arrange(
            result(classes=[device]), single((Entry("indigo.Device", "indigo.Device"),))
        )

        assert arranged[0].entries[0].klass is device
        assert names(arranged[0].entries[0]) == ["run"]

    def test_entry_without_a_class_in_the_result(self):
        arranged = arrange(result(), single((Entry("indigo.Device", "indigo.Device"),)))

        assert arranged[0].entries[0].klass is None
        assert arranged[0].entries[0].members == []
        assert arranged[0].entries[0].inherits == []

    def test_entry_without_a_stub_class(self):
        arranged = arrange(result(classes=[klass("indigo.A")]), single((Entry("x"),)))

        assert arranged[0].entries[0].klass is None

    def test_group_members(self):
        groups = (
            Group(
                "Group",
                (Entry("a", "indigo.A"), Entry("b", "indigo.B")),
            ),
        )

        arranged = arrange(
            result(
                classes=[klass("indigo.A", member("x")), klass("indigo.B", member("y"))]
            ),
            groups,
        )

        assert [m.name for m in arranged[0].members()] == ["x", "y"]

    def test_class_members_follow_the_module_members(self):
        groups = single((Entry("e", "indigo.A", members=("indigo.helper",)),))

        arranged = arrange(
            result(
                [module("indigo", member("helper"))],
                [klass("indigo.A", member("run"))],
            ),
            groups,
        )

        assert names(arranged[0].entries[0]) == ["indigo.helper", "run"]

    def test_default_groups_are_the_real_ones(self):
        assert arrange(result()) == arrange(result(), GROUPS)
        assert arrange(result())[0].title == GROUPS[0].title


# MARK: module members
class TestModuleMembers:
    def test_full_name_and_fields(self):
        groups = single((Entry("e", members=("indigo.utils.helper",)),))

        arranged = arrange(
            result(
                [
                    module(
                        "indigo.utils",
                        member("helper", Status.PARTIAL, Kind.ATTRIBUTE, "int"),
                    )
                ]
            ),
            groups,
        )

        assert arranged[0].entries[0].members == [
            MemberResult("indigo.utils.helper", Kind.ATTRIBUTE, Status.PARTIAL, "int")
        ]

    def test_rule_1_entry_names_the_member(self):
        groups = single((Entry("e", members=("indigo.debugger",)),))

        arranged = arrange(result([module("indigo", member("debugger"))]), groups)

        assert names(arranged[0].entries[0]) == ["indigo.debugger"]

    def test_rule_2_class_export(self):
        groups = single((Entry("indigo.Device", "indigo.Device"),))

        arranged = arrange(
            result([module("indigo", member("Device", kind=Kind.CLASS))]), groups
        )

        assert names(arranged[0].entries[0]) == ["indigo.Device"]

    def test_rule_2_only_for_class_members(self):
        groups = single((Entry("indigo.Device", "indigo.Device"),))

        arranged = arrange(
            result([module("indigo", member("Device", kind=Kind.ATTRIBUTE))]), groups
        )

        assert arranged[0].entries[0].members == []
        assert arranged[1].title == OTHER

    def test_rule_3_annotation(self):
        groups = single((Entry("indigo.devices", "indigo.DeviceList"),))

        arranged = arrange(
            result(
                [
                    module(
                        "indigo",
                        member("devices", kind=Kind.ATTRIBUTE, annotation="DeviceList"),
                    )
                ]
            ),
            groups,
        )

        assert names(arranged[0].entries[0]) == ["indigo.devices"]

    def test_rule_3_annotation_in_the_members_own_module(self):
        groups = single(
            (
                Entry("wrong", "indigo.Thing"),
                Entry("right", "indigo.utils.Thing"),
            )
        )

        arranged = arrange(
            result(
                [
                    module(
                        "indigo.utils",
                        member("thing", kind=Kind.ATTRIBUTE, annotation="Thing"),
                    )
                ]
            ),
            groups,
        )

        assert [names(e) for e in arranged[0].entries] == [[], ["indigo.utils.thing"]]

    def test_rule_4_rest_of_the_module(self):
        groups = single((Entry("indigo.utils.*", module="indigo.utils"),))

        arranged = arrange(
            result([module("indigo.utils", member("a"), member("b"))]), groups
        )

        assert names(arranged[0].entries[0]) == ["indigo.utils.a", "indigo.utils.b"]

    def test_rule_4_only_for_its_own_module(self):
        groups = single((Entry("indigo.utils.*", module="indigo.utils"),))

        arranged = arrange(result([module("indigo", member("a"))]), groups)

        assert arranged[0].entries[0].members == []
        assert titles(arranged) == ["indigo.utils.*", "indigo.a"]

    def test_rule_1_beats_rule_2(self):
        groups = single(
            (
                Entry("class", "indigo.Device"),
                Entry("named", members=("indigo.Device",)),
            )
        )

        arranged = arrange(
            result([module("indigo", member("Device", kind=Kind.CLASS))]), groups
        )

        assert [names(e) for e in arranged[0].entries] == [[], ["indigo.Device"]]

    def test_rule_2_beats_rule_3(self):
        groups = single(
            (
                Entry("annotation", "indigo.Other"),
                Entry("indigo.Device", "indigo.Device"),
            )
        )

        arranged = arrange(
            result(
                [
                    module(
                        "indigo", member("Device", kind=Kind.CLASS, annotation="Other")
                    )
                ]
            ),
            groups,
        )

        assert [names(e) for e in arranged[0].entries] == [[], ["indigo.Device"]]

    def test_rule_3_beats_rule_4(self):
        groups = single(
            (
                Entry("module", module="indigo"),
                Entry("annotation", "indigo.Other"),
            )
        )

        arranged = arrange(
            result([module("indigo", member("x", annotation="Other"))]), groups
        )

        assert [names(e) for e in arranged[0].entries] == [[], ["indigo.x"]]

    def test_rule_4_is_the_fallback_when_nothing_else_matches(self):
        groups = single(
            (
                Entry("module", module="indigo"),
                Entry("annotation", "indigo.Other"),
            )
        )

        arranged = arrange(
            result([module("indigo", member("x", annotation="Unknown"))]), groups
        )

        assert [names(e) for e in arranged[0].entries] == [["indigo.x"], []]

    def test_members_keep_the_stub_order_across_entries(self):
        groups = single(
            (
                Entry("a", members=("indigo.a", "indigo.c")),
                Entry("b", members=("indigo.b",)),
            )
        )

        arranged = arrange(
            result([module("indigo", member("a"), member("b"), member("c"))]), groups
        )

        assert [names(e) for e in arranged[0].entries] == [
            ["indigo.a", "indigo.c"],
            ["indigo.b"],
        ]


# MARK: named_after_class
class TestNamedAfterClass:
    def test_full_name(self):
        assert Entry("indigo.Device", "indigo.Device").named_after_class

    def test_short_name(self):
        assert Entry("Device", "indigo.Device").named_after_class

    def test_short_name_of_a_nested_class(self):
        assert Entry("Thread", "indigo.PluginBase.Thread").named_after_class

    def test_access_path(self):
        assert not Entry("indigo.devices", "indigo.DeviceList").named_after_class

    def test_words(self):
        assert not Entry("Every element", "indigo.BaseElem").named_after_class

    def test_no_stub_class(self):
        assert not Entry("indigo.utils.*").named_after_class
        assert not Entry("indigo.Device").named_after_class


# MARK: hidden exports
class TestHiddenExports:
    @staticmethod
    def exported(name: str = "DeviceList"):
        return result([module("indigo", member(name, kind=Kind.CLASS))])

    def test_export_under_an_access_path_is_dropped(self):
        groups = single((Entry("indigo.devices", "indigo.DeviceList"),))

        arranged = arrange(self.exported(), groups)

        assert arranged[0].entries[0].members == []
        assert [g.title for g in arranged] == ["Group"]

    def test_dropped_export_is_not_placed_in_other(self):
        groups = single(
            (
                Entry("indigo.devices", "indigo.DeviceList"),
                Entry("rest", module="indigo"),
            )
        )

        arranged = arrange(self.exported(), groups)

        assert [names(e) for e in arranged[0].entries] == [[], []]
        assert [g.title for g in arranged] == ["Group"]

    def test_export_under_a_class_named_entry_is_kept(self):
        groups = single((Entry("indigo.DeviceList", "indigo.DeviceList"),))

        arranged = arrange(self.exported(), groups)

        assert names(arranged[0].entries[0]) == ["indigo.DeviceList"]

    def test_export_under_a_short_named_entry_is_kept(self):
        groups = single((Entry("DeviceList", "indigo.DeviceList"),))

        arranged = arrange(self.exported(), groups)

        assert names(arranged[0].entries[0]) == ["indigo.DeviceList"]

    def test_rule_1_overrides_the_hiding(self):
        groups = single(
            (
                Entry("indigo.devices", "indigo.DeviceList"),
                Entry("named", members=("indigo.DeviceList",)),
            )
        )

        arranged = arrange(self.exported(), groups)

        assert [names(e) for e in arranged[0].entries] == [[], ["indigo.DeviceList"]]

    def test_rule_1_on_the_access_path_entry_itself(self):
        groups = single(
            (
                Entry(
                    "indigo.devices",
                    "indigo.DeviceList",
                    members=("indigo.DeviceList",),
                ),
            )
        )

        arranged = arrange(self.exported(), groups)

        assert names(arranged[0].entries[0]) == ["indigo.DeviceList"]

    def test_only_class_members_are_dropped(self):
        groups = single((Entry("indigo.devices", "indigo.DeviceList"),))

        arranged = arrange(
            result([module("indigo", member("DeviceList", kind=Kind.ATTRIBUTE))]),
            groups,
        )

        assert arranged[0].entries[0].members == []
        assert arranged[1].title == OTHER

    def test_class_members_of_the_stub_class_are_unaffected(self):
        groups = single((Entry("indigo.devices", "indigo.DeviceList"),))

        arranged = arrange(
            result(
                [module("indigo", member("DeviceList", kind=Kind.CLASS))],
                [klass("indigo.DeviceList", member("run"))],
            ),
            groups,
        )

        assert names(arranged[0].entries[0]) == ["run"]


# MARK: missing_module
class TestMissingModule:
    def test_missing_module_of_an_entry(self):
        groups = single((Entry("indigo.utils.*", module="indigo.utils"),))

        arranged = arrange(
            result([module("indigo.utils", member("a"), present=False)]), groups
        )

        assert arranged[0].entries[0].missing_module

    def test_present_module(self):
        groups = single((Entry("indigo.utils.*", module="indigo.utils"),))

        arranged = arrange(result([module("indigo.utils", member("a"))]), groups)

        assert not arranged[0].entries[0].missing_module

    def test_missing_module_with_no_members_still_flags_the_entry(self):
        groups = single((Entry("indigo.utils.*", module="indigo.utils"),))

        arranged = arrange(result([module("indigo.utils", present=False)]), groups)

        assert arranged[0].entries[0].missing_module

    def test_module_nobody_claims_flags_nothing(self):
        groups = single((Entry("e", members=("indigo.a",)),))

        arranged = arrange(
            result([module("indigo", member("a"), present=False)]), groups
        )

        assert not arranged[0].entries[0].missing_module

    def test_other_entries_are_not_flagged(self):
        arranged = arrange(
            result([module("indigo.utils", member("a"), present=False)]), ()
        )

        assert not arranged[0].entries[0].missing_module


# MARK: inherits
class TestInherits:
    def test_titles_of_the_bases_that_have_entries(self):
        groups = single(
            (
                Entry("Base one", "indigo.One"),
                Entry("Base two", "indigo.Two"),
                Entry("indigo.Sub", "indigo.Sub"),
            )
        )

        arranged = arrange(
            result(
                classes=[
                    klass("indigo.One"),
                    klass("indigo.Two"),
                    klass("indigo.Sub", bases=["indigo.Two", "indigo.One"]),
                ]
            ),
            groups,
        )

        assert arranged[0].entries[2].inherits == ["Base two", "Base one"]
        assert arranged[0].entries[0].inherits == []

    def test_bases_without_an_entry_are_left_out(self):
        groups = single((Entry("indigo.Sub", "indigo.Sub"),))

        arranged = arrange(
            result(classes=[klass("indigo.Sub", bases=["indigo.Hidden"])]), groups
        )

        assert arranged[0].entries[0].inherits == []

    def test_base_in_another_group(self):
        groups = (
            Group("One", (Entry("Base", "indigo.Base"),)),
            Group("Two", (Entry("indigo.Sub", "indigo.Sub"),)),
        )

        arranged = arrange(
            result(
                classes=[
                    klass("indigo.Base"),
                    klass("indigo.Sub", bases=["indigo.Base"]),
                ]
            ),
            groups,
        )

        assert arranged[1].entries[0].inherits == ["Base"]


# MARK: nested classes
class TestNestedClasses:
    def test_nested_class_with_members_follows_its_parent(self):
        groups = single(
            (Entry("Plugin", "indigo.Plugin"), Entry("Next", "indigo.Next"))
        )

        arranged = arrange(
            result(
                classes=[
                    klass("indigo.Plugin", member("run")),
                    klass("indigo.Next"),
                    klass("indigo.Plugin.Thread", member("stop")),
                ]
            ),
            groups,
        )

        assert titles(arranged) == ["Plugin", "indigo.Plugin.Thread", "Next"]
        thread = arranged[0].entries[1]
        assert thread.klass.name == "indigo.Plugin.Thread"
        assert names(thread) == ["stop"]
        assert thread.note == ""
        assert thread.inherits == []
        assert not thread.missing_module

    def test_nested_class_without_members_is_dropped(self):
        groups = single((Entry("Plugin", "indigo.Plugin"),))

        arranged = arrange(
            result(classes=[klass("indigo.Plugin"), klass("indigo.Plugin.Empty")]),
            groups,
        )

        assert titles(arranged) == ["Plugin"]
        assert len(arranged) == 1

    def test_nested_class_of_a_class_without_an_entry_goes_to_other(self):
        groups = single((Entry("Plugin", "indigo.Plugin"),))

        arranged = arrange(
            result(
                classes=[
                    klass("indigo.Plugin"),
                    klass("indigo.Hidden"),
                    klass("indigo.Hidden.Thread", member("stop")),
                ]
            ),
            groups,
        )

        assert arranged[-1].title == OTHER
        assert titles(arranged[-1:]) == ["indigo.Hidden", "indigo.Hidden.Thread"]

    def test_nested_class_is_found_in_a_later_group(self):
        groups = (
            Group("One", (Entry("A", "indigo.A"),)),
            Group("Two", (Entry("B", "indigo.B"),)),
        )

        arranged = arrange(
            result(
                classes=[
                    klass("indigo.A"),
                    klass("indigo.B"),
                    klass("indigo.B.Inner", member("x")),
                ]
            ),
            groups,
        )

        assert titles(arranged[:1]) == ["A"]
        assert titles(arranged[1:]) == ["B", "indigo.B.Inner"]

    def test_several_levels_of_nesting(self):
        groups = single((Entry("Outer", "indigo.Outer"),))

        arranged = arrange(
            result(
                classes=[
                    klass("indigo.Outer"),
                    klass("indigo.Outer.Mid", member("a")),
                    klass("indigo.Outer.Mid.Inner", member("b")),
                ]
            ),
            groups,
        )

        assert titles(arranged) == [
            "Outer",
            "indigo.Outer.Mid",
            "indigo.Outer.Mid.Inner",
        ]
        assert len(arranged) == 1


# MARK: Other
class TestOther:
    def test_unplaced_class(self):
        device = klass("indigo.Device", member("run"))

        arranged = arrange(result(classes=[device]), ())

        assert len(arranged) == 1
        other = arranged[0]
        assert other.title == OTHER == "Other"
        assert other.note == "Not placed in a group yet: add these to `GROUPS`."
        assert [e.title for e in other.entries] == ["indigo.Device"]
        assert other.entries[0].klass is device
        assert names(other.entries[0]) == ["run"]

    def test_unplaced_module_member(self):
        arranged = arrange(
            result([module("indigo", member("debugger", Status.EMPTY))]), ()
        )

        entry = arranged[0].entries[0]
        assert arranged[0].title == OTHER
        assert entry.title == "indigo.debugger"
        assert entry.klass is None
        assert entry.members == [
            MemberResult("indigo.debugger", Kind.METHOD, Status.EMPTY, None)
        ]

    def test_module_rows_come_before_classes(self):
        arranged = arrange(
            result(
                [module("indigo", member("a"), member("b"))],
                [klass("indigo.C"), klass("indigo.D")],
            ),
            (),
        )

        assert titles(arranged) == ["indigo.a", "indigo.b", "indigo.C", "indigo.D"]

    def test_other_comes_after_the_groups(self):
        groups = single((Entry("A", "indigo.A"),))

        arranged = arrange(
            result(classes=[klass("indigo.A"), klass("indigo.B")]), groups
        )

        assert [g.title for g in arranged] == ["Group", OTHER]
        assert titles(arranged[1:]) == ["indigo.B"]

    def test_no_other_group_when_everything_is_placed(self):
        groups = single((Entry("A", "indigo.A", members=("indigo.a",)),))

        arranged = arrange(
            result([module("indigo", member("a"))], [klass("indigo.A")]), groups
        )

        assert [g.title for g in arranged] == ["Group"]

    def test_no_other_group_for_a_dropped_nested_class(self):
        groups = single((Entry("A", "indigo.A"),))

        arranged = arrange(
            result(classes=[klass("indigo.A"), klass("indigo.A.Empty")]), groups
        )

        assert [g.title for g in arranged] == ["Group"]

    def test_nothing_at_all(self):
        assert arrange(result(), ()) == []
