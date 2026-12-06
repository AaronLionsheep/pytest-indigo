import ast
import textwrap

import pytest

from pytest_indigo.audit.signatures import Param, ParamKind
from pytest_indigo.audit.stubs import (
    Kind,
    StubMember,
    is_public,
    read_module,
    read_stubs,
)

from .conftest import WriteStubs

SELF = Param("self", ParamKind.POSITIONAL_OR_KEYWORD)


def module_of(source: str, name: str = "indigo"):
    return read_module(name, ast.parse(textwrap.dedent(source)))


# MARK: is_public()
class TestIsPublic:
    @pytest.mark.parametrize("name", ["name", "Name", "__len__", "__init__"])
    def test_public(self, name):
        assert is_public(name)

    @pytest.mark.parametrize("name", ["_name", "__name", "_name_", "_"])
    def test_private(self, name):
        assert not is_public(name)


# MARK: read_stubs()
class TestReadStubs:
    def test_package_name_drops_stubs_suffix(self, write_stubs: WriteStubs):
        modules = read_stubs(write_stubs(""))

        assert [m.name for m in modules] == ["indigo"]

    def test_init_first_then_submodules_sorted(self, write_stubs: WriteStubs):
        modules = read_stubs(write_stubs("", zebra="", alpha=""))

        assert [m.name for m in modules] == ["indigo", "indigo.alpha", "indigo.zebra"]

    def test_submodule_members(self, write_stubs: WriteStubs):
        modules = read_stubs(write_stubs("", utils="def helper() -> None: ..."))

        assert modules[1].members == {
            "helper": StubMember("helper", Kind.METHOD, params=())
        }

    def test_ignores_other_files(self, write_stubs: WriteStubs):
        path = write_stubs("")
        (path / "notes.txt").write_text("nope")

        assert [m.name for m in read_stubs(path)] == ["indigo"]


# MARK: read_module() members
class TestReadModuleMembers:
    def test_function(self):
        module = module_of("def f(): ...\nasync def g(): ...")

        assert module.members == {
            "f": StubMember("f", Kind.METHOD, params=()),
            "g": StubMember("g", Kind.METHOD, params=()),
        }

    def test_annotated_attribute(self):
        module = module_of("x: int\ny: list[str]")

        assert module.members["x"] == StubMember("x", Kind.ATTRIBUTE, "int")
        assert module.members["y"] == StubMember("y", Kind.ATTRIBUTE, "list[str]")

    def test_string_annotation_is_unquoted(self):
        module = module_of('device: "Device"')

        assert module.members["device"].annotation == "Device"

    def test_plain_assignment(self):
        module = module_of("X = 1")

        assert module.members == {"X": StubMember("X", Kind.ATTRIBUTE)}

    def test_class_is_a_member(self):
        module = module_of("class Device: ...")

        assert module.members == {"Device": StubMember("Device", Kind.CLASS)}

    def test_from_dot_import_is_a_module_member(self):
        module = module_of("from . import utils, other as renamed")

        assert module.members == {
            "utils": StubMember("utils", Kind.MODULE),
            "renamed": StubMember("renamed", Kind.MODULE),
        }

    @pytest.mark.parametrize(
        "source",
        [
            "import os",
            "from os import path",
            "from .utils import helper",
            "from .. import utils",
            "print('hello')",
            "a.b = 1",
            "a, b = 1, 2",
        ],
    )
    def test_ignored_statements(self, source):
        assert module_of(source).members == {}

    def test_private_names_skipped(self):
        module = module_of(
            "def _f(): ...\n_x: int\n_Y = 1\nclass _C: ...\ndef public(): ..."
        )

        assert list(module.members) == ["public"]

    def test_private_class_is_still_read(self):
        module = module_of("class _C:\n    x: int")

        assert "indigo._C" not in module.members
        assert list(module.classes["_C"].members) == ["x"]

    def test_overloads_counted_once(self):
        module = module_of(
            """
            from typing import overload

            @overload
            def f(a: int) -> int: ...
            @overload
            def f(a: str) -> str: ...
            def f(a): ...
            """
        )

        assert list(module.members) == ["f"]

    def test_first_declaration_wins(self):
        module = module_of("x: int\nx = 1")

        assert module.members["x"] == StubMember("x", Kind.ATTRIBUTE, "int")


# MARK: read_module() classes
class TestReadModuleClasses:
    def test_class_attributes(self):
        module = module_of("class Device(Base, mod.Other):\n    pass")
        device = module.classes["Device"]

        assert device.module == "indigo"
        assert device.qualname == "Device"
        assert device.name == "indigo.Device"
        assert device.bases == ["Base", "mod.Other"]

    def test_dunders_kept_and_private_skipped(self):
        module = module_of(
            """
            class Device:
                def __len__(self): ...
                def _hidden(self): ...
                def __mangled(self): ...
                def run(self): ...
            """
        )

        assert list(module.classes["Device"].members) == ["__len__", "run"]

    def test_member_kinds(self):
        module = module_of(
            """
            class Device:
                @property
                def name(self) -> str: ...
                @name.setter
                def name(self, value: str) -> None: ...
                @staticmethod
                def make(): ...
                value: int
                other = 3
                def run(self): ...
            """
        )

        assert module.classes["Device"].members == {
            "name": StubMember("name", Kind.PROPERTY),
            "make": StubMember("make", Kind.METHOD, params=()),
            "value": StubMember("value", Kind.ATTRIBUTE, "int"),
            "other": StubMember("other", Kind.ATTRIBUTE),
            "run": StubMember("run", Kind.METHOD, params=(SELF,)),
        }

    def test_setter_only_counts_as_property(self):
        module = module_of(
            """
            class Device:
                @name.setter
                def name(self, value): ...
                @name.deleter
                def other(self): ...
            """
        )

        assert {m.kind for m in module.classes["Device"].members.values()} == {
            Kind.PROPERTY
        }

    def test_property_with_setter_counted_once(self):
        module = module_of(
            """
            class Device:
                @property
                def name(self): ...
                @name.setter
                def name(self, value): ...
            """
        )

        assert list(module.classes["Device"].members) == ["name"]

    def test_overloads_counted_once(self):
        module = module_of(
            """
            class Device:
                @overload
                def get(self, a: int): ...
                @overload
                def get(self, a: str): ...
                def get(self, a): ...
            """
        )

        assert list(module.classes["Device"].members) == ["get"]

    def test_nested_class(self):
        module = module_of(
            """
            class Plugin:
                class Thread:
                    def run(self): ...
                    class Deep: ...
                class _Private: ...
            """
        )

        assert list(module.classes) == [
            "Plugin",
            "Plugin.Thread",
            "Plugin.Thread.Deep",
            "Plugin._Private",
        ]
        assert module.classes["Plugin.Thread"].name == "indigo.Plugin.Thread"
        assert module.classes["Plugin.Thread.Deep"].qualname == "Plugin.Thread.Deep"
        assert module.classes["Plugin"].members == {
            "Thread": StubMember("Thread", Kind.CLASS)
        }
        assert module.classes["Plugin.Thread"].members == {
            "run": StubMember("run", Kind.METHOD, params=(SELF,)),
            "Deep": StubMember("Deep", Kind.CLASS),
        }

    def test_module_name_is_used(self):
        module = module_of("class A: ...", name="indigo.utils")

        assert module.classes["A"].name == "indigo.utils.A"
