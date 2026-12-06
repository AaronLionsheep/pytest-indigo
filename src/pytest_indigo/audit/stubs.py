"""Read the Indigo stubs with ``ast`` into modules, classes and their members."""

import ast
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from .signatures import Param, stub_params


class Kind(StrEnum):
    """What a stub member is."""

    METHOD = "method"
    PROPERTY = "property"
    ATTRIBUTE = "attribute"
    CLASS = "class"
    MODULE = "module"


@dataclass(frozen=True)
class StubMember:
    name: str
    kind: Kind
    annotation: str | None = None
    """The annotation of an attribute, as written in the stub."""
    params: tuple[Param, ...] | None = None
    """A method's parameters, ``self`` included."""


@dataclass
class StubClass:
    module: str
    """The module that declares the class, for example ``indigo``."""
    qualname: str
    """The class's name within its module, for example ``PluginBase.StopThread``."""
    bases: list[str]
    members: dict[str, StubMember] = field(default_factory=dict)

    @property
    def name(self) -> str:
        """The full name, for example ``indigo.PluginBase.StopThread``."""
        return f"{self.module}.{self.qualname}"


@dataclass
class StubModule:
    name: str
    members: dict[str, StubMember] = field(default_factory=dict)
    classes: dict[str, StubClass] = field(default_factory=dict)
    """Every class in the module, nested classes included, keyed by qualname."""


def is_public(name: str) -> bool:
    """Private names (``_name``) are left out of the audit; dunders such as ``__len__`` are kept."""
    return not name.startswith("_") or (name.startswith("__") and name.endswith("__"))


def read_stubs(path: Path) -> list[StubModule]:
    """
    Read a stubs package, such as ``indigo-stubs``.

    ``__init__.pyi`` becomes the package's module (``indigo``), and every other ``.pyi`` file a submodule of it
    (``indigo.utils``).
    """
    package = path.name.removesuffix("-stubs")
    files = sorted(
        path.glob("*.pyi"), key=lambda file: (file.stem != "__init__", file.stem)
    )

    modules = []
    for file in files:
        name = package if file.stem == "__init__" else f"{package}.{file.stem}"
        modules.append(read_module(name, ast.parse(file.read_text())))

    return modules


def read_module(name: str, tree: ast.Module) -> StubModule:
    module = StubModule(name)

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            _read_class(module, node, prefix="")
            if is_public(node.name):
                module.members[node.name] = StubMember(node.name, Kind.CLASS)
        elif (
            isinstance(node, ast.ImportFrom) and node.level == 1 and node.module is None
        ):
            # from . import utils
            for alias in node.names:
                member_name = alias.asname or alias.name
                module.members[member_name] = StubMember(member_name, Kind.MODULE)
        else:
            _add_member(module.members, node)

    return module


def _read_class(module: StubModule, node: ast.ClassDef, prefix: str) -> None:
    qualname = f"{prefix}{node.name}"
    stub_class = StubClass(
        module.name, qualname, [ast.unparse(base) for base in node.bases]
    )
    module.classes[qualname] = stub_class

    for child in node.body:
        if isinstance(child, ast.ClassDef):
            _read_class(module, child, prefix=f"{qualname}.")
            if is_public(child.name):
                stub_class.members[child.name] = StubMember(child.name, Kind.CLASS)
        else:
            _add_member(stub_class.members, child)


def _add_member(members: dict[str, StubMember], node: ast.stmt) -> None:
    """Add a function or attribute statement to ``members``. Other statements are ignored."""
    member = _member(node)
    if member is not None and is_public(member.name) and member.name not in members:
        # The first declaration wins, so a property's setter and @overload variants are only counted once
        members[member.name] = member


def _member(node: ast.stmt) -> StubMember | None:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        decorators = [ast.unparse(decorator) for decorator in node.decorator_list]
        if "property" in decorators or any(
            d.endswith((".setter", ".deleter")) for d in decorators
        ):
            return StubMember(node.name, Kind.PROPERTY)
        return StubMember(node.name, Kind.METHOD, params=stub_params(node))

    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return StubMember(node.target.id, Kind.ATTRIBUTE, _annotation(node.annotation))

    if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
        return StubMember(node.targets[0].id, Kind.ATTRIBUTE)

    return None


def _annotation(node: ast.expr) -> str:
    """The annotation as text. A string annotation (``"Device"``) is unquoted."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return ast.unparse(node)
