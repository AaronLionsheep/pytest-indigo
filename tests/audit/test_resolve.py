import ast
import json
import sys
import textwrap
from types import SimpleNamespace

import pytest

from pytest_indigo.api_versions import ApiVersion
from pytest_indigo.audit import resolve, run
from pytest_indigo.audit.resolve import (
    _MISSING,
    NOT_ENFORCEABLE,
    NOT_IN_INDIGO,
    AuditResult,
    Gate,
    MemberResult,
    Status,
    _assigned_to_self,
    _drift,
    audit,
    classify,
    classify_function,
    is_empty,
    lookup,
)
from pytest_indigo.audit.signatures import Param, ParamKind
from pytest_indigo.audit.stubs import Kind, StubModule, read_module
from pytest_indigo.decorators import (
    does_nothing,
    min_api_version,
    not_implemented,
    partially_implemented,
)


def stubs(init: str = "", **submodules: str) -> list[StubModule]:
    """Stub modules from source text: ``indigo`` first, then ``indigo.<name>``."""
    modules = [read_module("indigo", ast.parse(textwrap.dedent(init)))]
    for name, source in submodules.items():
        modules.append(
            read_module(f"indigo.{name}", ast.parse(textwrap.dedent(source)))
        )
    return modules


def audit_classes(init: str, mock, **submodules: str) -> dict:
    result = audit(stubs(init, **submodules), mock)
    return {klass.name: klass for klass in result.classes}


def statuses(members: list[MemberResult]) -> dict[str, Status]:
    return {member.name: member.status for member in members}


# Functions with each kind of body, for is_empty() and classify(). Their source is read from this file.
def docstring_only():
    """Only a docstring."""


def ellipsis_only(): ...


def pass_only():
    pass


def docstring_and_ellipsis():
    """Docstring."""
    ...  # noqa: PIE790


def docstring_and_pass():
    """Docstring."""
    pass  # noqa: PIE790


def pass_and_ellipsis():
    pass  # noqa: PIE790
    ...  # noqa: PIE790


def returns_value():
    return 1


def docstring_and_code():
    """Docstring."""
    return 1


def string_after_pass():
    pass  # noqa: PIE790
    "not a docstring"


def ellipsis_then_code():
    ...  # noqa: PIE790
    return 1


def decorator(f):
    return f


@decorator
def decorated_empty(): ...


@decorator
def decorated_real():
    return 1


async def async_empty(): ...


async def async_real():
    return 1


# MARK: lookup()
class TestLookup:
    def test_class_attribute(self):
        class Target:
            value = 1

        assert lookup(Target, "value") == 1

    def test_class_inherited_through_mro(self):
        class Base:
            value = 1

        class Target(Base):
            pass

        assert lookup(Target, "value") == 1

    def test_subclass_overrides_base(self):
        class Base:
            value = 1

        class Target(Base):
            value = 2

        assert lookup(Target, "value") == 2

    def test_instance_dict_wins_over_class(self):
        class Target:
            value = 1

        target = Target()
        target.value = 2

        assert lookup(target, "value") == 2

    def test_instance_falls_back_to_class(self):
        class Target:
            def method(self): ...

        assert lookup(Target(), "method") is Target.method

    def test_does_not_run_properties(self):
        class Target:
            @property
            def value(self):
                raise AssertionError("ran the property")

        assert isinstance(lookup(Target(), "value"), property)

    def test_missing(self):
        assert lookup(SimpleNamespace(), "value") is _MISSING
        assert lookup(SimpleNamespace, "value") is _MISSING

    @pytest.mark.parametrize("name", ["__str__", "__init__", "__eq__", "__hash__"])
    def test_object_members_do_not_count(self, name):
        class Target:
            pass

        assert lookup(Target, name) is _MISSING
        assert lookup(Target(), name) is _MISSING

    def test_dunder_defined_by_class_counts(self):
        class Target:
            def __str__(self):
                return "target"

        assert lookup(Target, "__str__") is Target.__str__
        assert lookup(Target(), "__str__") is Target.__str__


# MARK: classify()
class TestClassify:
    def test_missing(self):
        assert classify(_MISSING) is Status.MISSING

    def test_property_with_function(self):
        class Target:
            @property
            def value(self):
                return 1

        assert classify(vars(Target)["value"]) is Status.IMPLEMENTED

    def test_empty_property(self):
        class Target:
            @property
            def value(self): ...

        assert classify(vars(Target)["value"]) is Status.EMPTY

    def test_property_without_getter(self):
        assert classify(property()) is Status.EMPTY

    def test_not_implemented_property(self):
        class Target:
            @property
            @not_implemented
            def value(self): ...

        assert classify(vars(Target)["value"]) is Status.NOT_IMPLEMENTED

    def test_staticmethod(self):
        assert classify(staticmethod(returns_value)) is Status.IMPLEMENTED
        assert classify(staticmethod(pass_only)) is Status.EMPTY

    def test_classmethod(self):
        assert classify(classmethod(returns_value)) is Status.IMPLEMENTED
        assert classify(classmethod(pass_only)) is Status.EMPTY

    def test_not_implemented_staticmethod(self):
        assert classify(staticmethod(not_implemented(pass_only))) is (
            Status.NOT_IMPLEMENTED
        )

    def test_function(self):
        assert classify(returns_value) is Status.IMPLEMENTED
        assert classify(pass_only) is Status.EMPTY

    def test_partial_function(self):
        assert classify(partially_implemented()(returns_value)) is Status.PARTIAL

    @pytest.mark.parametrize("value", [1, "text", None, [], dict, len, dict.get])
    def test_values_classes_and_builtins_are_implemented(self, value):
        assert classify(value) is Status.IMPLEMENTED


# MARK: classify_function()
class TestClassifyFunction:
    def test_none_is_empty(self):
        assert classify_function(None) is Status.EMPTY

    def test_not_implemented(self):
        assert classify_function(not_implemented(returns_value)) is (
            Status.NOT_IMPLEMENTED
        )

    def test_partial(self):
        assert classify_function(partially_implemented("n")(pass_only)) is (
            Status.PARTIAL
        )

    def test_status_survives_min_api_version(self):
        outer = min_api_version("2.4")(not_implemented(returns_value))

        assert classify_function(outer) is Status.NOT_IMPLEMENTED

    def test_partial_survives_min_api_version(self):
        outer = min_api_version("2.4")(partially_implemented()(returns_value))

        assert classify_function(outer) is Status.PARTIAL

    def test_min_api_version_around_empty_function(self):
        assert classify_function(min_api_version("2.4")(ellipsis_only)) is Status.EMPTY

    def test_min_api_version_around_real_function(self):
        outer = min_api_version("2.4")(returns_value)

        assert classify_function(outer) is Status.IMPLEMENTED

    def test_plain_function_has_no_status(self):
        assert classify_function(returns_value) is Status.IMPLEMENTED

    def test_does_nothing_is_implemented(self):
        @does_nothing
        def callback(): ...

        assert classify_function(callback) is Status.IMPLEMENTED


# MARK: is_empty()
class TestIsEmpty:
    @pytest.mark.parametrize(
        "function",
        [
            docstring_only,
            ellipsis_only,
            pass_only,
            docstring_and_ellipsis,
            docstring_and_pass,
            pass_and_ellipsis,
            decorated_empty,
            async_empty,
        ],
    )
    def test_empty(self, function):
        assert is_empty(function)

    @pytest.mark.parametrize(
        "function",
        [
            returns_value,
            docstring_and_code,
            string_after_pass,
            ellipsis_then_code,
            decorated_real,
            async_real,
        ],
    )
    def test_not_empty(self, function):
        assert not is_empty(function)

    def test_method(self):
        class Target:
            def empty(self): ...

            def real(self):
                return 1

        assert is_empty(Target.empty)
        assert not is_empty(Target.real)

    def test_function_without_source_file(self):
        namespace = {}
        exec("def func(): pass", namespace)  # noqa: S102

        assert not is_empty(namespace["func"])

    def test_lambda_has_no_function_definition(self):
        assert not is_empty(lambda: None)

    def test_object_without_code(self):
        assert not is_empty(len)
        assert not is_empty(object())


# MARK: audit() modules and members
class TestAuditModules:
    def test_package_members_are_read_from_the_mock(self):
        class Mock:
            def implemented(self):
                return 1

            def empty(self): ...

            @not_implemented
            def todo(self): ...

            @partially_implemented()
            def partial(self):
                return 1

        result = audit(
            stubs(
                """
                def implemented(): ...
                def empty(): ...
                def todo(): ...
                def partial(): ...
                def absent(): ...
                """
            ),
            Mock(),
        )

        assert result.modules[0].present
        assert statuses(result.modules[0].members) == {
            "implemented": Status.IMPLEMENTED,
            "empty": Status.EMPTY,
            "todo": Status.NOT_IMPLEMENTED,
            "partial": Status.PARTIAL,
            "absent": Status.MISSING,
        }

    def test_member_result_fields(self):
        result = audit(stubs("x: int"), SimpleNamespace(x=1))

        assert result.modules[0].members == [
            MemberResult("x", Kind.ATTRIBUTE, Status.IMPLEMENTED, "int")
        ]

    def test_member_result_has_no_annotation_for_methods(self):
        result = audit(stubs("def f(): ..."), SimpleNamespace(f=returns_value))

        assert result.modules[0].members == [
            MemberResult("f", Kind.METHOD, Status.IMPLEMENTED, None)
        ]

    def test_class_member_annotation(self):
        class Thing:
            x: int

            def __init__(self):
                self.x = 1

        classes = audit_classes(
            'class Thing:\n    x: "int"', SimpleNamespace(Thing=Thing)
        )

        assert classes["indigo.Thing"].members == [
            MemberResult("x", Kind.ATTRIBUTE, Status.IMPLEMENTED, "int")
        ]

    def test_class_bases_keep_only_stub_classes_with_full_names(self):
        classes = audit_classes(
            """
            class Base: ...
            class Other: ...
            class Sub(Base, Unknown, dict[str, int], mod.Other, Other): ...
            """,
            SimpleNamespace(),
        )

        assert classes["indigo.Base"].bases == []
        assert classes["indigo.Sub"].bases == ["indigo.Base", "indigo.Other"]

    def test_class_bases_are_in_the_classs_own_module(self):
        classes = audit_classes(
            "class Base: ...",
            SimpleNamespace(),
            utils="class Base: ...\nclass Sub(Base): ...",
        )

        assert classes["indigo.utils.Sub"].bases == ["indigo.utils.Base"]

    def test_nested_class_is_a_base_by_qualname(self):
        classes = audit_classes(
            "class Outer:\n    class Inner: ...\nclass Sub(Outer.Inner): ...",
            SimpleNamespace(),
        )

        assert classes["indigo.Sub"].bases == ["indigo.Outer.Inner"]

    def test_instance_attribute_of_the_mock(self):
        result = audit(stubs("x: int"), SimpleNamespace(x=1))

        assert statuses(result.modules[0].members) == {"x": Status.IMPLEMENTED}

    def test_submodule_is_an_attribute_of_the_mock(self):
        result = audit(
            stubs(utils="def helper(): ..."),
            SimpleNamespace(utils=SimpleNamespace(helper=returns_value)),
        )

        assert [(m.name, m.present) for m in result.modules] == [
            ("indigo", True),
            ("indigo.utils", True),
        ]
        assert statuses(result.modules[1].members) == {"helper": Status.IMPLEMENTED}

    def test_missing_submodule(self):
        result = audit(
            stubs(utils="def helper(): ...\nclass Thing: ..."), SimpleNamespace()
        )

        assert not result.modules[1].present
        assert statuses(result.modules[1].members) == {
            "helper": Status.MISSING,
            "Thing": Status.MISSING,
        }
        assert result.classes[0].runtime is None
        assert statuses(result.classes[0].members) == {}

    def test_module_member_from_dot_import(self):
        init = "from . import utils"

        present = audit(stubs(init, utils=""), SimpleNamespace(utils=SimpleNamespace()))
        missing = audit(stubs(init, utils=""), SimpleNamespace())

        assert statuses(present.modules[0].members) == {"utils": Status.IMPLEMENTED}
        assert statuses(missing.modules[0].members) == {"utils": Status.MISSING}

    def test_class_member_of_module(self):
        class Thing: ...

        result = audit(
            stubs("class Thing: ...\nclass Gone: ..."), SimpleNamespace(Thing=Thing)
        )

        assert statuses(result.modules[0].members) == {
            "Thing": Status.IMPLEMENTED,
            "Gone": Status.MISSING,
        }

    def test_all_members(self):
        class Thing:
            def __init__(self):
                self.x = 1

        result = audit(
            stubs("def f(): ...\nclass Thing:\n    x: int"),
            SimpleNamespace(f=returns_value, Thing=Thing),
        )

        assert isinstance(result, AuditResult)
        assert [(m.name, m.status) for m in result.members()] == [
            ("f", Status.IMPLEMENTED),
            ("Thing", Status.IMPLEMENTED),
            ("x", Status.IMPLEMENTED),
        ]


# MARK: audit() class members
class TestAuditClassMembers:
    def test_missing_member_not_in_indigo(self, monkeypatch):
        monkeypatch.setitem(NOT_IN_INDIGO, "indigo.Thing.absent", "Not in Indigo.")

        class Thing:
            pass

        classes = audit_classes(
            "class Thing:\n    def absent(self): ...\n    def other(self): ...",
            SimpleNamespace(Thing=Thing),
        )

        absent, other = classes["indigo.Thing"].members
        assert (absent.status, absent.reason) == (
            Status.NOT_IN_INDIGO,
            "Not in Indigo.",
        )
        assert (other.status, other.reason) == (Status.MISSING, None)

    def test_member_not_in_indigo_keeps_its_status_when_the_mock_has_it(
        self, monkeypatch
    ):
        monkeypatch.setitem(NOT_IN_INDIGO, "indigo.Thing.present", "Not in Indigo.")

        class Thing:
            def present(self):
                return 1

        classes = audit_classes(
            "class Thing:\n    def present(self): ...", SimpleNamespace(Thing=Thing)
        )

        (present,) = classes["indigo.Thing"].members
        assert (present.status, present.reason) == (Status.IMPLEMENTED, None)

    def test_not_in_indigo_names_stub_members(self):
        """Every entry names a member of the stubs, so a typo can't hide a missing member."""
        names = {
            f"{klass.name}.{member.name}"
            for klass in run().classes
            for member in klass.members
        }

        assert set(resolve.NOT_IN_INDIGO) <= names

    def test_statuses(self):
        class Thing:
            def implemented(self):
                return 1

            def empty(self): ...

            @not_implemented
            def todo(self): ...

            @min_api_version("2.4")
            @partially_implemented()
            def partial(self):
                return 1

            @property
            def prop(self):
                return 1

        classes = audit_classes(
            """
            class Thing:
                def implemented(self): ...
                def empty(self): ...
                def todo(self): ...
                def partial(self): ...
                def absent(self): ...
                prop: int
            """,
            SimpleNamespace(Thing=Thing),
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "implemented": Status.IMPLEMENTED,
            "empty": Status.EMPTY,
            "todo": Status.NOT_IMPLEMENTED,
            "partial": Status.PARTIAL,
            "absent": Status.MISSING,
            "prop": Status.IMPLEMENTED,
        }

    def test_attribute_set_on_self_is_implemented(self):
        class Thing:
            def __init__(self):
                self.value = 1

        classes = audit_classes(
            "class Thing:\n    value: int\n    other: int", SimpleNamespace(Thing=Thing)
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "value": Status.IMPLEMENTED,
            "other": Status.MISSING,
        }

    def test_annotation_alone_is_missing(self):
        class Thing:
            value: int

        classes = audit_classes(
            "class Thing:\n    value: int", SimpleNamespace(Thing=Thing)
        )

        assert statuses(classes["indigo.Thing"].members) == {"value": Status.MISSING}

    def test_annotation_on_a_base_class_alone_is_missing(self):
        class Base:
            value: int

        class Thing(Base):
            pass

        classes = audit_classes(
            "class Thing:\n    value: int", SimpleNamespace(Thing=Thing)
        )

        assert statuses(classes["indigo.Thing"].members) == {"value": Status.MISSING}

    def test_attribute_set_on_self_in_a_base_class(self):
        class Base:
            def __init__(self):
                self.value = 1

        class Thing(Base):
            pass

        classes = audit_classes(
            "class Thing:\n    value: int", SimpleNamespace(Thing=Thing)
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "value": Status.IMPLEMENTED
        }

    def test_annotation_only_counts_for_attributes(self):
        class Thing:
            run: int

        classes = audit_classes(
            "class Thing:\n    def run(self): ...", SimpleNamespace(Thing=Thing)
        )

        assert statuses(classes["indigo.Thing"].members) == {"run": Status.MISSING}

    def test_dunder_provided_only_by_object_is_missing(self):
        class Thing:
            def __len__(self):
                return 0

        classes = audit_classes(
            "class Thing:\n    def __len__(self): ...\n    def __str__(self): ...",
            SimpleNamespace(Thing=Thing),
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "__len__": Status.IMPLEMENTED,
            "__str__": Status.MISSING,
        }

    def test_inherited_member(self):
        class Base:
            def run(self):
                return 1

        class Thing(Base):
            pass

        classes = audit_classes(
            "class Thing:\n    def run(self): ...", SimpleNamespace(Thing=Thing)
        )

        assert statuses(classes["indigo.Thing"].members) == {"run": Status.IMPLEMENTED}

    def test_member_inherited_from_the_standard_library_is_missing(self):
        """Indigo's JSONDateEncoder.default converts datetimes; json.JSONEncoder.default raises TypeError."""

        class Encoder(json.JSONEncoder):
            def encode(self, o):
                return super().encode(o)

        classes = audit_classes(
            """
            class Encoder:
                def default(self, o): ...
                def encode(self, o): ...
                def iterencode(self, o): ...
            """,
            SimpleNamespace(Encoder=Encoder),
        )

        (default, encode, iterencode) = classes["indigo.Encoder"].members
        assert (default.status, default.drift) == (Status.MISSING, ())
        assert encode.status is Status.IMPLEMENTED
        assert iterencode.status is Status.MISSING

    def test_member_inherited_from_a_builtin_is_missing(self):
        class ValidationError(Exception):
            pass

        classes = audit_classes(
            "class ValidationError:\n    def __init__(self, message): ...",
            SimpleNamespace(ValidationError=ValidationError),
        )

        assert statuses(classes["indigo.ValidationError"].members) == {
            "__init__": Status.MISSING
        }

    def test_base_class_member_named_in_the_class_body_is_implemented(self):
        class Values(dict):
            keys = dict.keys

        classes = audit_classes(
            "class Values:\n    def keys(self): ...\n    def items(self): ...",
            SimpleNamespace(Values=Values),
        )

        assert statuses(classes["indigo.Values"].members) == {
            "keys": Status.IMPLEMENTED,
            "items": Status.MISSING,
        }

    def test_module_member_inherited_from_outside_is_missing(self):
        class Mock(dict):
            def run(self):
                return 1

        result = audit(stubs("def run(): ...\ndef keys(): ..."), Mock())

        assert statuses(result.modules[0].members) == {
            "run": Status.IMPLEMENTED,
            "keys": Status.MISSING,
        }


# MARK: anchors: exports
class TestAnchorExports:
    def test_exported_class(self):
        class Device: ...

        classes = audit_classes("class Device: ...", SimpleNamespace(Device=Device))

        assert classes["indigo.Device"].runtime is Device
        assert classes["indigo.Device"].via == "indigo.Device"

    def test_missing_class(self):
        classes = audit_classes(
            "class Device:\n    def run(self): ...", SimpleNamespace()
        )

        assert classes["indigo.Device"].runtime is None
        assert classes["indigo.Device"].via is None
        assert statuses(classes["indigo.Device"].members) == {"run": Status.MISSING}

    def test_export_that_is_not_a_class_is_ignored(self):
        classes = audit_classes("class Device: ...", SimpleNamespace(Device=1))

        assert classes["indigo.Device"].runtime is None

    def test_submodule_export(self):
        class Helper: ...

        classes = audit_classes(
            "",
            SimpleNamespace(utils=SimpleNamespace(Helper=Helper)),
            utils="class Helper: ...",
        )

        assert classes["indigo.utils.Helper"].runtime is Helper
        assert classes["indigo.utils.Helper"].via == "indigo.utils.Helper"

    def test_nested_class_is_not_looked_up_in_the_module(self):
        class Inner: ...

        classes = audit_classes(
            "class Outer:\n    class Inner: ...", SimpleNamespace(Inner=Inner)
        )

        assert classes["indigo.Outer.Inner"].runtime is None


# MARK: anchors: attributes
class TestAnchorAttributes:
    def test_type_of_a_module_attribute(self):
        class Devices: ...

        classes = audit_classes(
            "class Devices: ...\ndevices: Devices",
            SimpleNamespace(devices=Devices()),
        )

        assert classes["indigo.Devices"].runtime is Devices
        assert classes["indigo.Devices"].via == "indigo.devices"

    def test_string_annotation(self):
        class Devices: ...

        classes = audit_classes(
            'class Devices: ...\ndevices: "Devices"',
            SimpleNamespace(devices=Devices()),
        )

        assert classes["indigo.Devices"].via == "indigo.devices"

    def test_export_wins_over_attribute(self):
        class Devices: ...

        classes = audit_classes(
            "class Devices: ...\ndevices: Devices",
            SimpleNamespace(Devices=Devices, devices=Devices()),
        )

        assert classes["indigo.Devices"].via == "indigo.Devices"

    def test_annotation_that_is_not_a_stub_class(self):
        classes = audit_classes("count: int", SimpleNamespace(count=3))

        assert classes == {}

    def test_method_is_not_followed(self):
        class Devices: ...

        classes = audit_classes(
            "class Devices: ...\ndef devices(): ...", SimpleNamespace(devices=Devices())
        )

        assert classes["indigo.Devices"].runtime is None

    def test_attribute_missing_from_the_mock(self):
        classes = audit_classes(
            "class Devices: ...\ndevices: Devices", SimpleNamespace()
        )

        assert classes["indigo.Devices"].runtime is None

    def test_descriptors_are_skipped(self):
        class Devices: ...

        class Mock:
            @property
            def devices(self):
                raise AssertionError("ran the property")

            @property
            def other(self):
                raise AssertionError("ran the property")

        classes = audit_classes(
            "class Devices: ...\ndevices: Devices\nother: Devices", Mock()
        )

        assert classes["indigo.Devices"].runtime is None

    def test_same_class_found_twice_keeps_the_first(self):
        class Devices: ...

        classes = audit_classes(
            "class Devices: ...\nfirst: Devices\nsecond: Devices",
            SimpleNamespace(first=Devices(), second=Devices()),
        )

        assert classes["indigo.Devices"].via == "indigo.first"

    def test_follows_attributes_of_the_found_class(self):
        class Folders: ...

        class Devices:
            def __init__(self):
                self.folders = Folders()

        classes = audit_classes(
            """
            class Folders: ...
            class Devices:
                folders: Folders
            devices: Devices
            """,
            SimpleNamespace(devices=Devices()),
        )

        assert classes["indigo.Folders"].runtime is Folders
        assert classes["indigo.Folders"].via == "indigo.devices.folders"

    def test_follows_attributes_declared_on_stub_base_classes(self):
        class Folders: ...

        class Devices:
            def __init__(self):
                self.folders = Folders()

        classes = audit_classes(
            """
            class Folders: ...
            class Base:
                folders: Folders
            class Devices(Base): ...
            devices: Devices
            """,
            SimpleNamespace(devices=Devices()),
        )

        assert classes["indigo.Folders"].via == "indigo.devices.folders"

    def test_follows_through_several_levels_of_stub_bases(self):
        class Leaf: ...

        class Devices:
            def __init__(self):
                self.leaf = Leaf()

        classes = audit_classes(
            """
            class Leaf: ...
            class Root:
                leaf: Leaf
            class Middle(Root): ...
            class Devices(Middle): ...
            devices: Devices
            """,
            SimpleNamespace(devices=Devices()),
        )

        assert classes["indigo.Leaf"].via == "indigo.devices.leaf"

    def test_stub_base_that_is_not_a_stub_class_is_ignored(self):
        class Devices: ...

        classes = audit_classes(
            "class Devices(Unknown, dict[str, int]): ...\ndevices: Devices",
            SimpleNamespace(devices=Devices()),
        )

        assert classes["indigo.Devices"].via == "indigo.devices"

    def test_attributes_of_a_submodule(self):
        class Thing: ...

        classes = audit_classes(
            "",
            SimpleNamespace(utils=SimpleNamespace(thing=Thing())),
            utils="class Thing: ...\nthing: Thing",
        )

        assert classes["indigo.utils.Thing"].via == "indigo.utils.thing"

    def test_nested_attribute_type_is_not_followed_across_modules(self):
        class Thing: ...

        classes = audit_classes(
            "thing: Thing",
            SimpleNamespace(thing=Thing()),
            utils="class Thing: ...",
        )

        assert classes["indigo.utils.Thing"].runtime is None


# MARK: anchors: hierarchy
class TestAnchorHierarchy:
    def test_base_of_a_found_class(self):
        class BaseElem: ...

        class Device(BaseElem): ...

        classes = audit_classes(
            "class BaseElem: ...\nclass Device(BaseElem): ...",
            SimpleNamespace(Device=Device),
        )

        assert classes["indigo.BaseElem"].runtime is BaseElem
        assert classes["indigo.BaseElem"].via == "base of indigo.Device"

    def test_subclass_of_a_found_class(self):
        class BaseElem: ...

        class Folder(BaseElem): ...

        classes = audit_classes(
            "class BaseElem: ...\nclass Folder(BaseElem): ...",
            SimpleNamespace(BaseElem=BaseElem),
        )

        assert classes["indigo.Folder"].runtime is Folder
        assert classes["indigo.Folder"].via == "subclass of indigo.BaseElem"

    def test_subclass_of_a_subclass(self):
        class Root: ...

        class Middle(Root): ...

        class Leaf(Middle): ...

        classes = audit_classes(
            "class Root: ...\nclass Leaf: ...", SimpleNamespace(Root=Root)
        )

        assert classes["indigo.Leaf"].runtime is Leaf
        assert classes["indigo.Leaf"].via == "subclass of indigo.Root"

    def test_classes_without_a_stub_are_ignored(self):
        class Unrelated: ...

        class Device(Unrelated): ...

        classes = audit_classes("class Device: ...", SimpleNamespace(Device=Device))

        assert list(classes) == ["indigo.Device"]

    def test_needs_more_than_one_pass(self):
        # Device is exported. Pass 1 finds Middle (base of Device). Only in pass 2 is Middle's own
        # subclass, Sibling, reached. Pass 3 finds nothing new and the loop ends.
        class Middle: ...

        class Device(Middle): ...

        class Sibling(Middle): ...

        classes = audit_classes(
            "class Middle: ...\nclass Device(Middle): ...\nclass Sibling(Middle): ...",
            SimpleNamespace(Device=Device),
        )

        assert classes["indigo.Middle"].via == "base of indigo.Device"
        assert classes["indigo.Sibling"].runtime is Sibling
        assert classes["indigo.Sibling"].via == "subclass of indigo.Middle"

    def test_hierarchy_stays_within_the_module_of_the_found_class(self):
        class Base: ...

        class Device(Base): ...

        classes = audit_classes(
            "class Device: ...",
            SimpleNamespace(Device=Device),
            utils="class Base: ...",
        )

        assert classes["indigo.utils.Base"].runtime is None

    def test_first_found_wins(self):
        class Base: ...

        class Device(Base): ...

        classes = audit_classes(
            "class Base: ...\nclass Device(Base): ...",
            SimpleNamespace(Base=Base, Device=Device),
        )

        assert classes["indigo.Base"].via == "indigo.Base"


# MARK: anchors: nesting
class TestAnchorNesting:
    def test_nested_in_a_found_class(self):
        class Outer:
            class Inner: ...

        classes = audit_classes(
            "class Outer:\n    class Inner: ...", SimpleNamespace(Outer=Outer)
        )

        assert classes["indigo.Outer.Inner"].runtime is Outer.Inner
        assert classes["indigo.Outer.Inner"].via == "nested in indigo.Outer"

    def test_deeply_nested_needs_more_than_one_pass(self):
        class Outer:
            class Middle:
                class Inner: ...

        classes = audit_classes(
            """
            class Outer:
                class Middle:
                    class Inner: ...
            """,
            SimpleNamespace(Outer=Outer),
        )

        assert classes["indigo.Outer.Middle.Inner"].runtime is Outer.Middle.Inner
        assert classes["indigo.Outer.Middle.Inner"].via == (
            "nested in indigo.Outer.Middle"
        )

    def test_nested_found_by_hierarchy_is_followed(self):
        class Base:
            class Inner: ...

        class Outer(Base): ...

        classes = audit_classes(
            "class Base:\n    class Inner: ...\nclass Outer(Base): ...",
            SimpleNamespace(Outer=Outer),
        )

        assert classes["indigo.Base.Inner"].via == "nested in indigo.Base"

    def test_nested_class_missing_from_the_runtime(self):
        class Outer: ...

        classes = audit_classes(
            "class Outer:\n    class Inner: ...", SimpleNamespace(Outer=Outer)
        )

        assert classes["indigo.Outer.Inner"].runtime is None

    def test_nested_in_a_class_that_is_not_found(self):
        classes = audit_classes("class Outer:\n    class Inner: ...", SimpleNamespace())

        assert classes["indigo.Outer.Inner"].runtime is None

    def test_nested_attribute_that_is_not_a_class(self):
        class Outer:
            Inner = 1

        classes = audit_classes(
            "class Outer:\n    class Inner: ...", SimpleNamespace(Outer=Outer)
        )

        assert classes["indigo.Outer.Inner"].runtime is None


# MARK: anchors: stub subclasses
class TestAnchorStubSubclasses:
    def test_members_looked_up_on_the_stub_subclass(self):
        class Impl:
            def run(self):
                return 1

        classes = audit_classes(
            "class Base:\n    def run(self): ...\nclass Sub(Base): ...",
            SimpleNamespace(Sub=Impl),
        )

        assert classes["indigo.Base"].runtime is Impl
        assert classes["indigo.Base"].via == "stub subclass indigo.Sub"
        assert statuses(classes["indigo.Base"].members) == {"run": Status.IMPLEMENTED}

    def test_indirect_subclass_found_in_stub_order(self):
        class Impl: ...

        classes = audit_classes(
            "class Root: ...\nclass Middle(Root): ...\nclass Leaf(Middle): ...",
            SimpleNamespace(Leaf=Impl),
        )

        assert classes["indigo.Root"].via == "stub subclass indigo.Leaf"
        assert classes["indigo.Middle"].via == "stub subclass indigo.Leaf"

    def test_skips_stub_subclasses_that_were_not_found(self):
        class Impl: ...

        classes = audit_classes(
            "class Base: ...\nclass Unfound(Base): ...\nclass Found(Base): ...",
            SimpleNamespace(Found=Impl),
        )

        assert classes["indigo.Base"].via == "stub subclass indigo.Found"
        assert classes["indigo.Unfound"].runtime is None

    def test_no_subclass_found(self):
        classes = audit_classes(
            "class Base: ...\nclass Sub(Base): ...", SimpleNamespace()
        )

        assert classes["indigo.Base"].runtime is None
        assert classes["indigo.Sub"].runtime is None

    def test_unrelated_classes_are_not_subclasses(self):
        class Impl: ...

        classes = audit_classes(
            "class Base: ...\nclass Other: ...", SimpleNamespace(Other=Impl)
        )

        assert classes["indigo.Base"].runtime is None

    def test_subclasses_in_other_modules_do_not_count(self):
        class Impl: ...

        classes = audit_classes(
            "class Base: ...",
            SimpleNamespace(utils=SimpleNamespace(Base=Impl)),
            utils="class Base: ...",
        )

        assert classes["indigo.Base"].runtime is None
        assert classes["indigo.utils.Base"].runtime is Impl

    def test_subclass_with_unrelated_base(self):
        class Impl: ...

        classes = audit_classes(
            "class Base: ...\nclass Other(Unknown): ...",
            SimpleNamespace(Other=Impl),
        )

        assert classes["indigo.Base"].runtime is None


# MARK: _drift()
REGULAR = ParamKind.POSITIONAL_OR_KEYWORD
STUB_A = (Param("a", REGULAR),)


class TestDrift:
    def test_matching_function(self):
        def func(a): ...

        assert _drift(STUB_A, func) == ()

    def test_differing_function(self):
        def func(b): ...

        assert _drift(STUB_A, func) == ("missing `a`", "extra `b`")

    def test_staticmethod_is_unwrapped(self):
        def func(b): ...

        assert _drift(STUB_A, staticmethod(func)) == ("missing `a`", "extra `b`")

    def test_matching_staticmethod(self):
        def func(a): ...

        assert _drift(STUB_A, staticmethod(func)) == ()

    def test_classmethod_ignores_cls(self):
        def func(cls, a): ...

        assert _drift(STUB_A, classmethod(func)) == ()

    def test_differing_classmethod(self):
        def func(cls, b): ...

        assert _drift(STUB_A, classmethod(func)) == ("missing `a`", "extra `b`")

    def test_decorated_function_is_seen_through(self):
        def func(b): ...

        assert _drift(STUB_A, not_implemented(func)) == ("missing `a`", "extra `b`")

    def test_no_stub_parameters_to_compare(self):
        def func(b): ...

        assert _drift(None, func) == ()

    def test_property_is_not_compared(self):
        class Thing:
            @property
            def a(self): ...

        assert _drift(STUB_A, vars(Thing)["a"]) == ()

    def test_class_is_not_compared(self):
        class Thing:
            def __init__(self, b): ...

        assert _drift(STUB_A, Thing) == ()

    @pytest.mark.parametrize("value", [1, "text", None, [], _MISSING])
    def test_values_are_not_compared(self, value):
        assert _drift(STUB_A, value) == ()

    def test_c_callable_without_a_signature_is_not_compared(self):
        assert _drift(STUB_A, max) == ()

    def test_audit_reports_drift_on_module_and_class_members(self):
        class Thing:
            def run(self, b): ...

            @staticmethod
            def make(b): ...

            @classmethod
            def build(cls, b): ...

            @property
            def prop(self): ...

            def same(self, a): ...

        classes = audit_classes(
            """
            class Thing:
                def run(self, a): ...
                def make(a): ...
                def build(cls, a): ...
                def prop(self, a): ...
                def same(self, a): ...
                def absent(self, a): ...
                attr: int
            """,
            SimpleNamespace(Thing=Thing),
        )
        drifts = {m.name: m.drift for m in classes["indigo.Thing"].members}

        missing_a = ("missing `a`", "extra `b`")
        assert drifts == {
            "run": missing_a,
            "make": missing_a,
            "build": missing_a,
            "prop": (),
            "same": (),
            "absent": (),
            "attr": (),
        }

    def test_audit_reports_drift_on_module_functions(self):
        result = audit(
            stubs("def f(a): ...\ndef g(a): ..."),
            SimpleNamespace(f=returns_value, g=lambda a: None),
        )

        assert [(m.name, m.drift) for m in result.modules[0].members] == [
            ("f", ("missing `a`",)),
            ("g", ()),
        ]


# MARK: _assigned_to_self()
class AssignsToSelf:
    annotation_only: int

    def __init__(self):
        self.plain = 1
        self.annotated: int = 2
        self.first, self.second = 1, 2
        sys.not_self = 3
        print(self.just_read)

    def later(self):
        self.in_another_method = 4

        def inner():
            self.in_nested_function = 5

        class Local:
            def method(self):
                self.in_nested_class = 6


class InheritsFromAssigner(AssignsToSelf):
    def __init__(self):
        self.own = 1


class TestAssignedToSelf:
    def test_assignments_in_any_method(self):
        assigned = _assigned_to_self(AssignsToSelf)

        assert {"plain", "in_another_method"} <= assigned

    def test_annotated_and_tuple_assignments(self):
        assigned = _assigned_to_self(AssignsToSelf)

        assert {"annotated", "first", "second"} <= assigned

    def test_nested_functions_and_classes_are_included(self):
        assert {"in_nested_function", "in_nested_class"} <= _assigned_to_self(
            AssignsToSelf
        )

    def test_exactly_the_assigned_names(self):
        assert _assigned_to_self(AssignsToSelf) == frozenset(
            {
                "plain",
                "annotated",
                "first",
                "second",
                "in_another_method",
                "in_nested_function",
                "in_nested_class",
            }
        )

    def test_other_objects_and_reads_are_not_included(self):
        assigned = _assigned_to_self(AssignsToSelf)

        assert "not_self" not in assigned
        assert "just_read" not in assigned
        assert "annotation_only" not in assigned

    def test_only_the_classs_own_methods(self):
        assert _assigned_to_self(InheritsFromAssigner) == frozenset({"own"})

    def test_class_without_assignments(self):
        class Empty:
            def method(self):
                return 1

        assert _assigned_to_self(Empty) == frozenset()

    def test_builtin_class(self):
        assert _assigned_to_self(dict) == frozenset()
        assert _assigned_to_self(int) == frozenset()

    def test_class_without_source(self):
        namespace = {}
        exec("class Dynamic:\n    def __init__(self):\n        self.x = 1", namespace)  # noqa: S102

        assert _assigned_to_self(namespace["Dynamic"]) == frozenset()

    def test_class_defined_in_a_function_is_dedented(self):
        class Local:
            def __init__(self):
                self.value = 1

        assert _assigned_to_self(Local) == frozenset({"value"})

    def test_instance_attribute_set_in_init_is_implemented(self):
        classes = audit_classes(
            "class Thing:\n    logger: str\n    other: str",
            SimpleNamespace(Thing=type("Thing", (AssignsToSelf,), {})),
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "logger": Status.MISSING,
            "other": Status.MISSING,
        }

    def test_attribute_assigned_in_init(self):
        classes = audit_classes(
            "class Thing:\n    plain: str\n    missing: str",
            SimpleNamespace(Thing=AssignsToSelf),
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "plain": Status.IMPLEMENTED,
            "missing": Status.MISSING,
        }

    def test_attribute_assigned_in_a_base_class_init(self):
        classes = audit_classes(
            "class Thing:\n    plain: str\n    own: str\n    missing: str",
            SimpleNamespace(Thing=InheritsFromAssigner),
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "plain": Status.IMPLEMENTED,
            "own": Status.IMPLEMENTED,
            "missing": Status.MISSING,
        }

    def test_unannotated_stub_attribute_assigned_in_init(self):
        classes = audit_classes(
            "class Thing:\n    plain = 1", SimpleNamespace(Thing=AssignsToSelf)
        )

        assert statuses(classes["indigo.Thing"].members) == {
            "plain": Status.IMPLEMENTED
        }

    def test_method_stub_member_is_not_helped_by_self_assignment(self):
        classes = audit_classes(
            "class Thing:\n    def plain(self): ...",
            SimpleNamespace(Thing=AssignsToSelf),
        )

        assert statuses(classes["indigo.Thing"].members) == {"plain": Status.MISSING}


# MARK: api versions
def version_map(**added: str) -> dict[str, ApiVersion]:
    """A version map from ``{"indigo_Device_name": "3.7"}``-style entries: underscores stand for dots."""
    return {
        key.replace("_", "."): ApiVersion(key.replace("_", "."), version, "test")
        for key, version in added.items()
    }


def gates_of(result: AuditResult) -> dict[str, tuple[Gate, ...]]:
    return {
        f"{owner.name}.{member.name}": member.gates
        for owner in [*result.modules, *result.classes]
        for member in owner.members
        if member.gates
    }


class TestVersions:
    def test_no_map_and_no_gate_means_no_gates(self):
        result = audit(stubs("def f(): ..."), SimpleNamespace(f=returns_value))

        assert gates_of(result) == {}
        assert result.unknown_versions == []

    def test_enforced_member(self):
        @min_api_version("3.7")
        def f():
            return 1

        result = audit(
            stubs("def f(): ..."), SimpleNamespace(f=f), version_map(indigo_f="3.7")
        )

        assert gates_of(result) == {"indigo.f": (Gate(None, "3.7", "3.7"),)}
        assert result.unknown_versions == []

    def test_member_the_mock_does_not_gate(self):
        result = audit(
            stubs("def f(): ..."),
            SimpleNamespace(f=returns_value),
            version_map(indigo_f="3.7"),
        )

        assert gates_of(result) == {"indigo.f": (Gate(None, "3.7", None),)}

    def test_member_missing_from_the_mock(self):
        result = audit(
            stubs("def f(): ..."), SimpleNamespace(), version_map(indigo_f="3.7")
        )

        assert gates_of(result) == {"indigo.f": (Gate(None, "3.7", None),)}

    def test_gate_with_a_different_version(self):
        @min_api_version("3.6")
        def f():
            return 1

        result = audit(
            stubs("def f(): ..."), SimpleNamespace(f=f), version_map(indigo_f="3.7")
        )

        assert gates_of(result) == {"indigo.f": (Gate(None, "3.7", "3.6"),)}

    def test_gate_the_map_does_not_list(self):
        @min_api_version("3.6")
        def f():
            return 1

        result = audit(stubs("def f(): ..."), SimpleNamespace(f=f))

        assert gates_of(result) == {"indigo.f": (Gate(None, None, "3.6"),)}

    def test_parameter(self):
        @min_api_version("3.7", params=["b"])
        def f(a, b=None):
            return 1

        result = audit(
            stubs("def f(a, b=None): ..."),
            SimpleNamespace(f=f),
            version_map(indigo_f_b="3.7"),
        )

        assert gates_of(result) == {"indigo.f": (Gate("b", "3.7", "3.7"),)}
        assert result.unknown_versions == []

    def test_parameters_are_listed_in_name_order_after_the_member(self):
        @min_api_version("3.7", params=["b"])
        @min_api_version("3.2", params=["a"])
        @min_api_version("3.0")
        def f(a=None, b=None):
            return 1

        result = audit(
            stubs("def f(a=None, b=None): ..."),
            SimpleNamespace(f=f),
            version_map(indigo_f_a="3.2", indigo_f="3.0"),
        )

        assert gates_of(result)["indigo.f"] == (
            Gate(None, "3.0", "3.0"),
            Gate("a", "3.2", "3.2"),
            Gate("b", None, "3.7"),
        )

    def test_parameter_the_stub_does_not_have_is_unknown(self):
        result = audit(
            stubs("def f(a): ..."),
            SimpleNamespace(f=returns_value),
            version_map(indigo_f_nope="3.7", indigo_g="1.0", indigo_f_a="2.0"),
        )

        assert result.unknown_versions == ["indigo.f.nope", "indigo.g"]
        assert gates_of(result) == {"indigo.f": (Gate("a", "2.0", None),)}

    def test_class_member_and_a_member_with_the_same_prefix(self):
        class Device:
            @min_api_version("2.0")
            def go(self): ...

        result = audit(
            stubs("class Device:\n    def go(self): ..."),
            SimpleNamespace(Device=Device),
            version_map(indigo_Device_go="2.0"),
        )

        assert gates_of(result) == {"indigo.Device.go": (Gate(None, "2.0", "2.0"),)}
        assert result.unknown_versions == []

    def test_property_staticmethod_and_classmethod(self):
        class Device:
            @property
            @min_api_version("1.0")
            def prop(self):
                return 1

            @staticmethod
            @min_api_version("1.1")
            def static():
                return 1

            @classmethod
            @min_api_version("1.2")
            def klass(cls):
                return 1

        result = audit(
            stubs(
                "class Device:\n    @property\n    def prop(self): ...\n"
                "    @staticmethod\n    def static(): ...\n"
                "    @classmethod\n    def klass(cls): ..."
            ),
            SimpleNamespace(Device=Device),
            version_map(
                indigo_Device_prop="1.0",
                indigo_Device_static="1.1",
                indigo_Device_klass="1.2",
            ),
        )

        assert gates_of(result) == {
            "indigo.Device.prop": (Gate(None, "1.0", "1.0"),),
            "indigo.Device.static": (Gate(None, "1.1", "1.1"),),
            "indigo.Device.klass": (Gate(None, "1.2", "1.2"),),
        }

    def test_gated_class_and_its_subclass(self):
        @min_api_version("2.6")
        class Encoder: ...

        class Sub(Encoder): ...

        result = audit(
            stubs("class Encoder: ...\nclass Sub: ..."),
            SimpleNamespace(Encoder=Encoder, Sub=Sub),
            version_map(indigo_Encoder="2.6"),
        )

        # The subclass isn't a member of the module's stub, but a gate on a module member is read from the class itself
        assert gates_of(result) == {"indigo.Encoder": (Gate(None, "2.6", "2.6"),)}

    def test_member_a_decorator_cannot_gate(self):
        name = "indigo.kStateImageSel.NoImage"
        assert name in NOT_ENFORCEABLE

        result = audit(
            stubs("class kStateImageSel:\n    NoImage: int"),
            SimpleNamespace(kStateImageSel=SimpleNamespace(NoImage=1)),
            version_map(indigo_kStateImageSel_NoImage="3.0"),
        )

        assert gates_of(result) == {
            name: (Gate(None, "3.0", None, NOT_ENFORCEABLE[name]),)
        }

    def test_enforced_member_has_no_reason_even_if_listed(self):
        @min_api_version("1.11")
        def f():
            return 1

        result = audit(
            stubs("def f(): ..."),
            SimpleNamespace(f=f),
            {"indigo.f": ApiVersion("indigo.f", "1.11", "x")},
        )

        assert gates_of(result)["indigo.f"][0].reason is None
