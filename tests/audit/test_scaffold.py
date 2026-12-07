import ast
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
    _named,
    _stub_path,
    _StubFile,
    scaffold,
)
from pytest_indigo.audit.stubs import read_stubs
from pytest_indigo.exceptions import NotImplementedException

from .conftest import WriteStubs

HEADER = "from types import ModuleType"
IMPORT = "from pytest_indigo.decorators import not_implemented"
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

    def plan(self) -> Scaffold:
        return scaffold(self.stubs, audit(read_stubs(self.stubs), self.mock), self.mock)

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

    def names() -> str:
        return f"scaffold_mock_{tmp_path.name.replace('-', '_')}_{next(counter)}"

    def build(stubs: str, text: str, **submodules: str) -> Project:
        return _import(
            write_stubs(stubs, **submodules), text, tmp_path, monkeypatch, names
        )

    yield build
    resolve._parse.cache_clear()


def scaffolded(found: Project) -> Project:
    """Plan and apply the scaffold, and return the project with the edited module imported again."""
    found.plan().apply()
    return found.reload()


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
            header=f"{HEADER}\n{IMPORT}",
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
            header=f"{HEADER}\n{IMPORT}",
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
            header=f"{HEADER}\n{IMPORT}",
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
            header=f"{HEADER}\n{IMPORT}",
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
            header=f"{HEADER}\n{IMPORT}",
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
            header=f"{HEADER}\n{IMPORT}",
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
            header=f"{HEADER}\n{IMPORT}",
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

        plan = found.plan()

        assert plan.skipped == [
            "indigo.Device.Inner: nested classes aren't scaffolded yet",
            "indigo.Device.Inner: the mock doesn't have this class yet",
        ]
        assert plan.added == []
        assert plan.edits == {}

    def test_class_the_mock_does_not_have(self, project):
        found = project("class Ghost:\n    def go(self): ...\n", module_text())

        plan = found.plan()

        assert plan.skipped == ["indigo.Ghost: the mock doesn't have this class yet"]
        assert plan.added == []
        assert plan.decorated == []
        assert plan.edits == {}

    def test_module_the_mock_does_not_have(self, project):
        found = project("", module_text(), utils="def beep(): ...\n")

        plan = found.plan()

        assert plan.skipped == ["indigo.utils: the mock doesn't have this module yet"]
        assert plan.edits == {}

    def test_module_attributes(self, project):
        found = project("version: str\ncount = 1\n", module_text())

        plan = found.plan()

        assert plan.skipped == [
            "indigo.version: module attributes aren't scaffolded yet",
            "indigo.count: module attributes aren't scaffolded yet",
        ]
        assert plan.added == []
        assert plan.edits == {}

    def test_missing_classes_and_modules_are_not_listed_as_members(self, project):
        found = project(
            "from . import utils\nclass Ghost: ...\n",
            module_text(),
            utils="",
        )
        found.mock.utils = SimpleNamespace()
        resolve._parse.cache_clear()

        plan = found.plan()

        assert plan.skipped == [
            "indigo.Ghost: the mock doesn't have this class yet",
            "indigo.utils: submodules aren't scaffolded yet",
        ]
        assert plan.edits == {}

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

        assert found.text == before.replace(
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
                f"{HEADER}\nfrom typing import Any, Callable\nimport datetime\n{IMPORT}"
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
                f"{HEADER}\nfrom typing import Any as A, Callable\nimport numbers as nb\n{IMPORT}"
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
        assert "add it to" in str(error.value)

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

    def test_plain_assignment_and_attribute_targets_are_not_named(self):
        body = self.parse("x = 1\nself.x: int\n")

        assert _named(body, "x") == []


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
