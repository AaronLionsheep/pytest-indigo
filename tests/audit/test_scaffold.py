import ast
import asyncio
import importlib
import itertools
import sys
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pytest_indigo.audit import resolve
from pytest_indigo.audit.resolve import audit
from pytest_indigo.audit.scaffold import (
    HAND_WRITTEN,
    NO_DOCSTRING,
    Edit,
    Scaffold,
    ScaffoldError,
    _after_docstring,
    _bound_names,
    _class_node,
    _defined_names,
    _Index,
    _named,
    _stub_path,
    _StubFile,
    _Unqualify,
    scaffold,
)
from pytest_indigo.audit.stubs import read_stubs
from pytest_indigo.exceptions import NotImplementedException

from .conftest import WriteStubs

HEADER = "from types import ModuleType"
IMPORT = "from pytest_indigo.decorators import not_implemented"
FUTURE = "from __future__ import annotations"
NO_IMPORT_BASE = 'type(__import__("sys"))'
"""A module type without an ``import`` statement, for files that must have no imports."""


def module_text(
    body: str = "",
    *,
    exports: dict[str, str] | None = None,
    methods: str = "",
    header: str = HEADER,
    base: str = "ModuleType",
) -> str:
    """The source of a fake mock module: ``header``, ``body``, then a ``Mock`` module class that exports classes."""
    assigned = "".join(
        f"        self.{name} = {value}\n" for name, value in (exports or {}).items()
    )
    mock_class = (
        f"class Mock({base}):\n"
        "    def __init__(self):\n"
        '        super().__init__("indigo")\n'
        f"{assigned}"
        f"{textwrap.indent(textwrap.dedent(methods).removeprefix(chr(10)).rstrip(chr(10)), '    ')}"
    ).rstrip()
    sections = [
        header.strip("\n"),
        textwrap.dedent(body).strip("\n"),
        mock_class,
    ]
    return "\n\n\n".join(section for section in sections if section) + "\n"


@dataclass
class Project:
    """A stubs folder and a fake mock module on disk, which the scaffold can edit."""

    stubs: Path
    path: Path
    mock: Any
    tmp_path: Path
    monkeypatch: pytest.MonkeyPatch
    names: Callable[[], str]

    @property
    def text(self) -> str:
        return self.path.read_text()

    def plan(self, layout: dict[str, str] | None = None) -> Scaffold:
        """The scaffold's plan, with a ``layout`` that defaults to an empty one."""
        return scaffold(
            self.stubs,
            audit(read_stubs(self.stubs), self.mock),
            self.mock,
            layout or {},
        )

    def reload(self) -> "Project":
        """The edited module, imported again under a new name so that nothing cached is reused."""
        return _import(
            self.stubs,
            self.text,
            self.tmp_path,
            self.monkeypatch,
            self.names,
        )


def _import(
    stubs: Path,
    text: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    names: Callable[[], str],
) -> Project:
    name = names()
    path = tmp_path / f"{name}.py"
    path.write_text(text)
    importlib.invalidate_caches()
    module = importlib.import_module(name)
    monkeypatch.setitem(sys.modules, name, sys.modules[name])
    return Project(stubs, path, module.Mock(), tmp_path, monkeypatch, names)


@pytest.fixture()
def project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write_stubs: WriteStubs
) -> Callable[..., Project]:
    """``project(stubs, text, **submodule_stubs)`` writes the stubs and the mock module, and imports the mock."""
    monkeypatch.syspath_prepend(str(tmp_path))
    counter = itertools.count()
    resolve._parse.cache_clear()
    before = set(sys.modules)

    def names() -> str:
        return f"scaffold_mock_{tmp_path.name.replace('-', '_')}_{next(counter)}"

    def build(stubs: str, text: str, **submodules: str) -> Project:
        return _import(
            write_stubs(stubs, **submodules), text, tmp_path, monkeypatch, names
        )

    yield build
    resolve._parse.cache_clear()
    for name in set(sys.modules) - before:
        del sys.modules[name]


def scaffolded(found: Project, layout: dict[str, str] | None = None) -> Project:
    """Plan and apply the scaffold, and return the project with the edited module imported again."""
    found.plan(layout).apply()
    return found.reload()


def write(tmp_path: Path, name: str, source: str = "") -> Path:
    """Write a module of the fake mock's package, ``write(tmp_path, "pkg/mod.py", "...")``."""
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source).removeprefix("\n"))
    importlib.invalidate_caches()
    return path


def lines(text: str) -> str:
    """Source as the scaffold writes it: dedented, with a final newline."""
    return textwrap.dedent(text).removeprefix("\n")


# MARK: Empty members
class TestEmptyMembers:
    def test_method(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                class Device:
                    def go(self): ...
                """,
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()

        assert plan.decorated == ["indigo.Device.go"]
        assert plan.added == []
        assert plan.skipped == []
        assert plan.apply() == [found.path]
        assert found.text == module_text(
            """
            class Device:
                @not_implemented
                def go(self): ...
            """,
            exports={"Device": "Device"},
            header=f"{HEADER}\n{IMPORT}",
        )

    def test_goes_below_the_other_decorators(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                def keep(function):
                    return function


                class Device:
                    @keep
                    def go(self):
                        pass
                """,
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.decorated == ["indigo.Device.go"]
        assert found.text == module_text(
            """
            def keep(function):
                return function


            class Device:
                @keep
                @not_implemented
                def go(self):
                    pass
            """,
            exports={"Device": "Device"},
            header=f"{HEADER}\n{IMPORT}",
        )

    def test_raises_once_scaffolded_and_is_not_planned_again(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                class Device:
                    def go(self):
                        '''Go.'''
                """,
                exports={"Device": "Device"},
            ),
        )
        assert found.mock.Device().go() is None

        again = scaffolded(found)

        with pytest.raises(NotImplementedException):
            again.mock.Device().go()
        second = again.plan()
        assert second.edits == {}
        assert second.decorated == []
        assert second.added == []
        assert second.apply() == []

    def test_property_getter_and_setter(self, project):
        found = project(
            "class Device:\n    name: str\n",
            module_text(
                """
                class Device:
                    @property
                    def name(self): ...

                    @name.setter
                    def name(self, value):
                        pass
                """,
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.decorated == ["indigo.Device.name"]
        assert found.text == module_text(
            """
            class Device:
                @property
                @not_implemented
                def name(self): ...

                @name.setter
                @not_implemented
                def name(self, value):
                    pass
            """,
            exports={"Device": "Device"},
            header=f"{HEADER}\n{IMPORT}",
        )

    def test_scaffolded_property_raises(self, project):
        found = project(
            "class Device:\n    name: str\n",
            module_text(
                """
                class Device:
                    @property
                    def name(self): ...
                """,
                exports={"Device": "Device"},
            ),
        )

        again = scaffolded(found)

        with pytest.raises(NotImplementedException):
            _ = again.mock.Device().name
        assert again.plan().edits == {}

    def test_empty_setter_of_a_property_with_a_getter_that_returns(self, project):
        found = project(
            "class Device:\n    name: str\n",
            module_text(
                """
                class Device:
                    @property
                    def name(self):
                        return "x"

                    @name.setter
                    def name(self, value): ...
                """,
                exports={"Device": "Device"},
            ),
        )
        before = found.text

        plan = found.plan()

        # The audit classifies a property by its getter
        assert plan.decorated == []
        assert plan.edits == {}
        assert plan.apply() == []
        assert found.text == before

    def test_only_the_empty_function_of_a_property_is_decorated(self, project):
        found = project(
            "class Device:\n    name: str\n",
            module_text(
                """
                class Device:
                    @property
                    def name(self): ...

                    @name.setter
                    def name(self, value):
                        self._name = value
                """,
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert found.text == module_text(
            """
            class Device:
                @property
                @not_implemented
                def name(self): ...

                @name.setter
                def name(self, value):
                    self._name = value
            """,
            exports={"Device": "Device"},
            header=f"{HEADER}\n{IMPORT}",
        )

    def test_property_without_a_setter(self, project):
        found = project(
            "class Device:\n    name: str\n",
            module_text(
                """
                class Device:
                    @property
                    def name(self): ...
                """,
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()

        assert len(plan.edits[found.path]) == 2

    def test_staticmethod_and_classmethod(self, project):
        found = project(
            """
            class Device:
                @staticmethod
                def make(): ...
                @classmethod
                def build(cls): ...
            """,
            module_text(
                """
                class Device:
                    @staticmethod
                    def make():
                        '''Make.'''

                    @classmethod
                    def build(cls):
                        pass
                """,
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.decorated == ["indigo.Device.make", "indigo.Device.build"]
        assert found.text == module_text(
            """
            class Device:
                @staticmethod
                @not_implemented
                def make():
                    '''Make.'''

                @classmethod
                @not_implemented
                def build(cls):
                    pass
            """,
            exports={"Device": "Device"},
            header=f"{HEADER}\n{IMPORT}",
        )
        again = found.reload()
        with pytest.raises(NotImplementedException):
            again.mock.Device.make()
        with pytest.raises(NotImplementedException):
            again.mock.Device.build()

    def test_indentation_of_a_nested_class(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                class Outer:
                    class Device:
                        def go(self): ...
                """,
                exports={"Device": "Outer.Device"},
            ),
        )

        found.plan().apply()

        assert found.text == module_text(
            """
            class Outer:
                class Device:
                    @not_implemented
                    def go(self): ...
            """,
            exports={"Device": "Outer.Device"},
            header=f"{HEADER}\n{IMPORT}",
        )

    def test_inherited_function_is_decorated_once(self, project):
        found = project(
            """
            class Base:
                def go(self): ...
            class Child(Base):
                def go(self): ...
            """,
            module_text(
                """
                class Base:
                    def go(self): ...


                class Child(Base):
                    pass
                """,
                exports={"Base": "Base", "Child": "Child"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.decorated == ["indigo.Base.go", "indigo.Child.go"]
        assert found.text == module_text(
            """
            class Base:
                @not_implemented
                def go(self): ...


            class Child(Base):
                pass
            """,
            exports={"Base": "Base", "Child": "Child"},
            header=f"{HEADER}\n{IMPORT}",
        )

    def test_module_function(self, project):
        found = project(
            "def beep(): ...\n",
            module_text(
                methods="""
                def beep(self):
                    '''Beep.'''
                """,
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.decorated == ["indigo.beep"]
        assert found.text == module_text(
            methods="""
            @not_implemented
            def beep(self):
                '''Beep.'''
            """,
            header=f"{HEADER}\n{IMPORT}",
        )
        with pytest.raises(NotImplementedException):
            found.reload().mock.beep()


# MARK: Missing members
class TestMissingMembers:
    def test_method_is_added_at_the_end_of_the_class(self, project):
        found = project(
            '''
            class Device:
                def go(self, a: int, b: str = "x", *args: int, key: bool = False, **kwargs: int) -> list[str]:
                    """Go there."""
            ''',
            module_text(
                """
                class Device:
                    def stay(self):
                        return 1
                """,
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()

        assert plan.added == ["indigo.Device.go"]
        assert plan.decorated == []
        assert plan.apply() == [found.path]
        assert found.text == module_text(
            '''
            class Device:
                def stay(self):
                    return 1

                @not_implemented
                def go(self, a: int, b: str='x', *args: int, key: bool=False, **kwargs: int) -> list[str]:
                    """Go there."""
            ''',
            exports={"Device": "Device"},
            header=f"{FUTURE}\n{HEADER}\n{IMPORT}",
        )

    def test_added_method_raises_and_is_not_planned_again(self, project):
        found = project(
            "class Device:\n    def go(self) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        again = scaffolded(found)

        with pytest.raises(NotImplementedException):
            again.mock.Device().go()
        second = again.plan()
        assert second.edits == {}
        assert second.added == []

    def test_member_inherited_from_the_standard_library_is_added(self, project):
        found = project(
            "class Encoder:\n    def default(self, o: object) -> object: ...\n",
            module_text(
                "class Encoder(json.JSONEncoder):\n    pass",
                exports={"Encoder": "Encoder"},
                header=f"{HEADER}\nimport json",
            ),
        )

        again = scaffolded(found)

        assert found.plan().added == ["indigo.Encoder.default"]
        with pytest.raises(NotImplementedException):
            again.mock.Encoder().default(object())
        assert again.plan().edits == {}

    def test_into_a_nested_runtime_class(self, project):
        found = project(
            "class Device:\n    def go(self) -> None: ...\n",
            module_text(
                """
                class Outer:
                    class Device:
                        pass

                    def other(self):
                        return 1
                """,
                exports={"Device": "Outer.Device"},
            ),
        )

        found.plan().apply()

        assert found.text == module_text(
            """
            class Outer:
                class Device:
                    pass

                    @not_implemented
                    def go(self) -> None:
                        \"\"\"Not implemented by pytest-indigo.\"\"\"

                def other(self):
                    return 1
            """,
            exports={"Device": "Outer.Device"},
            header=f"{FUTURE}\n{HEADER}\n{IMPORT}",
        )

    def test_kept_and_dropped_decorators(self, project):
        found = project(
            '''
            from functools import cache
            class Device:
                @property
                def size(self) -> int:
                    """The size."""
                @size.setter
                def size(self, value: int) -> None: ...
                @size.deleter
                def size(self) -> None: ...
                @staticmethod
                @cache
                def make(a: int) -> int: ...
                @classmethod
                def build(cls) -> None: ...
                @foo
                def other(self) -> None: ...
            ''',
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        plan = found.plan()
        plan.apply()

        assert plan.added == [
            "indigo.Device.size",
            "indigo.Device.make",
            "indigo.Device.build",
            "indigo.Device.other",
        ]
        assert found.text == module_text(
            '''
            class Device:
                pass

                @property
                @not_implemented
                def size(self) -> int:
                    """The size."""
                @size.setter
                @not_implemented
                def size(self, value: int) -> None:
                    """Not implemented by pytest-indigo."""
                @size.deleter
                @not_implemented
                def size(self) -> None:
                    """Not implemented by pytest-indigo."""

                @staticmethod
                @not_implemented
                def make(a: int) -> int:
                    """Not implemented by pytest-indigo."""

                @classmethod
                @not_implemented
                def build(cls) -> None:
                    """Not implemented by pytest-indigo."""

                @not_implemented
                def other(self) -> None:
                    """Not implemented by pytest-indigo."""
            ''',
            exports={"Device": "Device"},
            header=f"{FUTURE}\n{HEADER}\n{IMPORT}",
        )
        # The result is valid Python and the property keeps its setter
        again = found.reload()
        with pytest.raises(NotImplementedException):
            _ = again.mock.Device().size

    def test_async_method(self, project):
        found = project(
            "class Device:\n    async def go(self) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert "    async def go(self) -> None:\n" in found.text

    def test_single_line_docstring_is_copied(self, project):
        found = project(
            "class Device:\n    def go(self):\n        '''Go.'''\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert "        '''Go.'''\n" in found.text
        assert NO_DOCSTRING not in found.text

    def test_multi_line_docstring_is_reindented(self, project):
        found = project(
            '''
            class Device:
                def go(self) -> None:
                    """
                    Do it.

                    More:
                        - indented
                    """
            ''',
            module_text(
                """
                class Outer:
                    class Device:
                        pass
                """,
                exports={"Device": "Outer.Device"},
            ),
        )

        found.plan().apply()

        assert found.text == module_text(
            '''
            class Outer:
                class Device:
                    pass

                    @not_implemented
                    def go(self) -> None:
                        """
                        Do it.

                        More:
                            - indented
                        """
            ''',
            exports={"Device": "Outer.Device"},
            header=f"{FUTURE}\n{HEADER}\n{IMPORT}",
        )

    def test_placeholder_docstring_when_the_stub_has_none(self, project):
        found = project(
            "class Device:\n    def go(self) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert f"        {NO_DOCSTRING}\n" in found.text

    def test_attribute_with_docstring(self, project):
        found = project(
            'class Device:\n    name: str\n    """The name."""\n    other: int\n',
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        plan = found.plan()
        plan.apply()

        assert plan.added == ["indigo.Device.name", "indigo.Device.other"]
        assert found.text == module_text(
            '''
            class Device:
                pass

                @property
                @not_implemented
                def name(self) -> str:
                    """The name."""

                @property
                @not_implemented
                def other(self) -> int:
                    """Not implemented by pytest-indigo."""
            ''',
            exports={"Device": "Device"},
            header=f"{FUTURE}\n{HEADER}\n{IMPORT}",
        )
        again = found.reload()
        with pytest.raises(NotImplementedException):
            _ = again.mock.Device().name

    def test_attribute_followed_by_another_attribute(self, project):
        found = project(
            "class Device:\n    name: str\n    other: int\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert found.text.count(NO_DOCSTRING) == 2

    def test_module_function(self, project):
        found = project(
            '''
            def log(msg: str, level: int = 1, *, quiet: bool = False) -> None:
                """Log it."""
            ''',
            module_text(
                methods="""
                def other(self):
                    return 1
                """,
            ),
        )

        plan = found.plan()

        assert plan.added == ["indigo.log"]
        assert plan.apply() == [found.path]
        assert found.text == module_text(
            methods='''
            def other(self):
                return 1

            @not_implemented
            def log(self, msg: str, level: int=1, *, quiet: bool=False) -> None:
                """Log it."""
            ''',
            header=f"{FUTURE}\n{HEADER}\n{IMPORT}",
        )
        with pytest.raises(NotImplementedException):
            found.reload().mock.log("x")

    def test_module_function_with_positional_only_arguments(self, project):
        found = project(
            "def pos(a, /, b): ...\n",
            module_text(),
        )

        found.plan().apply()

        assert found.text == module_text(
            methods=f"""

            @not_implemented
            def pos(self, a, /, b):
                {NO_DOCSTRING}
            """,
            header=f"{FUTURE}\n{HEADER}\n{IMPORT}",
        )
        with pytest.raises(NotImplementedException):
            found.reload().mock.pos(1, 2)

    def test_module_function_does_not_change_the_stub(self, project):
        found = project("def pos(a, /, b): ...\n", module_text())
        stub = found.stubs / "__init__.pyi"
        before = stub.read_text()

        found.plan()

        assert stub.read_text() == before

    def test_same_missing_member_for_two_classes_is_written_once(self, project):
        found = project(
            """
            class Base:
                def go(self) -> None: ...
            class Child(Base):
                def go(self) -> None: ...
            """,
            module_text(
                "class Base:\n    pass",
                exports={"Base": "Base", "Child": "Base"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.added == ["indigo.Base.go", "indigo.Child.go"]
        assert found.text.count("def go") == 1


# MARK: Skipped
class TestSkipped:
    def test_nested_class(self, project):
        found = project(
            "class Device:\n    class Inner: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        plan = found.plan({"indigo.Device.Inner": "newpkg.models"})

        assert plan.skipped == [
            "indigo.Device.Inner: nested classes aren't scaffolded yet"
        ]
        assert plan.created == {}

    def test_module_attributes(self, project):
        found = project("version: str\ncount = 1\n", module_text())

        plan = found.plan()

        assert plan.skipped == [
            "indigo.version: constants need their values, which the stubs don't have, so add it by hand",
            "indigo.count: constants need their values, which the stubs don't have, so add it by hand",
        ]
        assert plan.added == []
        assert plan.wired == []
        assert plan.edits == {}
        assert not plan.again

    def test_submodule_attribute_typed_with_a_stub_class(self, project, tmp_path):
        utils = write(tmp_path, "utils_mod.py", "class Thing:\n    pass\n")
        found = project(
            "from . import utils\n",
            module_text(),
            utils="class Thing: ...\nthing: Thing\n",
        )
        found.mock.utils = importlib.import_module("utils_mod")

        plan = found.plan({"indigo.utils": "utils_mod"})

        assert plan.skipped == [
            "indigo.utils.thing: constants need their values, which the stubs don't have, so add it by hand"
        ]
        assert utils.read_text() == "class Thing:\n    pass\n"

    def test_hand_written_class(self, project):
        found = project(
            "class PluginBase:\n    def go(self): ...\n    def new(self): ...\n",
            module_text(
                """
                class PluginBase:
                    def go(self): ...
                """,
                exports={"PluginBase": "PluginBase"},
            ),
        )
        before = found.text

        plan = found.plan()

        assert plan.skipped == [
            f"indigo.PluginBase: {HAND_WRITTEN['indigo.PluginBase']}"
        ]
        assert plan.decorated == []
        assert plan.added == []
        assert plan.edits == {}
        assert found.text == before

    def test_hand_written_reasons_are_given(self):
        assert HAND_WRITTEN["indigo.PluginBase"]


# MARK: Create classes
class TestCreateClass:
    def test_new_file_in_a_new_package(self, project, tmp_path):
        write(
            tmp_path,
            "helpers.py",
            """
            class Indexed:
                pass
            """,
        )
        found = project(
            """
            import json
            class Elem:
                \"\"\"An element.\"\"\"
            class Variable(Elem, Indexed, json.JSONEncoder):
                \"\"\"A variable.\"\"\"
            """,
            module_text(),
        )
        layout = {
            "indigo.Elem": "newpkg.base",
            "indigo.Variable": "newpkg.models",
        }

        plan = found.plan(layout)

        assert plan.classes == ["indigo.Elem", "indigo.Variable"]
        assert plan.wired == []
        assert plan.added == []
        assert plan.again
        assert plan.created == {
            tmp_path / "newpkg" / "base.py": [
                "from __future__ import annotations",
                "",
                "",
                "class Elem:",
                '    """An element."""',
            ],
            tmp_path / "newpkg" / "models.py": [
                "from __future__ import annotations",
                "",
                "import json",
                "from helpers import Indexed",
                "from newpkg.base import Elem",
                "",
                "",
                "class Variable(Elem, Indexed, json.JSONEncoder):",
                '    """A variable."""',
            ],
        }
        assert plan.apply() == sorted(
            [
                found.path,
                tmp_path / "newpkg" / "base.py",
                tmp_path / "newpkg" / "models.py",
            ]
        )

        assert (tmp_path / "newpkg" / "__init__.py").read_text() == ""
        assert found.text == lines(
            """
            from types import ModuleType
            from newpkg.base import Elem
            from newpkg.models import Variable


            class Mock(ModuleType):
                Elem = Elem
                Variable = Variable
                def __init__(self):
                    super().__init__("indigo")
            """
        )
        again = found.reload()
        assert issubclass(again.mock.Variable, again.mock.Elem)
        assert again.mock.Variable.__mro__[1:3] == (
            again.mock.Elem,
            importlib.import_module("helpers").Indexed,
        )

    def test_members_are_added_by_the_next_run(self, project, tmp_path):
        write(tmp_path, "helpers.py", "class Indexed:\n    pass\n")
        found = project(
            "class Variable(Indexed):\n    def go(self) -> None: ...\n", module_text()
        )
        layout = {"indigo.Variable": "newpkg.models"}
        found.plan(layout).apply()

        second = found.reload()
        found.path.unlink()
        plan = second.plan(layout)
        plan.apply()

        assert plan.classes == []
        assert plan.wired == []
        assert plan.added == ["indigo.Variable.go"]
        assert not plan.again
        assert (tmp_path / "newpkg" / "models.py").read_text() == lines(
            '''
            from __future__ import annotations

            from helpers import Indexed
            from pytest_indigo.decorators import not_implemented


            class Variable(Indexed):
                """Not implemented by pytest-indigo."""

                @not_implemented
                def go(self) -> None:
                    """Not implemented by pytest-indigo."""
            '''
        )
        models = importlib.reload(importlib.import_module("newpkg.models"))
        with pytest.raises(NotImplementedException):
            models.Variable().go()

    def test_appended_to_an_existing_file(self, project, tmp_path):
        extra = write(
            tmp_path,
            "extra.py",
            """
            class Existing:
                pass
            """,
        )
        found = project("class Thing:\n    '''A thing.'''\n", module_text())

        plan = found.plan({"indigo.Thing": "extra"})

        assert plan.created == {}
        assert plan.apply() == sorted([found.path, extra])
        assert extra.read_text() == lines(
            """
            class Existing:
                pass


            class Thing:
                '''A thing.'''
            """
        )
        assert "from extra import Thing" in found.text
        assert "    Thing = Thing\n" in found.text

    def test_imports_come_before_the_class_in_an_empty_file(self, project, tmp_path):
        write(tmp_path, "helpers.py", "class Indexed:\n    pass\n")
        extra = write(tmp_path, "extra.py", "")
        found = project("class Thing(Indexed): ...\n", module_text())

        found.plan({"indigo.Thing": "extra"}).apply()

        assert extra.read_text() == lines(
            f"""
            from helpers import Indexed


            class Thing(Indexed):
                {NO_DOCSTRING}
            """
        )
        assert found.reload().mock.Thing.__mro__[1].__name__ == "Indexed"

    def test_class_without_bases_or_a_docstring(self, project, tmp_path):
        found = project("class Thing: ...\n", module_text())

        plan = found.plan({"indigo.Thing": "newpkg.models"})

        assert plan.created == {
            tmp_path / "newpkg" / "models.py": [
                "from __future__ import annotations",
                "",
                "",
                "class Thing:",
                f"    {NO_DOCSTRING}",
            ]
        }

    def test_class_with_a_docstring_spanning_lines(self, project, tmp_path):
        found = project(
            '''
            class Thing:
                """
                A thing.

                    Indented.
                """
            ''',
            module_text(),
        )

        found.plan({"indigo.Thing": "newpkg.models"}).apply()

        assert (tmp_path / "newpkg" / "models.py").read_text() == lines(
            '''
            from __future__ import annotations


            class Thing:
                """
                A thing.

                    Indented.
                """
            '''
        )

    def test_class_with_no_module_in_the_layout(self, project):
        found = project("class Ghost: ...\n", module_text())

        with pytest.raises(
            ScaffoldError,
            match=r"indigo\.Ghost has no module in LAYOUT, so add it there",
        ):
            found.plan({"indigo.Other": "helpers"})

    def test_class_the_package_defines_is_exported_not_created(self, project, tmp_path):
        helpers = write(tmp_path, "helpers.py", "class Defined:\n    pass\n")
        found = project("class Defined: ...\n", module_text())

        plan = found.plan({"indigo.Defined": "elsewhere"})

        assert plan.classes == []
        assert plan.wired == ["indigo.Defined"]
        assert plan.created == {}
        assert plan.again
        assert plan.apply() == [found.path]
        assert helpers.read_text() == "class Defined:\n    pass\n"
        assert found.text == lines(
            """
            from types import ModuleType
            from helpers import Defined


            class Mock(ModuleType):
                Defined = Defined
                def __init__(self):
                    super().__init__("indigo")
            """
        )
        assert found.reload().mock.Defined is importlib.import_module("helpers").Defined

    def test_two_classes_into_one_existing_file(self, project, tmp_path):
        extra = write(tmp_path, "extra.py", "x = 1\n")
        found = project("class First: ...\nclass Second(First): ...\n", module_text())

        found.plan({"indigo.First": "extra", "indigo.Second": "extra"}).apply()

        assert extra.read_text() == lines(
            f"""
            x = 1


            class First:
                {NO_DOCSTRING}


            class Second(First):
                {NO_DOCSTRING}
            """
        )

    def test_two_classes_into_one_new_file(self, project, tmp_path):
        found = project("class First: ...\nclass Second(First): ...\n", module_text())
        layout = {"indigo.First": "newpkg.models", "indigo.Second": "newpkg.models"}

        found.plan(layout).apply()

        assert (tmp_path / "newpkg" / "models.py").read_text() == lines(
            f"""
            from __future__ import annotations


            class First:
                {NO_DOCSTRING}


            class Second(First):
                {NO_DOCSTRING}
            """
        )

    def test_existing_package_file_is_kept(self, project, tmp_path):
        init = write(tmp_path, "newpkg/__init__.py", "x = 1\n")
        found = project("class Thing: ...\n", module_text())

        found.plan({"indigo.Thing": "newpkg.models"}).apply()

        assert init.read_text() == "x = 1\n"
        assert (tmp_path / "newpkg" / "models.py").exists()

    def test_class_of_a_submodule_is_created_in_the_submodules_module(
        self, project, tmp_path
    ):
        found = project(
            "from . import utils\n",
            module_text(),
            utils="class Helper:\n    '''Helps.'''\n",
        )
        layout = {"indigo.utils": "newpkg.utils"}

        plan = found.plan(layout)
        plan.apply()

        assert plan.classes == ["indigo.utils.Helper"]
        assert plan.wired == ["indigo.utils"]
        assert (tmp_path / "newpkg" / "utils.py").read_text() == lines(
            """
            from __future__ import annotations


            class Helper:
                '''Helps.'''
            """
        )
        # The class is reached through the submodule, so the mock doesn't export it
        assert found.text == lines(
            """
            from types import ModuleType
            from newpkg import utils


            class Mock(ModuleType):
                utils = utils
                def __init__(self):
                    super().__init__("indigo")
            """
        )
        assert found.reload().mock.utils.Helper.__name__ == "Helper"

    def test_enumeration_is_created_without_its_members(self, project, tmp_path):
        found = project(
            """
            from enum import Enum
            class Color(Enum):
                \"\"\"Colors.\"\"\"
                RED = 1
            """,
            module_text(),
        )
        layout = {"indigo.Color": "newpkg.enums"}

        plan = found.plan(layout)
        plan.apply()

        assert plan.classes == ["indigo.Color"]
        assert plan.skipped == []
        assert (tmp_path / "newpkg" / "enums.py").read_text() == lines(
            '''
            from __future__ import annotations

            from enum import Enum


            class Color(Enum):
                """Colors."""
            '''
        )


# MARK: Enumerations
class TestEnumerations:
    STUB = """
        from enum import Enum
        class Base(Enum): ...
        class Color(Base):
            RED = 1
    """

    def test_members_are_left_for_the_next_run(self, project):
        found = project(
            self.STUB,
            module_text(
                """
                from enum import Enum


                class Base(Enum):
                    pass


                class Color(Base):
                    pass
                """,
                exports={"Base": "Base", "Color": "Color"},
            ),
        )
        before = found.text

        plan = found.plan()

        assert plan.skipped == [
            "indigo.Color: enumerations need their members' values, which the stubs don't have, so add them by hand"
        ]
        assert plan.added == []
        assert plan.edits == {}
        assert found.text == before

    def test_no_message_when_nothing_is_missing(self, project):
        found = project(
            self.STUB,
            module_text(
                """
                from enum import Enum


                class Base(Enum):
                    pass


                class Color(Base):
                    RED = 1
                """,
                exports={"Base": "Base", "Color": "Color"},
            ),
        )

        plan = found.plan()

        assert plan.skipped == []
        assert plan.edits == {}

    def test_enumeration_is_detected_through_a_base_in_the_stub(self, tmp_path):
        path = tmp_path / "__init__.pyi"
        path.write_text(
            "import enum\n"
            "class A(enum.Flag): ...\n"
            "class B(A): ...\n"
            "class C(B, Other): ...\n"
            "class D(Other): ...\n"
            "class E(call()): ...\n"
            "class F: ...\n"
        )
        stub = _StubFile(path)

        assert [stub.is_enum(stub.classes[name]) for name in "ABCDEF"] == [
            True,
            True,
            True,
            False,
            False,
            False,
        ]


# MARK: Submodules
class TestSubmodules:
    def test_missing_submodule_is_exported(self, project, tmp_path):
        write(tmp_path, "newpkg/__init__.py")
        write(tmp_path, "newpkg/utils.py", "def beep():\n    return 1\n")
        found = project("from . import utils\n", module_text(), utils="")

        plan = found.plan({"indigo.utils": "newpkg.utils"})
        plan.apply()

        assert plan.wired == ["indigo.utils"]
        assert plan.classes == []
        assert plan.again
        assert found.text == lines(
            """
            from types import ModuleType
            from newpkg import utils


            class Mock(ModuleType):
                utils = utils
                def __init__(self):
                    super().__init__("indigo")
            """
        )
        assert found.reload().mock.utils.beep() == 1

    def test_submodule_is_exported_as_its_name_when_the_module_differs(
        self, project, tmp_path
    ):
        write(tmp_path, "newpkg/__init__.py")
        write(tmp_path, "newpkg/helpers.py", "VALUE = 1\n")
        found = project("from . import utils\n", module_text(), utils="")

        found.plan({"indigo.utils": "newpkg.helpers"}).apply()

        assert "from newpkg import helpers as utils\n" in found.text
        assert "    utils = utils\n" in found.text
        assert found.reload().mock.utils.VALUE == 1

    def test_missing_submodule_without_a_layout_entry(self, project):
        found = project("from . import utils\n", module_text(), utils="")

        with pytest.raises(
            ScaffoldError, match=r"indigo\.utils has no module in LAYOUT"
        ):
            found.plan()

    def test_alias_in_a_submodule_without_a_layout_entry(self, project, tmp_path):
        found = project(
            "from . import utils\n",
            module_text(),
            utils="class Encoder: ...\nAlias = Encoder\n",
        )
        found.mock.utils = SimpleNamespace(
            __file__=str(tmp_path / "missing_utils.py"),
            Encoder=type("Encoder", (), {}),
        )

        with pytest.raises(
            ScaffoldError, match=r"indigo\.utils has no module in LAYOUT"
        ):
            found.plan({})

    def test_function_is_added_to_a_submodule_file_that_does_not_exist(
        self, project, tmp_path
    ):
        found = project(
            "from . import utils\n",
            module_text(),
            utils="def beep(a: int) -> None: ...\n",
        )
        missing = tmp_path / "missing_utils.py"
        found.mock.utils = SimpleNamespace(__file__=str(missing))

        plan = found.plan({"indigo.utils": "missing_utils"})

        assert plan.added == ["indigo.utils.beep"]
        assert plan.created == {
            missing: [
                "from __future__ import annotations",
                "",
                "from pytest_indigo.decorators import not_implemented",
                "",
                "",
                "@not_implemented",
                "def beep(a: int) -> None:",
                f"    {NO_DOCSTRING}",
            ]
        }

    def test_function_is_added_to_the_submodules_file(self, project, tmp_path):
        utils = write(
            tmp_path,
            "utils_mod.py",
            """
            from typing import Any


            def have(a: Any):
                return a
            """,
        )
        found = project(
            "from . import utils\n",
            module_text(),
            utils='''
            from typing import Any
            def have(a: Any) -> None: ...
            async def beep(a: Any, *, loud: bool = False) -> int:
                """Beep."""
            ''',
        )
        found.mock.utils = importlib.import_module("utils_mod")

        plan = found.plan({"indigo.utils": "utils_mod"})

        assert plan.added == ["indigo.utils.beep"]
        assert plan.wired == []
        assert plan.apply() == [utils]
        assert utils.read_text() == lines(
            '''
            from __future__ import annotations
            from typing import Any
            from pytest_indigo.decorators import not_implemented


            def have(a: Any):
                return a


            @not_implemented
            async def beep(a: Any, *, loud: bool=False) -> int:
                """Beep."""
            '''
        )
        reloaded = importlib.reload(importlib.import_module("utils_mod"))
        with pytest.raises(NotImplementedException):
            asyncio.run(reloaded.beep(1))

    def test_function_is_added_to_a_file_the_run_creates(self, project, tmp_path):
        path = tmp_path / "gone" / "utils_mod.py"
        found = project(
            "from . import utils\nclass Thing: ...\n",
            module_text(),
            utils="def beep(a: int) -> None: ...\n",
        )
        # The mock's submodule is in the file that the new class is created in
        found.mock.utils = SimpleNamespace(__file__=str(path))

        plan = found.plan(
            {"indigo.Thing": "gone.utils_mod", "indigo.utils": "utils_mod"}
        )

        assert plan.created == {
            path: [
                "from __future__ import annotations",
                "",
                "from pytest_indigo.decorators import not_implemented",
                "",
                "",
                "class Thing:",
                f"    {NO_DOCSTRING}",
                "",
                "",
                "@not_implemented",
                "def beep(a: int) -> None:",
                f"    {NO_DOCSTRING}",
            ]
        }
        assert plan.added == ["indigo.utils.beep"]

    def test_alias_is_added_to_the_submodules_file(self, project, tmp_path):
        utils = write(tmp_path, "utils_mod.py", "class Helper:\n    pass\n")
        found = project(
            "from . import utils\n",
            module_text(),
            utils="class Helper: ...\nAlias = Helper\n",
        )
        found.mock.utils = importlib.import_module("utils_mod")

        plan = found.plan({"indigo.utils": "utils_mod"})
        plan.apply()

        assert plan.added == ["indigo.utils.Alias"]
        assert utils.read_text() == lines(
            """
            class Helper:
                pass


            Alias = Helper
            """
        )
        assert (
            importlib.reload(importlib.import_module("utils_mod")).Alias.__name__
            == "Helper"
        )

    def test_alias_of_a_name_the_submodule_does_not_define(self, project, tmp_path):
        utils = write(tmp_path, "utils_mod.py", "x = 1\n")
        found = project(
            "from . import utils\n",
            module_text(),
            utils="from typing import Any\nAlias = Any\n",
        )
        found.mock.utils = importlib.import_module("utils_mod")

        found.plan({"indigo.utils": "utils_mod"}).apply()

        assert utils.read_text() == "from typing import Any\nx = 1\n\n\nAlias = Any\n"


# MARK: Module members
class TestModuleMembers:
    def test_class_the_mock_has_is_exported(self, project, tmp_path):
        write(
            tmp_path,
            "helpers.py",
            """
            class DeviceCmds:
                pass
            """,
        )
        found = project(
            "class DeviceCmds: ...\ndevices: DeviceCmds\n",
            module_text(
                header=f"{HEADER}\nfrom helpers import DeviceCmds",
                exports={"devices": "DeviceCmds()"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.wired == ["indigo.DeviceCmds"]
        assert plan.classes == []
        assert plan.again
        assert found.text == lines(
            """
            from types import ModuleType
            from helpers import DeviceCmds


            class Mock(ModuleType):
                DeviceCmds = DeviceCmds
                def __init__(self):
                    super().__init__("indigo")
                    self.devices = DeviceCmds()
            """
        )
        assert (
            found.reload().mock.DeviceCmds
            is importlib.import_module("helpers").DeviceCmds
        )

    def test_class_the_package_does_not_define_is_left_alone(self, project):
        class Hidden:
            pass

        Hidden.__module__ = "elsewhere"
        found = project(
            "class Hidden: ...\nhidden: Hidden\n",
            module_text(),
        )
        found.mock.hidden = Hidden()
        before = found.text

        plan = found.plan()

        assert plan.wired == []
        assert plan.edits == {}
        assert found.text == before

    def test_class_of_a_submodule_is_not_exported_by_the_mock(self, project, tmp_path):
        write(tmp_path, "utils_mod.py", "class Helper:\n    pass\n")
        found = project(
            "from . import utils\n",
            module_text(),
            utils="class Helper: ...\nclass Other: ...\n",
        )
        found.mock.utils = importlib.import_module("utils_mod")

        plan = found.plan(
            {"indigo.utils": "utils_mod", "indigo.utils.Other": "utils_mod"}
        )

        assert plan.wired == []

    def test_alias_in_the_package_goes_in_the_mocks_class_body(self, project):
        found = project(
            "class Device: ...\nAlias = Device\n",
            module_text(
                "class Device:\n    pass",
                exports={"Device": "Device"},
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.added == ["indigo.Alias"]
        assert plan.wired == []
        assert found.text == lines(
            """
            from types import ModuleType


            class Device:
                pass


            class Mock(ModuleType):
                Alias = Device
                def __init__(self):
                    super().__init__("indigo")
                    self.Device = Device
            """
        )
        assert found.reload().mock.Alias.__name__ == "Device"

    def test_alias_in_the_package_imports_the_name_the_stub_imports(self, project):
        found = project(
            "from typing import Any\nAlias = Any\n",
            module_text(),
        )

        found.plan().apply()

        assert found.text == lines(
            """
            from types import ModuleType
            from typing import Any


            class Mock(ModuleType):
                Alias = Any
                def __init__(self):
                    super().__init__("indigo")
            """
        )

    def test_unannotated_attribute_the_package_defines_is_exported(
        self, project, tmp_path
    ):
        write(tmp_path, "helpers.py", "ElemKey = tuple[int, int]\n")
        found = project("ElemKey = tuple[int, int]\n", module_text())

        plan = found.plan()
        plan.apply()

        assert plan.wired == ["indigo.ElemKey"]
        assert plan.added == []
        assert found.text == lines(
            """
            from types import ModuleType
            from helpers import ElemKey


            class Mock(ModuleType):
                ElemKey = ElemKey
                def __init__(self):
                    super().__init__("indigo")
            """
        )
        assert found.reload().mock.ElemKey == tuple[int, int]

    def test_constants_are_skipped(self, project):
        found = project("kVersion: int\nkName = 'x'\nkOther = 1 + 1\n", module_text())

        plan = found.plan()

        reason = (
            "constants need their values, which the stubs don't have, so add it by hand"
        )
        assert plan.skipped == [
            f"indigo.kVersion: {reason}",
            f"indigo.kName: {reason}",
            f"indigo.kOther: {reason}",
        ]
        assert plan.edits == {}
        assert plan.wired == []

    def test_class_created_in_the_same_run_is_not_exported_twice(self, project):
        found = project("class Thing: ...\n", module_text())

        plan = found.plan({"indigo.Thing": "newpkg.models"})
        plan.apply()

        assert found.text.count("Thing = Thing") == 1
        assert plan.wired == []
        assert plan.classes == ["indigo.Thing"]


# MARK: Wire attributes
class TestInstances:
    STUBS = '''
        class VariableList: ...
        variables: VariableList
        """All the variables."""
    '''

    def mock(self, extra: str = "", **kwargs) -> str:
        return module_text(
            "class VariableList:\n    pass",
            exports={"VariableList": "VariableList", **kwargs.pop("exports", {})},
            methods=extra,
            **kwargs,
        )

    def test_created_when_the_mock_resets(self, project):
        found = project(
            self.STUBS,
            self.mock(
                """

                def reset(self):
                    self.other = 1

                def later(self):
                    return 1
                """
            ),
        )

        plan = found.plan()
        plan.apply()

        assert plan.wired == ["indigo.variables"]
        assert plan.added == []
        assert plan.again
        assert found.text == lines(
            '''
            from types import ModuleType


            class VariableList:
                pass


            class Mock(ModuleType):
                variables: VariableList
                """All the variables."""
                def __init__(self):
                    super().__init__("indigo")
                    self.VariableList = VariableList

                def reset(self):
                    self.other = 1
                    self.variables = VariableList()

                def later(self):
                    return 1
            '''
        )

    def test_created_in_init_when_there_is_no_reset(self, project):
        found = project(self.STUBS, self.mock())

        found.plan().apply()

        assert (
            "        self.VariableList = VariableList\n        self.variables = VariableList()\n"
            in found.text
        )
        assert type(found.reload().mock.variables).__name__ == "VariableList"

    def test_without_a_docstring(self, project):
        found = project(
            "class VariableList: ...\nvariables: VariableList\n", self.mock()
        )

        found.plan().apply()

        assert "    variables: VariableList\n    def __init__" in found.text

    def test_error_when_there_is_no_reset_or_init(self, project):
        found = project(
            self.STUBS,
            "from types import SimpleNamespace\n\n\n"
            "class VariableList:\n    pass\n\n\n"
            "class Mock(SimpleNamespace):\n    VariableList = VariableList\n",
        )

        with pytest.raises(
            ScaffoldError,
            match=r"Mock has no reset\(\) or __init__\(\) to create variables in",
        ):
            found.plan()

    def test_the_class_the_scaffold_creates(self, project, tmp_path):
        found = project(
            "class VariableList: ...\nvariables: VariableList\n", module_text()
        )

        found.plan({"indigo.VariableList": "newpkg.lists"}).apply()

        assert found.text == lines(
            """
            from types import ModuleType
            from newpkg.lists import VariableList


            class Mock(ModuleType):
                VariableList = VariableList
                variables: VariableList
                def __init__(self):
                    super().__init__("indigo")
                    self.variables = VariableList()
            """
        )
        assert found.reload().mock.variables.__class__.__name__ == "VariableList"

    def test_arguments_come_from_the_nearest_base_the_package_defines(
        self, project, tmp_path
    ):
        write(
            tmp_path,
            "helpers.py",
            """
            class ElemList:
                def __init__(self, ids, kind=None, *args, name, flag=False, **kwargs):
                    self.ids = ids
                    self.name = name
            """,
        )
        found = project(
            "class ElemList: ...\nclass DeviceList(ElemList): ...\ndevices: DeviceList\n",
            module_text(exports={"ids": "{}", "name": "'x'"}),
        )

        plan = found.plan({"indigo.DeviceList": "newpkg.lists"})
        plan.apply()

        assert plan.classes == ["indigo.DeviceList"]
        assert plan.wired == ["indigo.ElemList", "indigo.devices"]
        assert (
            "        self.devices = DeviceList(ids=self.ids, name=self.name)\n"
            in found.text
        )
        assert found.reload().mock.devices.ids == {}

    def test_arguments_from_a_class_the_package_defines(self, project, tmp_path):
        write(
            tmp_path,
            "helpers.py",
            """
            class DeviceList:
                def __init__(self, ids):
                    self.ids = ids
            """,
        )
        found = project(
            "class DeviceList: ...\ndevices: DeviceList\n",
            module_text(exports={"ids": "{}"}),
        )

        found.plan().apply()

        assert "        self.devices = DeviceList(ids=self.ids)\n" in found.text

    def test_no_arguments_when_the_class_has_no_init(self, project, tmp_path):
        write(tmp_path, "helpers.py", "class Plain:\n    pass\n")
        found = project("class Plain: ...\nplain: Plain\n", module_text())

        found.plan().apply()

        assert "        self.plain = Plain()\n" in found.text

    def test_no_arguments_when_nothing_defines_a_base(self, project):
        found = project(
            "class Base: ...\nclass Solo(Base): ...\nsolo: Solo\n",
            module_text(),
        )

        found.plan({"indigo.Base": "newpkg.base", "indigo.Solo": "newpkg.solo"}).apply()

        assert "        self.solo = Solo()\n" in found.text

    def test_error_when_the_mock_lacks_an_argument(self, project, tmp_path):
        write(
            tmp_path,
            "helpers.py",
            """
            class DeviceList:
                def __init__(self, ids, names):
                    pass
            """,
        )
        found = project(
            "class DeviceList: ...\ndevices: DeviceList\n",
            module_text(exports={"names": "1"}),
        )

        with pytest.raises(
            ScaffoldError,
            match="can't create DeviceList: the mock has no ids to pass to it",
        ):
            found.plan()

    def test_annotation_of_a_class_the_stub_does_not_define_is_a_constant(
        self, project
    ):
        found = project("from typing import Any\nthing: Any\n", module_text())

        plan = found.plan()

        assert plan.wired == []
        assert plan.skipped == [
            "indigo.thing: constants need their values, which the stubs don't have, so add it by hand"
        ]


# MARK: Mock class
class TestMockClass:
    def test_exports_go_above_the_decorators_of_the_first_method(
        self, project, tmp_path
    ):
        write(tmp_path, "helpers.py", "class Defined:\n    pass\n")
        found = project(
            "class Defined: ...\n",
            lines(
                """
                import functools
                from types import SimpleNamespace


                class Mock(SimpleNamespace):
                    @functools.cache
                    @staticmethod
                    def other():
                        return 1
                """
            ),
        )

        found.plan().apply()

        assert found.text == lines(
            """
            import functools
            from types import SimpleNamespace
            from helpers import Defined


            class Mock(SimpleNamespace):
                Defined = Defined
                @functools.cache
                @staticmethod
                def other():
                    return 1
            """
        )

    def test_exports_go_at_the_end_of_a_class_without_methods(self, project, tmp_path):
        write(tmp_path, "helpers.py", "class Defined:\n    pass\n")
        found = project(
            "class Defined: ...\n",
            "from types import SimpleNamespace\n\n\nclass Mock(SimpleNamespace):\n    pass\n",
        )

        found.plan().apply()

        assert found.text == lines(
            """
            from types import SimpleNamespace
            from helpers import Defined


            class Mock(SimpleNamespace):
                pass
                Defined = Defined
            """
        )


# MARK: Copied code
class TestCopiedCode:
    def test_names_of_the_package_are_unqualified_in_signatures(self, project):
        found = project(
            """
            class Device: ...
            class Other:
                def go(
                    self,
                    a: indigo.Device,
                    b: 'indigo.Device' = 'indigo.Device',
                    *args: 'indigo.Device | None',
                    c=indigo.Device,
                    d,
                    **kwargs: "list[indigo.Device]",
                ) -> 'indigo.Device': ...
            """,
            module_text(
                "class Device:\n    pass\n\n\nclass Other:\n    pass",
                exports={"Device": "Device", "Other": "Other"},
            ),
        )

        found.plan().apply()

        assert (
            "    def go(self, a: Device, b: Device='indigo.Device', *args: Device | None, "
            "c=Device, d, **kwargs: list[Device]) -> Device:\n"
        ) in found.text
        assert found.reload().mock.Other is not None

    def test_a_name_of_the_package_is_imported_from_where_it_is_defined(
        self, project, tmp_path
    ):
        write(tmp_path, "helpers.py", "class Device:\n    pass\n")
        found = project(
            "class Other:\n    def go(self, a: 'indigo.Device') -> None: ...\n",
            module_text("class Other:\n    pass", exports={"Other": "Other"}),
        )

        found.plan().apply()

        assert found.text == lines(
            f"""
            {FUTURE}
            from types import ModuleType
            from helpers import Device
            {IMPORT}


            class Other:
                pass

                @not_implemented
                def go(self, a: Device) -> None:
                    {NO_DOCSTRING}


            class Mock(ModuleType):
                def __init__(self):
                    super().__init__("indigo")
                    self.Other = Other
            """
        )

    def test_future_import_goes_after_the_module_docstring(self, project):
        found = project(
            "class Device:\n    def go(self) -> None: ...\n",
            module_text(
                "class Device:\n    pass",
                exports={"Device": "Device"},
                header=f'"""The mock."""\n\n{HEADER}',
            ),
        )

        found.plan().apply()

        assert found.text.startswith(
            f'"""The mock."""\n{FUTURE}\n\n{HEADER}\n{IMPORT}\n'
        )
        assert found.reload().mock.Device is not None

    def test_future_import_is_not_repeated(self, project):
        found = project(
            "class Device:\n    def go(self) -> None: ...\n",
            module_text(
                "class Device:\n    pass",
                exports={"Device": "Device"},
                header=f"{FUTURE}\n{HEADER}",
            ),
        )

        found.plan().apply()

        assert found.text.count(FUTURE) == 1
        assert found.text.startswith(f"{FUTURE}\n{HEADER}\n{IMPORT}\n")

    def test_decorating_does_not_add_the_future_import(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                "class Device:\n    def go(self): ...", exports={"Device": "Device"}
            ),
        )

        found.plan().apply()

        assert FUTURE not in found.text


# MARK: Import names
class TestImportNames:
    def test_the_stubs_imports_come_before_the_package(self, project, tmp_path):
        write(tmp_path, "helpers.py", "class Any:\n    pass\n")
        found = project(
            "from typing import Any\nclass Device:\n    def go(self, a: Any) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert "from typing import Any\n" in found.text
        assert "helpers" not in found.text

    def test_a_class_created_in_the_run_is_imported_from_its_new_module(self, project):
        found = project(
            "class Thing: ...\nclass Device:\n    def go(self, a: Thing) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan({"indigo.Thing": "newpkg.models"}).apply()

        assert "from newpkg.models import Thing\n" in found.text

    def test_a_name_the_package_defines_twice_is_an_error_when_needed(
        self, project, tmp_path
    ):
        write(tmp_path, "one.py", "class Thing:\n    pass\n")
        write(tmp_path, "two.py", "class Thing:\n    pass\n")
        found = project(
            "class Device:\n    def go(self, a: Thing) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        with pytest.raises(
            ScaffoldError,
            match=r"Thing is defined in (one, two|two, one), so the scaffold can't tell which to use",
        ):
            found.plan()

    def test_a_name_the_package_defines_twice_is_fine_when_not_needed(
        self, project, tmp_path
    ):
        write(tmp_path, "one.py", "class Thing:\n    pass\n")
        write(tmp_path, "two.py", "class Thing:\n    pass\n")
        found = project(
            "class Device:\n    def go(self) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        assert found.plan().added == ["indigo.Device.go"]

    def test_a_name_defined_in_the_file_is_not_imported(self, project, tmp_path):
        extra = write(tmp_path, "extra.py", "class First:\n    pass\n")
        found = project(
            "class First: ...\nclass Second(First): ...\n",
            module_text(),
        )

        found.plan({"indigo.First": "extra", "indigo.Second": "extra"}).apply()

        assert "import" not in extra.read_text()

    def test_error_names_the_file_and_the_name(self, project):
        found = project(
            "class Device:\n    def go(self, a: Unknown) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        with pytest.raises(ScaffoldError) as error:
            found.plan()

        assert str(error.value) == (
            f"can't import Unknown into {found.path}: neither the stubs nor the mock "
            "define it, so add it by hand"
        )


# MARK: _Unqualify
class TestUnqualify:
    def unqualify(self, source: str, strings: bool = True) -> str:
        tree = ast.parse(source, mode="eval").body
        return ast.unparse(_Unqualify("indigo", strings=strings).visit(tree))

    def test_attribute_of_the_package(self):
        assert self.unqualify("indigo.Device") == "Device"

    def test_other_attributes_are_untouched(self):
        assert self.unqualify("typing.Any") == "typing.Any"
        assert self.unqualify("a.indigo.Device") == "a.indigo.Device"
        assert self.unqualify("indigo.devices.Device") == "devices.Device"

    def test_inside_a_subscript(self):
        assert self.unqualify("list[indigo.Device]") == "list[Device]"

    def test_string_annotation_is_unquoted(self):
        assert self.unqualify("'indigo.Device'") == "Device"
        assert self.unqualify("'list[indigo.Device]'") == "list[Device]"

    def test_nested_string_annotation(self):
        assert self.unqualify("'indigo.Device' | None") == "Device | None"
        assert self.unqualify("list['indigo.Device']") == "list[Device]"

    def test_string_that_is_not_an_annotation_is_left_quoted(self):
        assert self.unqualify("'not valid(' ") == "'not valid('"

    def test_other_constants_are_untouched(self):
        assert self.unqualify("None | 1") == "None | 1"

    def test_strings_are_left_quoted_without_strings(self):
        assert self.unqualify("'indigo.Device'", strings=False) == "'indigo.Device'"
        assert self.unqualify("indigo.Device", strings=False) == "Device"


# MARK: _Index
class TestIndex:
    def test_top_level_module_reads_its_folder(self, project, tmp_path):
        write(tmp_path, "one.py", "class A:\n    pass\n\n\ndef f():\n    pass\n")
        write(tmp_path, "sub/two.py", "class Hidden:\n    pass\n")
        found = project("", module_text("class Own:\n    pass"))

        index = _Index(found.mock)

        assert index.root == tmp_path
        assert index.module_of("A") == "one"
        assert index.module_of("f") == "one"
        assert index.module_of("Own") == found.path.stem
        assert index.module_of("Hidden") is None
        assert index.module_of("Nothing") is None

    def test_package_reads_its_folders_recursively(self, tmp_path, monkeypatch):
        monkeypatch.syspath_prepend(str(tmp_path))
        before = set(sys.modules)
        write(tmp_path, "mockpkg/__init__.py", "from .server import Mock\nTop = 1\n")
        write(
            tmp_path,
            "mockpkg/server.py",
            "from types import ModuleType\n\n\nclass Mock(ModuleType):\n    pass\n",
        )
        write(tmp_path, "mockpkg/sub/deep.py", "class Deep:\n    pass\n")
        write(tmp_path, "mockpkg/sub/__init__.py", "class InSub:\n    pass\n")
        write(tmp_path, "toplevel.py", "class Outside:\n    pass\n")
        try:
            mock = importlib.import_module("mockpkg").Mock("indigo")

            index = _Index(mock)

            assert index.root == tmp_path
            assert index.module_of("Deep") == "mockpkg.sub.deep"
            assert index.module_of("InSub") == "mockpkg.sub"
            assert index.module_of("Top") == "mockpkg"
            assert index.module_of("Mock") == "mockpkg.server"
            assert index.module_of("Outside") is None
        finally:
            for name in set(sys.modules) - before:
                del sys.modules[name]

    def test_defined_twice(self, project, tmp_path):
        write(tmp_path, "one.py", "class A:\n    pass\n")
        write(tmp_path, "two.py", "class A:\n    pass\n\n\nclass B:\n    pass\n")
        found = project("", module_text())

        index = _Index(found.mock)

        assert index.module_of("B") == "two"
        with pytest.raises(
            ScaffoldError, match=r"A is defined in one, two, so the scaffold can't tell"
        ):
            index.module_of("A")

    def test_path_of_a_module_and_a_package(self, project, tmp_path):
        found = project("", module_text())
        write(tmp_path, "pkg/__init__.py")
        write(tmp_path, "pkg/mod.py")
        index = _Index(found.mock)

        assert index.path_of("pkg") == tmp_path / "pkg" / "__init__.py"
        assert index.path_of("pkg.mod") == tmp_path / "pkg" / "mod.py"
        assert index.path_of("pkg.new") == tmp_path / "pkg" / "new.py"
        assert index.path_of("top") == tmp_path / "top.py"

    def test_load(self, project, tmp_path):
        write(tmp_path, "helpers.py", "class A:\n    pass\n")
        found = project("", module_text())
        index = _Index(found.mock)

        assert index.load("A") is importlib.import_module("helpers").A
        assert index.load("Nothing") is None


class TestDefinedNames:
    def test_names(self):
        tree = ast.parse(
            textwrap.dedent(
                """
                import os
                from a import b
                class C: ...
                def d(): ...
                async def e(): ...
                f = g = 1
                h: int = 1
                i: int
                j.k = 1
                (l, m) = 1, 2
                n.o: int = 1
                if True:
                    p = 1
                """
            )
        )

        assert _defined_names(tree) == {"C", "d", "e", "f", "g", "h"}

    def test_empty_module(self):
        assert _defined_names(ast.parse("")) == set()


# MARK: Scaffold
class TestScaffoldPlan:
    def test_again(self):
        assert not Scaffold().again
        assert not Scaffold(decorated=["a"], added=["b"], skipped=["c"]).again
        assert Scaffold(classes=["a"]).again
        assert Scaffold(wired=["a"]).again

    def test_apply_returns_created_and_edited_paths(self, tmp_path):
        edited = tmp_path / "edited.py"
        edited.write_text("x\n")
        created = tmp_path / "newpkg" / "created.py"
        plan = Scaffold()
        plan.edits[edited] = [Edit(1, 1, ["y"])]
        plan.created[created] = ["", "", "class A: ..."]

        assert plan.apply() == sorted([edited, created])

        assert edited.read_text() == "x\ny\n"
        assert created.read_text() == "\n\nclass A: ...\n"
        assert (tmp_path / "newpkg" / "__init__.py").read_text() == ""


# MARK: Imports
class TestImports:
    def test_bound_and_builtin_names_are_not_imported(self, project):
        found = project(
            """
            from typing import Any
            class Device:
                def go(self, a: Any, b: list[str], c: Other) -> dict: ...
            """,
            module_text(
                """
                from typing import Any


                class Other: ...


                class Device:
                    pass
                """,
                exports={"Device": "Device"},
                header=f"{HEADER}\nfrom pytest_indigo.decorators import not_implemented",
            ),
        )

        before = found.text

        found.plan().apply()

        assert found.text == f"{FUTURE}\n" + before.replace(
            "class Device:\n    pass\n",
            "class Device:\n    pass\n\n"
            "    @not_implemented\n"
            "    def go(self, a: Any, b: list[str], c: Other) -> dict:\n"
            f"        {NO_DOCSTRING}\n",
        )

    def test_imports_are_merged_and_added(self, project):
        found = project(
            """
            import datetime
            from typing import Any
            class Device:
                def go(self, a: Any, b: datetime.datetime) -> None: ...
            """,
            module_text(
                """
                class Device:
                    pass
                """,
                exports={"Device": "Device"},
                header=f"{HEADER}\nfrom typing import Callable",
            ),
        )

        found.plan().apply()

        assert found.text == module_text(
            """
            class Device:
                pass

                @not_implemented
                def go(self, a: Any, b: datetime.datetime) -> None:
                    \"\"\"Not implemented by pytest-indigo.\"\"\"
            """,
            exports={"Device": "Device"},
            header=(
                f"{FUTURE}\n{HEADER}\nfrom typing import Any, Callable\nimport datetime\n{IMPORT}"
            ),
        )
        assert found.reload().mock.Device is not None

    def test_aliased_imports_keep_their_alias(self, project):
        found = project(
            """
            import numbers as nb
            from typing import Any as A
            class Device:
                def go(self, a: A, b: nb.Number) -> None: ...
            """,
            module_text(
                "class Device:\n    pass",
                exports={"Device": "Device"},
                header=f"{HEADER}\nfrom typing import Callable",
            ),
        )

        found.plan().apply()

        assert found.text == module_text(
            """
            class Device:
                pass

                @not_implemented
                def go(self, a: A, b: nb.Number) -> None:
                    \"\"\"Not implemented by pytest-indigo.\"\"\"
            """,
            exports={"Device": "Device"},
            header=(
                f"{FUTURE}\n{HEADER}\nfrom typing import Any as A, Callable\nimport numbers as nb\n{IMPORT}"
            ),
        )
        assert found.reload().mock.Device is not None

    def test_an_alias_already_bound_is_not_imported_again(self, project):
        found = project(
            """
            from typing import Any as A
            class Device:
                def go(self, a: A) -> None: ...
            """,
            module_text(
                "class Device:\n    pass",
                exports={"Device": "Device"},
                header=f"{HEADER}\nfrom typing import Any as A",
            ),
        )

        found.plan().apply()

        assert f"{HEADER}\nfrom typing import Any as A\n{IMPORT}\n" in found.text

    def test_dotted_imports(self, project):
        found = project(
            """
            import os.path
            class Device:
                def go(self, a: os.PathLike) -> None: ...
            """,
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert f"{HEADER}\nimport os.path\n{IMPORT}\n" in found.text
        assert found.reload().mock.Device is not None

    def test_decorators_import_is_merged_into_an_existing_one(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                class Device:
                    def go(self): ...
                """,
                exports={"Device": "Device"},
                header=(
                    f"{HEADER}\nfrom pytest_indigo.decorators import min_api_version"
                ),
            ),
        )

        found.plan().apply()

        assert found.text == module_text(
            """
            class Device:
                @not_implemented
                def go(self): ...
            """,
            exports={"Device": "Device"},
            header=(
                f"{HEADER}\n"
                "from pytest_indigo.decorators import min_api_version, not_implemented"
            ),
        )

    def test_name_already_imported_is_not_added_again(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                class Device:
                    def go(self): ...
                """,
                exports={"Device": "Device"},
                header=f"{HEADER}\n{IMPORT}",
            ),
        )
        # Decorating needs the import, which the module already has
        plan = found.plan()
        plan.apply()

        assert found.text.count(IMPORT) == 1

    def test_no_imports_with_a_docstring(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                class Device:
                    def go(self): ...
                """,
                exports={"Device": "Device"},
                header='"""The mock."""',
                base=NO_IMPORT_BASE,
            ),
        )

        found.plan().apply()

        assert found.text == module_text(
            """
            class Device:
                @not_implemented
                def go(self): ...
            """,
            exports={"Device": "Device"},
            header=f'"""The mock."""\n{IMPORT}',
            base=NO_IMPORT_BASE,
        )

    def test_no_imports_and_no_docstring(self, project):
        found = project(
            "class Device:\n    def go(self): ...\n",
            module_text(
                """
                class Device:
                    def go(self): ...
                """,
                exports={"Device": "Device"},
                header="",
                base=NO_IMPORT_BASE,
            ),
        )

        found.plan().apply()

        assert found.text.startswith(f"{IMPORT}\nclass Device:\n")
        assert found.reload().mock.Device is not None

    def test_name_the_stub_does_not_import(self, project):
        found = project(
            "class Device:\n    def go(self, a: Unknown) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        with pytest.raises(ScaffoldError, match="can't import Unknown into") as error:
            found.plan()

        assert str(found.path) in str(error.value)
        assert "neither the stubs nor the mock define it" in str(error.value)

    def test_name_in_a_default_value_is_imported(self, project):
        found = project(
            "from typing import Any\nclass Device:\n    def go(self, a=Any) -> None: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert "from typing import Any\n" in found.text

    def test_name_in_the_return_annotation_is_imported(self, project):
        found = project(
            "from typing import Any\nclass Device:\n    def go(self) -> Any: ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert "from typing import Any\n" in found.text

    def test_name_in_an_attribute_annotation_is_imported(self, project):
        found = project(
            "from typing import Any\nclass Device:\n    name: Any\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        found.plan().apply()

        assert "from typing import Any\n" in found.text

    def test_name_in_an_attribute_annotation_the_stub_does_not_import(self, project):
        found = project(
            "class Device:\n    name: Unknown\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        with pytest.raises(ScaffoldError, match="can't import Unknown"):
            found.plan()

    def test_member_that_is_not_a_function_or_an_attribute(self, project):
        found = project(
            "class Device:\n    x = 1\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )

        with pytest.raises(
            ScaffoldError, match="x isn't a function or an attribute in the stubs"
        ):
            found.plan()

    def test_nothing_is_written_when_planning_fails(self, project):
        found = project(
            "class Device:\n    def go(self, a: Unknown): ...\n",
            module_text("class Device:\n    pass", exports={"Device": "Device"}),
        )
        before = found.text

        with pytest.raises(ScaffoldError):
            found.plan()

        assert found.text == before


# MARK: Scaffold.apply()
class TestApply:
    def test_no_edits(self, tmp_path):
        assert Scaffold().apply() == []

    def test_edits_are_applied_last_first(self, tmp_path):
        path = tmp_path / "a.py"
        path.write_text("one\ntwo\nthree\nfour\n")
        plan = Scaffold()
        plan.edits[path] = [
            Edit(1, 1, ["inserted at 1"]),
            Edit(3, 4, ["replaced four", "and more"]),
            Edit(0, 0, ["top"]),
        ]

        assert plan.apply() == [path]

        assert path.read_text() == (
            "top\none\ninserted at 1\ntwo\nthree\nreplaced four\nand more\n"
        )

    def test_inserts_at_the_same_line_keep_their_order(self, tmp_path):
        path = tmp_path / "a.py"
        path.write_text("one\ntwo\n")
        plan = Scaffold()
        plan.edits[path] = [Edit(1, 1, ["a"]), Edit(1, 1, ["b"]), Edit(1, 1, ["c"])]

        plan.apply()

        assert path.read_text() == "one\na\nb\nc\ntwo\n"

    def test_replacement_and_insert_at_the_same_start(self, tmp_path):
        path = tmp_path / "a.py"
        path.write_text("one\ntwo\n")
        plan = Scaffold()
        plan.edits[path] = [Edit(1, 2, ["TWO"]), Edit(2, 2, ["end"])]

        plan.apply()

        assert path.read_text() == "one\nTWO\nend\n"

    def test_returns_sorted_paths_and_writes_each_file(self, tmp_path):
        b, a = tmp_path / "b.py", tmp_path / "a.py"
        b.write_text("b\n")
        a.write_text("a\n")
        plan = Scaffold()
        plan.edits[b] = [Edit(1, 1, ["more b"])]
        plan.edits[a] = [Edit(0, 0, ["more a"])]

        assert plan.apply() == [a, b]

        assert a.read_text() == "more a\na\n"
        assert b.read_text() == "b\nmore b\n"

    def test_a_missing_final_newline_is_added(self, tmp_path):
        path = tmp_path / "a.py"
        path.write_text("one")
        plan = Scaffold()
        plan.edits[path] = [Edit(0, 0, ["zero"])]

        plan.apply()

        assert path.read_text() == "zero\none\n"


# MARK: Helpers
class TestStubPath:
    def test_package(self, tmp_path):
        assert _stub_path(tmp_path, "indigo", "indigo") == tmp_path / "__init__.pyi"

    def test_submodule(self, tmp_path):
        assert _stub_path(tmp_path, "indigo", "indigo.utils") == tmp_path / "utils.pyi"


class TestStubFile:
    def write(self, tmp_path: Path, source: str) -> _StubFile:
        path = tmp_path / "__init__.pyi"
        path.write_text(textwrap.dedent(source))
        return _StubFile(path)

    def test_imports(self, tmp_path):
        stub = self.write(
            tmp_path,
            """
            import datetime
            import numpy as np
            from typing import Any, Final as F
            from . import utils
            from .other import Thing
            """,
        )

        assert stub.imports == {
            "datetime": (None, "datetime"),
            "np": (None, "numpy as np"),
            "Any": ("typing", "Any"),
            "F": ("typing", "Final as F"),
        }

    def test_imports_are_only_read_at_the_top_level(self, tmp_path):
        stub = self.write(
            tmp_path,
            """
            if True:
                import os
            class A:
                from typing import Any
            """,
        )

        assert stub.imports == {}

    def test_module_member(self, tmp_path):
        stub = self.write(tmp_path, "def a(): ...\ndef b(): ...\n")

        assert [n.name for n in stub.module_member("b")] == ["b"]

    def test_class_member_in_a_nested_class(self, tmp_path):
        stub = self.write(
            tmp_path,
            """
            class A:
                def go(self): ...
                class B:
                    def go(self): ...
                    def other(self): ...
            """,
        )

        nodes = stub.class_member("A.B", "go")

        assert len(nodes) == 1
        assert nodes[0].lineno == 5

    def test_docstring_without_a_node(self, tmp_path):
        stub = self.write(tmp_path, "")

        assert stub.docstring(None, "  ") == [f"  {NO_DOCSTRING}"]


class TestNamed:
    def parse(self, source: str) -> list[ast.stmt]:
        return ast.parse(textwrap.dedent(source)).body

    def test_overloads_are_left_out(self):
        body = self.parse(
            """
            @overload
            def x(a: int) -> int: ...
            @typing.overload
            def x(a: str) -> str: ...
            def x(a): ...
            """
        )

        assert [node.lineno for node in _named(body, "x")] == [6]

    def test_only_overloads(self):
        body = self.parse("@overload\ndef x(a: int) -> int: ...\n")

        with pytest.raises(ScaffoldError, match="x only has @overload signatures"):
            _named(body, "x")

    def test_other_decorators_are_not_overloads(self):
        body = self.parse("@decorators[0]\ndef x(a): ...\n")

        assert len(_named(body, "x")) == 1

    def test_function_and_property_setter(self):
        body = self.parse(
            """
            @property
            def x(self): ...
            @x.setter
            def x(self, v): ...
            def y(self): ...
            """
        )

        assert [n.lineno for n in _named(body, "x")] == [3, 5]

    def test_async_function(self):
        assert len(_named(self.parse("async def x(): ..."), "x")) == 1

    def test_attribute_with_its_docstring(self):
        body = self.parse(
            """
            x: int
            "The x."
            y: int
            """
        )

        assert [type(n).__name__ for n in _named(body, "x")] == ["AnnAssign", "Expr"]
        assert [type(n).__name__ for n in _named(body, "y")] == ["AnnAssign"]

    def test_attribute_followed_by_a_statement_that_is_not_a_string(self):
        body = self.parse("x: int\ny = 1\n")

        assert [type(n).__name__ for n in _named(body, "x")] == ["AnnAssign"]

    def test_attribute_followed_by_a_non_string_expression(self):
        body = self.parse("x: int\n1\n")

        assert len(_named(body, "x")) == 1

    def test_attribute_followed_by_an_expression_that_is_not_constant(self):
        body = self.parse("x: int\nfoo()\n")

        assert len(_named(body, "x")) == 1

    def test_plain_assignment_is_named(self):
        body = self.parse("x = 1\ny = x\nz, w = 1, 2\n")

        assert [n.lineno for n in _named(body, "x")] == [1]
        assert [n.lineno for n in _named(body, "y")] == [2]

    def test_assignment_to_an_attribute_or_a_tuple_is_not_named(self):
        body = self.parse("self.x = 1\nself.x: int\nz, w = 1, 2\n")

        assert _named(body, "x") == []
        assert _named(body, "z") == []


class TestClassNode:
    def test_nested(self):
        tree = ast.parse("class A:\n    class B:\n        pass\nclass B: ...\n")

        assert _class_node(tree, "A.B").lineno == 2
        assert _class_node(tree, "B").lineno == 4


class TestBoundNames:
    def test_names(self):
        tree = ast.parse(
            textwrap.dedent(
                """
                import os
                import a.b
                import c.d as e
                from f import g, h as i
                def j(): ...
                async def k(): ...
                class L: ...
                m = n = 1
                o: int = 1
                p: int
                q.r = 1
                (s, t) = 1, 2
                u.v: int = 1
                for w in []: ...
                """
            )
        )

        assert _bound_names(tree) == {
            "os",
            "a",
            "e",
            "g",
            "i",
            "j",
            "k",
            "L",
            "m",
            "n",
            "o",
            "p",
        }

    def test_empty_module(self):
        assert _bound_names(ast.parse("")) == set()


class TestAfterDocstring:
    def test_empty_module(self):
        assert _after_docstring(ast.parse("")) == 0

    def test_docstring(self):
        assert _after_docstring(ast.parse('"""A\nB."""\nx = 1\n')) == 2

    def test_no_docstring(self):
        assert _after_docstring(ast.parse("x = 1\n")) == 0

    def test_first_statement_is_a_number(self):
        assert _after_docstring(ast.parse("1\n")) == 0
