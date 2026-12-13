"""
Scaffold the mock from the stubs, so that nothing in it returns ``None`` silently.

``python -m pytest_indigo.audit --scaffold`` edits the mock's source in place. It only touches what the audit finds
missing or empty, so running it again after the stubs change adds just the new members:

- An empty member, whose body is only a docstring, ``...`` or ``pass``, gets ``@not_implemented``.
- A missing member of a class the mock has, or a missing function of the ``indigo`` module, is added at the end of
  the class with the stub's signature and docstring, and ``@not_implemented``.

Format the edited files with ``ruff format`` afterwards.
"""

import ast
import builtins
import copy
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

DECORATORS = "pytest_indigo.decorators"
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
    skipped: list[str] = field(default_factory=list)
    """What the scaffold leaves alone, and why."""

    def apply(self) -> list[Path]:
        """Write the edits, and return the files changed."""
        for path, edits in self.edits.items():
            lines = path.read_text().splitlines()
            # Last first, so earlier lines don't move, and inserts at the same line keep their order
            ordered = sorted(
                enumerate(edits), key=lambda item: (item[1].start, item[0])
            )
            for _, edit in reversed(ordered):
                lines[edit.start : edit.end] = edit.text
            path.write_text("\n".join(lines) + "\n")
        return sorted(self.edits)


def scaffold(stubs: Path, audit: AuditResult, mock: Any) -> Scaffold:
    """Plan the edits that scaffold the mock for an audit of ``mock`` against the stubs at ``stubs``."""
    plan = Scaffold()
    files = _Files(plan)
    package = stubs.name.removesuffix("-stubs")

    for klass in audit.classes:
        if klass.name in HAND_WRITTEN:
            plan.skipped.append(f"{klass.name}: {HAND_WRITTEN[klass.name]}")
            continue
        todo = [m for m in klass.members if m.status in (Status.EMPTY, Status.MISSING)]
        if klass.runtime is None:
            plan.skipped.append(f"{klass.name}: the mock doesn't have this class yet")
            continue
        module, _, qualname = klass.name.partition(".")
        stub = _StubFile(_stub_path(stubs, package, module))
        for member in todo:
            if member.status is Status.EMPTY:
                _decorate(
                    plan,
                    files,
                    f"{klass.name}.{member.name}",
                    lookup(klass.runtime, member.name),
                )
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
            plan.skipped.append(f"{result.name}: the mock doesn't have this module yet")
            continue
        if result.name != package:
            plan.skipped.append(f"{result.name}: submodules aren't scaffolded yet")
            continue
        stub = _StubFile(_stub_path(stubs, package, result.name))
        for member in result.members:
            if member.status is Status.EMPTY:
                _decorate(
                    plan,
                    files,
                    f"{result.name}.{member.name}",
                    lookup(mock, member.name),
                )
            elif member.status is not Status.MISSING or member.kind in (
                Kind.CLASS,
                Kind.MODULE,
            ):
                continue  # Missing classes and modules are listed on their own
            elif member.kind is Kind.METHOD:
                nodes = stub.module_member(member.name)
                files.append_to_class(type(mock), stub, nodes, member, add_self=True)
                plan.added.append(f"{result.name}.{member.name}")
            else:
                plan.skipped.append(
                    f"{result.name}.{member.name}: module attributes aren't scaffolded yet"
                )

    files.add_imports()
    return plan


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
        body = self.tree.body
        for part in qualname.split("."):
            body = next(
                n for n in body if isinstance(n, ast.ClassDef) and n.name == part
            ).body
        return _named(body, name)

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
    """The statements that declare ``name``: a function, a property's getter and setter, or an attribute."""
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


class _Files:
    """The edits per file, and the names each file must import for them."""

    def __init__(self, plan: Scaffold):
        self.plan = plan
        self.needed: dict[Path, dict[str | None, set[str]]] = defaultdict(
            lambda: defaultdict(set)
        )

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
        args = node.args
        if add_self:
            # A module function becomes a method of the mock module's class
            args = copy.copy(args)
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
        returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
        prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"

        self._import_names(path, stub, [args, node.returns])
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
        self._import_names(path, stub, [node.annotation])
        self.need(path, DECORATORS, NOT_IMPLEMENTED)
        return [
            f"{indent}@property",
            f"{indent}@{NOT_IMPLEMENTED}",
            f"{indent}def {node.target.id}(self) -> {ast.unparse(node.annotation)}:",
            *stub.docstring(docstring, indent + "    "),
        ]

    def _import_names(
        self, path: Path, stub: _StubFile, nodes: list[ast.AST | None]
    ) -> None:
        """Import the names a signature uses that ``path`` doesn't define, the way the stub imports them."""
        bound = _bound_names(ast.parse(path.read_text()))
        for node in nodes:
            if node is None:
                continue
            for name in sorted(
                {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
            ):
                if name in bound or hasattr(builtins, name):
                    continue
                if name not in stub.imports:
                    raise ScaffoldError(
                        f"can't import {name} into {path}: the stubs don't import it, so add it to {path} by hand"
                    )
                module, imported = stub.imports[name]
                self.need(path, module, imported)

    def add_imports(self) -> None:
        """Add the imports the edits need, merged into the file's existing ``from module import ...`` statements."""
        for path, modules in self.needed.items():
            tree = ast.parse(path.read_text())
            bound = _bound_names(tree)
            imports = [
                node
                for node in tree.body
                if isinstance(node, ast.Import | ast.ImportFrom)
            ]
            new_lines = []
            for module, names in sorted(
                modules.items(), key=lambda item: item[0] or ""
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
                self.edit(path, Edit(line, line, new_lines))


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
