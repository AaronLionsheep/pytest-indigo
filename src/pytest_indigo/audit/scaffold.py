"""
Scaffold the mock from the stubs, so that nothing in it returns ``None`` silently.

``python -m pytest_indigo.audit --scaffold`` edits the mock's source in place. It only touches what the audit finds
missing or empty, so running it again after the stubs change adds just the new members:

- An empty member, whose body is only a docstring, ``...`` or ``pass``, gets ``@not_implemented``.
- A missing member of a class the mock has, or a missing function of a module, is added at the end of the class or
  module with the stub's signature and docstring, and ``@not_implemented``.
- A class the mock doesn't have is created in the module ``LAYOUT`` names for it, with its bases and docstring, and
  exported from the mock. A class the mock's package defines but doesn't export is exported.
- A missing module attribute whose type is a stub class, such as ``indigo.variables``, is set to an instance of it
  when the mock resets. A missing submodule, such as ``indigo.utils``, is exported from the mock.

Members of the classes a run creates are added by the next run, so ``--scaffold`` runs until nothing is created.
Format the edited files with ``ruff format`` afterwards.
"""

import ast
import builtins
import copy
import importlib
import inspect
import textwrap
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .resolve import (
    AuditResult,
    MemberResult,
    Status,
    _function_node,
    classify_function,
    lookup,
)
from .stubs import Kind

HAND_WRITTEN = {
    "indigo.PluginBase": (
        "plugins subclass it, so it follows Indigo's plugin_base.py, where many members are callbacks that "
        "do nothing or that Indigo only calls when a plugin defines them"
    ),
}
"""Stub classes the scaffold leaves alone, and why."""

LAYOUT = {
    # Element types: a folder each, like device/
    "indigo.Event": "pytest_indigo.indigo.base.event",
    "indigo.VariableList": "pytest_indigo.indigo.variable.collection",
    "indigo.Variable": "pytest_indigo.indigo.variable.models",
    "indigo.VariableCmds": "pytest_indigo.indigo.variable.commands",
    "indigo.TriggerList": "pytest_indigo.indigo.trigger.collection",
    **dict.fromkeys(
        [
            "indigo.Trigger",
            "indigo.PluginEventTrigger",
            "indigo.DeviceStateChangeTrigger",
            "indigo.VarValueChangeTrigger",
        ],
        "pytest_indigo.indigo.trigger.models",
    ),
    **dict.fromkeys(
        [
            "indigo.EventTriggerCmds",
            "indigo.TriggerDevStateChangeCmds",
            "indigo.TriggerVarValChangeCmds",
            "indigo.TriggerPluginEventCmds",
        ],
        "pytest_indigo.indigo.trigger.commands",
    ),
    "indigo.ScheduleList": "pytest_indigo.indigo.schedule.collection",
    "indigo.Schedule": "pytest_indigo.indigo.schedule.models",
    "indigo.EventScheduleCmds": "pytest_indigo.indigo.schedule.commands",
    "indigo.ActionGroupList": "pytest_indigo.indigo.action_group.collection",
    "indigo.ActionGroup": "pytest_indigo.indigo.action_group.models",
    "indigo.ActionGroupCmds": "pytest_indigo.indigo.action_group.commands",
    "indigo.ControlPageList": "pytest_indigo.indigo.control_page.collection",
    "indigo.ControlPage": "pytest_indigo.indigo.control_page.models",
    "indigo.ControlPageCmds": "pytest_indigo.indigo.control_page.commands",
    # Everything else: a module each, like server.py
    **dict.fromkeys(
        [
            "indigo.BaseAction",
            "indigo.PluginAction",
            "indigo.UniversalAction",
            "indigo.DeviceAction",
            "indigo.ThermostatAction",
            "indigo.SensorAction",
            "indigo.SprinklerAction",
            "indigo.SpeedControlAction",
        ],
        "pytest_indigo.indigo.actions",
    ),
    **dict.fromkeys(
        [
            "indigo.InsteonCmd",
            "indigo.InsteonCmdInterface",
            "indigo.X10Cmd",
            "indigo.X10CmdInterface",
            "indigo.ZWaveInterface",
        ],
        "pytest_indigo.indigo.protocols",
    ),
    "indigo.CallbackCompleteHandler": "pytest_indigo.indigo.plugin",
    "indigo.HostInfo": "pytest_indigo.indigo.server",
    "indigo.utils": "pytest_indigo.indigo.utils",
}
"""
The module that each class the mock doesn't have yet is created in, and each submodule. A submodule's classes are
created in the submodule. Anything else stops the scaffold, so a new stub class gets a home on purpose.
"""

ENUMS = ("Enum", "IntEnum", "StrEnum", "Flag", "IntFlag")
"""Bases that make a class an enumeration. Their members need values, which the stubs don't have."""

DECORATORS = "pytest_indigo.decorators"
FUTURE = "__future__"
"""Code copied from the stubs needs ``from __future__ import annotations``: its annotations name classes freely."""
NOT_IMPLEMENTED = "not_implemented"

NO_DOCSTRING = '"""Not implemented by pytest-indigo."""'

KEPT_DECORATORS = ("property", "staticmethod", "classmethod")
"""Stub decorators the scaffold copies, besides property setters and deleters."""


class ScaffoldError(Exception):
    """The scaffold can't write a member, for example because a name in its signature can't be imported."""


@dataclass
class Edit:
    start: int
    """The first line replaced, counted from 0."""
    end: int
    """The line after the last one replaced. The same as ``start`` to insert."""
    text: list[str]


@dataclass
class Scaffold:
    edits: dict[Path, list[Edit]] = field(default_factory=lambda: defaultdict(list))
    decorated: list[str] = field(default_factory=list)
    """Empty members that get ``@not_implemented``."""
    added: list[str] = field(default_factory=list)
    """Missing members that are added."""
    created: dict[Path, list[str]] = field(default_factory=dict)
    """New files and their lines."""
    classes: list[str] = field(default_factory=list)
    """Missing classes that are created."""
    wired: list[str] = field(default_factory=list)
    """Classes, submodules and attributes that are added to the mock module."""
    skipped: list[str] = field(default_factory=list)
    """What the scaffold leaves alone, and why."""

    @property
    def again(self) -> bool:
        """True when the next run has more to do: the members of the classes this one creates or exports."""
        return bool(self.classes or self.wired)

    def apply(self) -> list[Path]:
        """Write the new files and the edits, and return the files changed."""
        for path, lines in self.created.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            package = path.parent / "__init__.py"
            if not package.exists():
                package.write_text("")
            path.write_text("\n".join(lines) + "\n")
        for path, edits in self.edits.items():
            lines = path.read_text().splitlines()
            # Last first, so earlier lines don't move, and inserts at the same line keep their order
            ordered = sorted(
                enumerate(edits), key=lambda item: (item[1].start, item[0])
            )
            for _, edit in reversed(ordered):
                lines[edit.start : edit.end] = edit.text
            path.write_text("\n".join(lines) + "\n")
        return sorted({*self.edits, *self.created})


def scaffold(
    stubs: Path, audit: AuditResult, mock: Any, layout: dict[str, str] = LAYOUT
) -> Scaffold:
    """Plan the edits that scaffold the mock for an audit of ``mock`` against the stubs at ``stubs``."""
    plan = Scaffold()
    package = stubs.name.removesuffix("-stubs")
    module_names = sorted(
        (result.name for result in audit.modules), key=len, reverse=True
    )
    files = _Files(plan, _Index(mock), layout, package)
    mock_class = _MockClass(files, mock)

    def stub_of(name: str) -> tuple[str, str, "_StubFile"]:
        """The stub module, the qualname in it, and the stub file of a stub class's full name."""
        module = next(m for m in module_names if name.startswith(f"{m}."))
        return (
            module,
            name[len(module) + 1 :],
            _StubFile(_stub_path(stubs, package, module)),
        )

    for klass in audit.classes:
        if klass.name in HAND_WRITTEN:
            plan.skipped.append(f"{klass.name}: {HAND_WRITTEN[klass.name]}")
            continue
        module, qualname, stub = stub_of(klass.name)
        if klass.runtime is None:
            files.create_class(klass.name, module, qualname, stub, mock_class, package)
            continue
        if stub.is_enum(stub.class_node(qualname)):
            if any(m.status is Status.MISSING for m in klass.members):
                plan.skipped.append(
                    f"{klass.name}: enumerations need their members' values, which the stubs don't have, so add "
                    "them by hand"
                )
            continue
        for member in klass.members:
            if member.status is Status.EMPTY:
                _decorate(
                    plan,
                    files,
                    f"{klass.name}.{member.name}",
                    lookup(klass.runtime, member.name),
                )
            elif member.status is not Status.MISSING:
                continue
            elif member.kind is Kind.CLASS:
                plan.skipped.append(
                    f"{klass.name}.{member.name}: nested classes aren't scaffolded yet"
                )
            else:
                nodes = stub.class_member(qualname, member.name)
                files.append_to_class(
                    klass.runtime, stub, nodes, member, add_self=False
                )
                plan.added.append(f"{klass.name}.{member.name}")

    for result in audit.modules:
        if not result.present:
            if result.name not in layout:
                raise ScaffoldError(
                    f"{result.name} has no module in LAYOUT, so add it there"
                )
            mock_class.export(
                result.name.rpartition(".")[2], layout[result.name], submodule=True
            )
            plan.wired.append(result.name)
            continue
        stub = _StubFile(_stub_path(stubs, package, result.name))
        target = (
            mock
            if result.name == package
            else lookup(mock, result.name.rpartition(".")[2])
        )
        for member in result.members:
            name = f"{result.name}.{member.name}"
            if member.status is Status.EMPTY:
                _decorate(plan, files, name, lookup(target, member.name))
            elif member.status is not Status.MISSING or member.kind is Kind.MODULE:
                continue  # Missing submodules are handled on their own
            elif member.kind is Kind.CLASS:
                # A class the mock has but doesn't export, such as DeviceCmds, which it only uses for indigo.device
                module = files.index.module_of(member.name)
                if target is mock and module and member.name not in mock_class.exported:
                    mock_class.export(member.name, module)
                    plan.wired.append(name)
            elif member.kind is Kind.METHOD:
                nodes = stub.module_member(member.name)
                if target is mock:
                    files.append_to_class(
                        type(mock), stub, nodes, member, add_self=True
                    )
                else:
                    files.append_to_module(Path(target.__file__), stub, nodes)
                plan.added.append(name)
            else:
                _attribute(
                    plan, files, mock_class, stub, name, member.name, target is mock
                )

    files.add_imports()
    return plan


def _attribute(
    plan: Scaffold,
    files: "_Files",
    mock_class: "_MockClass",
    stub: "_StubFile",
    name: str,
    attribute: str,
    in_package: bool,
) -> None:
    """A missing module attribute: an instance of a stub class, a name the mock's package defines, or an alias."""
    nodes = stub.module_member(attribute)
    node = nodes[0]
    if (
        isinstance(node, ast.AnnAssign)
        and in_package
        and ast.unparse(node.annotation) in stub.classes
    ):
        mock_class.instance(attribute, nodes, stub)
        plan.wired.append(name)
    elif (
        isinstance(node, ast.Assign) and in_package and files.index.module_of(attribute)
    ):
        mock_class.export(attribute, files.index.module_of(attribute))
        plan.wired.append(name)
    elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Name):
        line = f"{attribute} = {node.value.id}"
        if in_package:
            mock_class.body_lines([f"    {line}"])
            files.import_names(mock_class.path, stub, [node.value])
        else:
            files.append_lines(
                files.module_path(name.rpartition(".")[0]),
                stub,
                ["", "", line],
                [node.value],
            )
        plan.added.append(name)
    else:
        plan.skipped.append(
            f"{name}: constants need their values, which the stubs don't have, so add it by hand"
        )


def _stub_path(stubs: Path, package: str, module: str) -> Path:
    return stubs / (
        "__init__.pyi" if module == package else f"{module.rpartition('.')[2]}.pyi"
    )


def _decorate(plan: Scaffold, files: "_Files", name: str, value: Any) -> None:
    """Put ``@not_implemented`` on the empty functions of a member: a function, or a property's getter and setter."""
    if isinstance(value, property):
        functions = [value.fget, value.fset, value.fdel]
    elif isinstance(value, staticmethod | classmethod):
        functions = [value.__func__]
    else:
        functions = [value]

    for function in functions:
        if function is None or classify_function(function) is not Status.EMPTY:
            continue
        code = inspect.unwrap(function).__code__
        node = _function_node(code.co_filename, code.co_firstlineno)
        path = Path(code.co_filename)
        indent = " " * node.col_offset
        files.edit(
            path,
            Edit(node.lineno - 1, node.lineno - 1, [f"{indent}@{NOT_IMPLEMENTED}"]),
        )
        files.need(path, DECORATORS, NOT_IMPLEMENTED)
    plan.decorated.append(name)


class _StubFile:
    """A stub file's source, to copy members, docstrings and imports from."""

    def __init__(self, path: Path):
        self.source = path.read_text()
        self.tree = ast.parse(self.source)
        self.classes = {
            node.name: node for node in self.tree.body if isinstance(node, ast.ClassDef)
        }
        """The stub's top-level classes, by name."""
        self.imports: dict[str, tuple[str | None, str]] = {}
        """
        The names the stub imports, and how: ``{name: (module, import)}``. ``module`` is ``None`` for ``import x``,
        and ``import`` is what follows ``import``, for example ``Any as A``.
        """
        for node in self.tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.imports[_binds(alias)] = (None, ast.unparse(alias))
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                for alias in node.names:
                    self.imports[_binds(alias)] = (node.module, ast.unparse(alias))

    def module_member(self, name: str) -> list[ast.stmt]:
        return _named(self.tree.body, name)

    def class_member(self, qualname: str, name: str) -> list[ast.stmt]:
        return _named(self.class_node(qualname).body, name)

    def class_node(self, qualname: str) -> ast.ClassDef:
        return _class_node(self.tree, qualname)

    def is_enum(self, node: ast.ClassDef) -> bool:
        """True when the class is an enumeration, directly or through a base in the stub."""
        for base in node.bases:
            name = _last_name(base)
            if name in ENUMS or (
                name in self.classes and self.is_enum(self.classes[name])
            ):
                return True
        return False

    def docstring(self, node: ast.stmt | None, indent: str) -> list[str]:
        """The docstring as written in the stub, re-indented, or a placeholder."""
        if node is None:
            return [indent + NO_DOCSTRING]
        text = ast.get_source_segment(self.source, node)
        assert text is not None
        first, *rest = text.splitlines()
        rest = textwrap.dedent("\n".join(rest)).splitlines() if rest else []
        return [
            indent + first.strip(),
            *[indent + line if line else "" for line in rest],
        ]


def _named(body: list[ast.stmt], name: str) -> list[ast.stmt]:
    """
    The statements that declare ``name``: a function, a property's getter and setter, an annotated attribute and its
    docstring, or an assignment.
    """
    nodes: list[ast.stmt] = []
    overloads = 0
    for index, node in enumerate(body):
        if (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and node.name == name
        ):
            # Overloads only describe the implementation's signatures to type checkers
            if any(_last_name(d) == "overload" for d in node.decorator_list):
                overloads += 1
            else:
                nodes.append(node)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
        ):
            nodes.append(node)
            # An attribute's docstring is the string after it
            following = body[index + 1] if index + 1 < len(body) else None
            if following is not None and _is_string(following):
                nodes.append(following)
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            nodes.append(node)
    if overloads and not nodes:
        raise ScaffoldError(
            f"{name} only has @overload signatures in the stubs, so add it by hand"
        )
    return nodes


def _last_name(node: ast.expr) -> str | None:
    """``overload`` for ``overload`` and ``typing.overload``."""
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else None


def _is_string(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


class _Index:
    """Where the mock's package defines each top-level name, read from its source."""

    def __init__(self, mock: Any):
        module = type(mock).__module__.split(".")
        file = Path(inspect.getsourcefile(type(mock)) or "")
        self.root = file.parents[len(module) - 1]
        """The folder the mock's package is in, such as ``src``."""
        top = self.root / module[0]
        files = (
            sorted(top.rglob("*.py"))
            if top.is_dir()
            else sorted(self.root.glob("*.py"))
        )
        self.where: dict[str, list[str]] = defaultdict(list)
        for path in files:
            dotted = ".".join(
                path.relative_to(self.root).with_suffix("").parts
            ).removesuffix(".__init__")
            for name in _defined_names(ast.parse(path.read_text())):
                self.where[name].append(dotted)

    def module_of(self, name: str) -> str | None:
        modules = self.where.get(name, [])
        if len(modules) > 1:
            raise ScaffoldError(
                f"{name} is defined in {', '.join(modules)}, so the scaffold can't tell which to use"
            )
        return modules[0] if modules else None

    def path_of(self, module: str) -> Path:
        path = self.root.joinpath(*module.split("."))
        return path / "__init__.py" if path.is_dir() else path.with_suffix(".py")

    def load(self, name: str) -> Any:
        """The object the mock's package defines as ``name``, or ``None``."""
        module = self.module_of(name)
        return getattr(importlib.import_module(module), name) if module else None


class _Files:
    """The edits and new files, and the names each file must import for them."""

    def __init__(
        self, plan: Scaffold, index: _Index, layout: dict[str, str], package: str
    ):
        self.plan = plan
        self.package = package
        self.index = index
        self.layout = layout
        self.pending: dict[str, str] = {}
        """The classes this run creates, and their modules."""
        self.needed: dict[Path, dict[str | None, set[str]]] = defaultdict(
            lambda: defaultdict(set)
        )

    def source(self, path: Path) -> str:
        return (
            "\n".join(self.plan.created[path])
            if path in self.plan.created
            else path.read_text()
            if path.exists()
            else ""
        )

    def module_path(self, stub_module: str) -> Path:
        """The file of a stub submodule's mock, such as ``indigo/utils.py`` for ``indigo.utils``."""
        if stub_module not in self.layout:
            raise ScaffoldError(
                f"{stub_module} has no module in LAYOUT, so add it there"
            )
        return self.index.path_of(self.layout[stub_module])

    def append_lines(
        self, path: Path, stub: "_StubFile", lines: list[str], nodes: list[ast.AST]
    ) -> None:
        """Add lines at the end of a file, which is created if it doesn't exist."""
        if path in self.plan.created or not path.exists():
            self.plan.created.setdefault(path, []).extend(lines)
        else:
            end = len(path.read_text().splitlines())
            self.edit(path, Edit(end, end, lines))
        self.import_names(path, stub, nodes)

    def create_class(
        self,
        name: str,
        module: str,
        qualname: str,
        stub: "_StubFile",
        mock_class: "_MockClass",
        package: str,
    ) -> None:
        """Create a class the mock doesn't have, or export it if the mock's package already defines it."""
        if "." in qualname:
            return  # The class it's nested in lists it as skipped
        node = stub.class_node(qualname)
        existing = self.index.module_of(qualname) if module == package else None
        if existing is not None:
            mock_class.export(qualname, existing)
            self.plan.wired.append(name)
            return
        target = self.layout.get(name if module == package else module)
        if target is None:
            raise ScaffoldError(f"{name} has no module in LAYOUT, so add it there")

        self.pending[qualname] = target
        path = self.index.path_of(target)
        base_nodes = [self._code(base) for base in node.bases]
        bases = ", ".join(ast.unparse(base) for base in base_nodes)
        docstring = node.body[0] if _is_string(node.body[0]) else None
        lines = [
            "",
            "",
            f"class {qualname}({bases}):" if bases else f"class {qualname}:",
        ]
        self.append_lines(
            path, stub, [*lines, *stub.docstring(docstring, "    ")], list(base_nodes)
        )
        if module == package:
            mock_class.export(qualname, target)
        self.plan.classes.append(name)

    def append_to_module(
        self, path: Path, stub: "_StubFile", nodes: list[ast.stmt]
    ) -> None:
        """Add a missing function at the end of a submodule's file."""
        lines = [""]
        for node in nodes:
            assert isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            lines += ["", *self._function(path, stub, node, "", add_self=False)]
        self.append_lines(path, stub, lines, [])

    def edit(self, path: Path, edit: Edit) -> None:
        # A function inherited by several stub classes is found once for each
        if edit not in self.plan.edits[path]:
            self.plan.edits[path].append(edit)

    def need(self, path: Path, module: str | None, name: str) -> None:
        self.needed[path][module].add(name)

    def append_to_class(
        self,
        runtime: type,
        stub: _StubFile,
        nodes: list[ast.stmt],
        member: MemberResult,
        add_self: bool,
    ) -> None:
        """Add a missing member at the end of ``runtime``'s class body."""
        path = Path(inspect.getsourcefile(runtime) or "")
        tree = ast.parse(path.read_text())
        klass = _class_node(tree, runtime.__qualname__)
        indent = " " * (klass.body[0].col_offset)

        lines = [""]
        for node in nodes:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                lines += self._function(path, stub, node, indent, add_self)
            elif isinstance(node, ast.AnnAssign):
                docstring = nodes[1] if len(nodes) > 1 else None
                lines += self._attribute(path, stub, node, docstring, indent)
        if not any(line.strip() for line in lines):
            raise ScaffoldError(
                f"{member.name} isn't a function or an attribute in the stubs"
            )
        self.edit(path, Edit(klass.end_lineno or 0, klass.end_lineno or 0, lines))

    def _function(
        self,
        path: Path,
        stub: _StubFile,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        indent: str,
        add_self: bool,
    ) -> list[str]:
        args = self._arguments(node.args)
        if add_self:
            # A module function becomes a method of the mock module's class
            if args.posonlyargs:
                args.posonlyargs = [ast.arg("self"), *args.posonlyargs]
            else:
                args.args = [ast.arg("self"), *args.args]

        decorators = [
            ast.unparse(decorator)
            for decorator in node.decorator_list
            if ast.unparse(decorator) in KEPT_DECORATORS
            or (
                isinstance(decorator, ast.Attribute)
                and decorator.attr in ("setter", "deleter")
            )
        ]
        return_node = self._annotation(node.returns)
        returns = f" -> {ast.unparse(return_node)}" if return_node else ""
        prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"

        self.import_names(path, stub, [args, return_node])
        self.need(path, FUTURE, "annotations")
        self.need(path, DECORATORS, NOT_IMPLEMENTED)

        first = node.body[0] if node.body and _is_string(node.body[0]) else None
        return [
            *[f"{indent}@{decorator}" for decorator in decorators],
            f"{indent}@{NOT_IMPLEMENTED}",
            f"{indent}{prefix} {node.name}({ast.unparse(args)}){returns}:",
            *stub.docstring(first, indent + "    "),
        ]

    def _attribute(
        self,
        path: Path,
        stub: _StubFile,
        node: ast.AnnAssign,
        docstring: ast.stmt | None,
        indent: str,
    ) -> list[str]:
        """An attribute becomes a property, so reading it raises ``NotImplementedException``."""
        assert isinstance(node.target, ast.Name)
        annotation = self._annotation(node.annotation)
        self.import_names(path, stub, [annotation])
        self.need(path, FUTURE, "annotations")
        self.need(path, DECORATORS, NOT_IMPLEMENTED)
        return [
            f"{indent}@property",
            f"{indent}@{NOT_IMPLEMENTED}",
            f"{indent}def {node.target.id}(self) -> {ast.unparse(annotation)}:",
            *stub.docstring(docstring, indent + "    "),
        ]

    def _arguments(self, args: ast.arguments) -> ast.arguments:
        """A copy of a stub's parameters, ready for the mock: see ``_annotation()`` and ``_code()``."""
        args = copy.deepcopy(args)
        every = [
            *args.posonlyargs,
            *args.args,
            *args.kwonlyargs,
            args.vararg,
            args.kwarg,
        ]
        for arg in every:
            if arg is not None:
                arg.annotation = self._annotation(arg.annotation)
        args.defaults = [self._code(default) for default in args.defaults]
        args.kw_defaults = [
            None if d is None else self._code(d) for d in args.kw_defaults
        ]
        return args

    def _annotation(self, node: ast.expr | None) -> ast.expr | None:
        """
        A stub annotation for the mock: unquoted, since the mock's files use ``from __future__ import annotations``,
        so the names in it are imported, and see ``_code()``.
        """
        return (
            None
            if node is None
            else _Unqualify(self.package, strings=True).visit(copy.deepcopy(node))
        )

    def _code(self, node: ast.expr) -> ast.expr:
        """Stub code for the mock: ``indigo.Dict`` becomes ``Dict``, imported from where the mock defines it."""
        return _Unqualify(self.package, strings=False).visit(copy.deepcopy(node))

    def import_names(
        self, path: Path, stub: "_StubFile", nodes: list[ast.AST | None]
    ) -> None:
        """
        Import the names that code copied from the stub uses and ``path`` doesn't define: the way the stub imports
        them, or from where the mock's package defines them or this run creates them.
        """
        bound = _bound_names(ast.parse(self.source(path)))
        for node in nodes:
            if node is None:
                continue
            for name in sorted(
                {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
            ):
                if name in bound or hasattr(builtins, name):
                    continue
                if name in stub.imports:
                    module, imported = stub.imports[name]
                    self.need(path, module, imported)
                    continue
                module = self.pending.get(name) or self.index.module_of(name)
                if module is None:
                    raise ScaffoldError(
                        f"can't import {name} into {path}: neither the stubs nor the mock define it, so add it by hand"
                    )
                if self.index.path_of(module) != path:
                    self.need(path, module, name)

    def add_imports(self) -> None:
        """Add the imports the edits need, merged into the file's existing ``from module import ...`` statements."""
        for path in self.plan.created:
            self._header(path, self.needed.get(path, {}))
        for path, modules in self.needed.items():
            if path in self.plan.created:
                continue
            tree = ast.parse(path.read_text())
            bound = _bound_names(tree)
            imports = [
                node
                for node in tree.body
                if isinstance(node, ast.Import | ast.ImportFrom)
            ]
            new_lines = []
            for module, names in sorted(
                ((m, n) for m, n in modules.items() if m != FUTURE),
                key=lambda item: item[0] or "",
            ):
                names = {name for name in names if _binds(_alias(name)) not in bound}
                if not names:
                    continue
                if module is None:
                    new_lines += [f"import {name}" for name in sorted(names)]
                    continue
                existing = next(
                    (
                        n
                        for n in imports
                        if isinstance(n, ast.ImportFrom)
                        and n.module == module
                        and not n.level
                    ),
                    None,
                )
                if existing is None:
                    new_lines.append(f"from {module} import {', '.join(sorted(names))}")
                    continue
                aliases = [*existing.names, *(_alias(name) for name in names)]
                merged = ast.ImportFrom(
                    module, sorted(aliases, key=lambda a: a.name), 0
                )
                self.edit(
                    path,
                    Edit(
                        existing.lineno - 1,
                        existing.end_lineno or 0,
                        [ast.unparse(merged)],
                    ),
                )
            if new_lines:
                line = (
                    (imports[-1].end_lineno or 0) if imports else _after_docstring(tree)
                )
                # First, so code added at the same line, such as a class in an empty file, comes after the imports
                self.plan.edits[path].insert(0, Edit(line, line, new_lines))
            if FUTURE in modules and "annotations" not in bound:
                # Before everything else, after the docstring: inserted last at the front of the edits
                line = _after_docstring(tree)
                future = Edit(line, line, [f"from {FUTURE} import annotations"])
                self.plan.edits[path].insert(0, future)

    def _header(self, path: Path, modules: dict[str | None, set[str]]) -> None:
        """The imports at the top of a new file. Its annotations can name classes defined below them."""
        imports = []
        for module, names in sorted(modules.items(), key=lambda item: item[0] or ""):
            if module == FUTURE:
                continue
            if module is None:
                imports += [f"import {name}" for name in sorted(names)]
            else:
                imports.append(f"from {module} import {', '.join(sorted(names))}")
        header = [
            f"from {FUTURE} import annotations",
            *([""] + imports if imports else []),
        ]
        body = self.plan.created[path]
        while body and not body[0]:
            body.pop(0)
        # Two blank lines between the imports and the first class or function
        body[:0] = [*header, "", ""]


class _MockClass:
    """Edits to the mock module's class: exports and attributes in its body, and instances it creates when it resets."""

    def __init__(self, files: _Files, mock: Any):
        self.files = files
        self.mock = mock
        klass = type(mock)
        self.path = Path(inspect.getsourcefile(klass) or "")
        node = _class_node(ast.parse(self.path.read_text()), klass.__qualname__)
        self.indent = " " * node.body[0].col_offset
        functions = [
            n
            for n in node.body
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
        ]
        first = functions[0] if functions else None
        # Exports and attributes go above the methods
        self.body_at = (
            (first.decorator_list or [first])[0].lineno - 1
            if first
            else node.end_lineno or 0
        )
        setup = next((f for f in functions if f.name == "reset"), None) or next(
            (f for f in functions if f.name == "__init__"), None
        )
        self.setup_at = setup.end_lineno if setup else None
        self.exported: set[str] = set()
        """The names this run exports."""

    def body_lines(self, lines: list[str]) -> None:
        self.files.edit(self.path, Edit(self.body_at, self.body_at, lines))

    def export(self, name: str, module: str, submodule: bool = False) -> None:
        """Export a class from ``module``, or ``module`` itself, as ``name``: ``Variable = Variable``."""
        self.exported.add(name)
        if submodule:
            parent, _, last = module.rpartition(".")
            self.files.need(
                self.path, parent, last if last == name else f"{last} as {name}"
            )
        else:
            self.files.need(self.path, module, name)
        self.body_lines([f"{self.indent}{name} = {name}"])

    def instance(
        self, attribute: str, nodes: list[ast.stmt], stub: "_StubFile"
    ) -> None:
        """An attribute whose type is a stub class, such as ``variables: VariableList``, set when the mock resets."""
        node = nodes[0]
        assert isinstance(node, ast.AnnAssign)
        klass = ast.unparse(node.annotation)
        if self.setup_at is None:
            raise ScaffoldError(
                f"{type(self.mock).__name__} has no reset() or __init__() to create {attribute} in"
            )
        docstring = stub.docstring(nodes[1], self.indent) if len(nodes) > 1 else []
        self.body_lines([f"{self.indent}{attribute}: {klass}", *docstring])
        self.files.import_names(self.path, stub, [node.annotation])
        arguments = self._arguments(klass, stub)
        self.files.edit(
            self.path,
            Edit(
                self.setup_at,
                self.setup_at,
                [f"{self.indent * 2}self.{attribute} = {klass}({arguments})"],
            ),
        )

    def _arguments(self, klass: str, stub: "_StubFile") -> str:
        """
        The arguments to create ``klass``: each required parameter of the nearest class in its stub bases that the
        mock's package defines, passed from the mock's attribute of the same name, as in ``ids=self.ids``.
        """
        runtime = self._nearest(klass, stub)
        if runtime is None or runtime.__init__ is object.__init__:
            return ""
        parameters = list(inspect.signature(runtime.__init__).parameters.values())[1:]
        required = [
            p.name
            for p in parameters
            if p.default is inspect.Parameter.empty
            and p.kind
            not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
        ]
        missing = [name for name in required if not hasattr(self.mock, name)]
        if missing:
            raise ScaffoldError(
                f"can't create {klass}: the mock has no {', '.join(missing)} to pass to it"
            )
        return ", ".join(f"{name}=self.{name}" for name in required)

    def _nearest(self, klass: str, stub: "_StubFile") -> type | None:
        found = self.files.index.load(klass)
        if isinstance(found, type):
            return found
        node = stub.classes.get(klass)
        for base in node.bases if node else []:
            name = _last_name(base)
            if name and (runtime := self._nearest(name, stub)) is not None:
                return runtime
        return None


class _Unqualify(ast.NodeTransformer):
    """
    Replace ``indigo.X`` with ``X``: a stub names its own package's classes that way, and the mock's are imported by
    name. With ``strings``, string annotations such as ``'indigo.ControlPage'`` are unquoted too.
    """

    def __init__(self, package: str, strings: bool):
        self.package = package
        self.strings = strings

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        if isinstance(node.value, ast.Name) and node.value.id == self.package:
            return ast.copy_location(ast.Name(node.attr, ast.Load()), node)
        return self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if not (self.strings and isinstance(node.value, str)):
            return node
        try:
            parsed = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return node
        return ast.copy_location(self.visit(parsed), node)


def _alias(text: str) -> ast.alias:
    """``Any as A`` as an ``ast.alias``."""
    name, _, asname = text.partition(" as ")
    return ast.alias(name, asname or None)


def _binds(alias: ast.alias) -> str:
    """The name an import binds: ``A`` for ``Any as A``, ``os`` for ``os.path``."""
    return alias.asname or alias.name.partition(".")[0]


def _class_node(tree: ast.Module, qualname: str) -> ast.ClassDef:
    body: list[ast.stmt] = tree.body
    klass = None
    for part in qualname.split("."):
        klass = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == part)
        body = klass.body
    assert klass is not None
    return klass


def _defined_names(tree: ast.Module) -> set[str]:
    """The names a module defines at the top level, without the ones it imports or only annotates."""
    names = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif (
            isinstance(node, ast.AnnAssign)
            and node.value is not None
            and isinstance(node.target, ast.Name)
        ):
            names.add(node.target.id)
    return names


def _bound_names(tree: ast.Module) -> set[str]:
    """The names a module defines or imports at the top level."""
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Import | ast.ImportFrom):
            names.update(
                (alias.asname or alias.name).partition(".")[0] for alias in node.names
            )
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _after_docstring(tree: ast.Module) -> int:
    first = tree.body[0] if tree.body else None
    return (first.end_lineno or 0) if first is not None and _is_string(first) else 0
