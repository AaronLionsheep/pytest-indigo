"""Resolve the stubs against a live mock and give every member a status."""

import ast
import inspect
import textwrap
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any

from pytest_indigo.api_versions import ApiVersion
from pytest_indigo.decorators import MIN_API_ATTRIBUTE, STATUS_ATTRIBUTE

from .signatures import Param, compare, runtime_params
from .stubs import Kind, StubClass, StubMember, StubModule


class Status(StrEnum):
    MISSING = "missing"
    """Not present on the mock, or only inherited from outside its package, such as from ``json.JSONEncoder``."""
    EMPTY = "empty"
    """Present, but the body is only a docstring, ``...`` or ``pass``, so it returns ``None`` silently."""
    NOT_IMPLEMENTED = "not_implemented"
    """Decorated with ``@not_implemented``: raises when used."""
    PARTIAL = "partial"
    """Decorated with ``@partially_implemented``: warns when used."""
    IMPLEMENTED = "implemented"
    NOT_IN_INDIGO = "not_in_indigo"
    """Declared by the stubs, but Indigo doesn't define it either, so the mock leaves it out. See ``NOT_IN_INDIGO``."""


NOT_IN_INDIGO = {
    **dict.fromkeys(
        ["indigo.PluginBase.startup", "indigo.PluginBase.shutdown"],
        "Indigo's `PluginBase` doesn't define it: Indigo calls it only when the plugin does.",
    ),
    "indigo.PluginBase.runConcurrentThread": (
        "Indigo's `PluginBase` doesn't define it: Indigo starts the thread only when the plugin defines it."
    ),
    "indigo.PluginBase.__getattr__": (
        "Only in the stubs, so type checkers accept attributes a plugin sets. Indigo's `PluginBase` doesn't define it."
    ),
    **dict.fromkeys(
        ["indigo.PluginBase.update", "indigo.PluginBase.executeAction"],
        "Indigo's `PluginBase` doesn't define it.",
    ),
    **{
        f"indigo.PluginBase.{name}Trigger{suffix}": (
            f"Indigo's `PluginBase` calls it `{name}Event{suffix}`, for the plugin's Events.xml."
        )
        for name, suffix in [
            ("get", "ConfigUiValues"),
            ("validate", "ConfigUi"),
            ("closed", "ConfigUi"),
        ]
    },
    **dict.fromkeys(
        [
            f"indigo.PluginBase.{name}"
            for name in [
                "insteonCmdIncoming",
                "insteonCmdOutgoing",
                "x10CmdIncoming",
                "x10CmdOutgoing",
                "broadcastReceived",
                "logBroadcast",
            ]
        ],
        "Indigo's `PluginBase` doesn't define it: a plugin that subscribes defines it.",
    ),
    **dict.fromkeys(
        [
            "indigo.PluginBase.validateMenuActionConfigUi",
            "indigo.PluginBase.closedMenuActionConfigUi",
        ],
        "Indigo's `PluginBase` doesn't define it: Indigo calls it only when the plugin does.",
    ),
    **dict.fromkeys(
        [
            "indigo.PluginBase.getDeviceGroupList",
            "indigo.PluginBase.getDeviceList",
            "indigo.PluginBase.menuChanged",
        ],
        "A name plugins give their own callbacks in their XML. Indigo's `PluginBase` doesn't define it.",
    ),
}
"""
Stub members, by full name, that Indigo's own classes don't define, with the reason. While the mock leaves one out
too, the audit reports it as not in Indigo instead of missing.
"""


NOT_ENFORCEABLE = {
    "indigo.kDimmerRelayAction": "An enum class: a decorator can't gate its use.",
    "indigo.kStateImageSel.NoImage": "An enum value: a decorator can't gate reading it.",
}
"""
Members of the version map, by full name, that the mock can't gate, with the reason. The check doesn't fail on them
while the map lists them, and the report says they aren't enforced.
"""


@dataclass(frozen=True)
class Gate:
    """The api version that added a member or one of its parameters, in the version map and in the mock."""

    param: str | None
    """The parameter's name, or ``None`` for the member itself."""
    added: str | None
    """The version in the version map, or ``None`` when the mock gates something the map doesn't list."""
    enforced: str | None
    """The version the mock enforces, or ``None`` when the mock doesn't gate it."""
    reason: str | None = None
    """Why the mock can't enforce it, when it can't."""


@dataclass(frozen=True)
class MemberResult:
    name: str
    kind: Kind
    status: Status
    annotation: str | None = None
    """The stub's annotation of an attribute, for example ``DeviceList``."""
    drift: tuple[str, ...] = ()
    """How a method's parameters differ from the stub's. Empty when they match, or when it can't be compared."""
    reason: str | None = None
    """Why a member is not in Indigo."""
    gates: tuple[Gate, ...] = ()
    """The member's and its parameters' api versions, in the version map and in the mock. Empty when neither has any."""


@dataclass
class ModuleResult:
    name: str
    present: bool
    members: list[MemberResult]


@dataclass
class ClassResult:
    name: str
    """The stub's full name, for example ``indigo.Device``."""
    runtime: type | None
    """The mock's class, or ``None`` when the mock doesn't have one."""
    via: str | None
    """How the runtime class was found, for example ``indigo.devices``."""
    members: list[MemberResult]
    bases: list[str] = field(default_factory=list)
    """The full names of the stub's base classes that are stub classes too, for example ``indigo.Device``."""


@dataclass
class AuditResult:
    modules: list[ModuleResult]
    classes: list[ClassResult]
    unknown_versions: list[str] = field(default_factory=list)
    """Keys of the version map that name no member or parameter of the stubs."""

    def members(self) -> list[MemberResult]:
        """Every member of every module and class."""
        return [
            member
            for result in [*self.modules, *self.classes]
            for member in result.members
        ]


_MISSING = object()


def lookup(target: Any, name: str) -> Any:
    """
    Find ``name`` on ``target`` without running descriptors such as properties.

    Looks in an instance's ``__dict__`` first, then through the class's MRO. Members that only ``object`` provides,
    such as its default ``__str__``, don't count. Returns ``_MISSING`` when nothing is found.
    """
    if isinstance(target, type):
        mro = target.__mro__
    else:
        if name in vars(target):
            return vars(target)[name]
        mro = type(target).__mro__

    for klass in mro:
        if klass is not object and name in vars(klass):
            return vars(klass)[name]

    return _MISSING


def classify(value: Any) -> Status:
    """The status of a member found on the mock."""
    if value is _MISSING:
        return Status.MISSING

    if isinstance(value, property):
        return classify_function(value.fget)
    if isinstance(value, staticmethod | classmethod):
        return classify_function(value.__func__)
    if inspect.isfunction(value):
        return classify_function(value)

    # A class, a value, or a member implemented in C (a dict method, for example)
    return Status.IMPLEMENTED


def classify_function(function: Any) -> Status:
    if function is None:
        return Status.EMPTY

    # functools.wraps copies __dict__, so the status survives further decorators such as @min_api_version
    if status := getattr(function, STATUS_ATTRIBUTE, None):
        return Status(status)

    return Status.EMPTY if is_empty(inspect.unwrap(function)) else Status.IMPLEMENTED


def is_empty(function: Any) -> bool:
    """
    True when the function's body is only a docstring, ``...`` or ``pass``.

    The source is found by parsing the function's file and matching the definition's first line, which avoids
    re-indenting the source of a method. Functions without a source file count as implemented.
    """
    code = getattr(function, "__code__", None)
    if code is None:
        return False

    node = _function_node(code.co_filename, code.co_firstlineno)
    if node is None:
        return False

    body = node.body
    if _is_docstring(body[0]):
        body = body[1:]

    return all(_is_placeholder(statement) for statement in body)


def _function_node(
    filename: str, first_line: int
) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in ast.walk(_parse(filename)):
        # A decorated function's code starts at its first decorator
        if (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
            and min(
                [node.lineno, *(decorator.lineno for decorator in node.decorator_list)]
            )
            == first_line
        ):
            return node

    return None


@cache
def _parse(filename: str) -> ast.Module:
    try:
        return ast.parse(Path(filename).read_text())
    except OSError:
        # Defined outside a file, for example with exec()
        return ast.Module(body=[], type_ignores=[])


def _is_docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _is_placeholder(statement: ast.stmt) -> bool:
    if isinstance(statement, ast.Pass):
        return True
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and statement.value.value is ...
    )


def audit(
    stub_modules: list[StubModule],
    mock: Any,
    versions: dict[str, ApiVersion] | None = None,
) -> AuditResult:
    """Resolve the stubs against ``mock``, an ``IndigoMock``, with the api versions of the map ``versions``."""
    versions = versions or {}
    claimed: set[str] = set()
    targets = {
        module.name: _module_target(module.name, stub_modules[0].name, mock)
        for module in stub_modules
    }
    anchors = _Anchors(stub_modules, targets)

    modules = [
        ModuleResult(
            module.name,
            present=targets[module.name] is not _MISSING,
            members=_members(
                module.members.values(),
                targets[module.name],
                module.name,
                versions,
                claimed,
            ),
        )
        for module in stub_modules
    ]

    classes = []
    for module in stub_modules:
        for stub_class in module.classes.values():
            runtime, via = anchors.found.get(stub_class.name, (None, None))
            target = _MISSING if runtime is None else runtime
            classes.append(
                ClassResult(
                    stub_class.name,
                    runtime,
                    via,
                    _members(
                        stub_class.members.values(),
                        target,
                        stub_class.name,
                        versions,
                        claimed,
                    ),
                    bases=[
                        f"{module.name}.{base}"
                        for base in stub_class.bases
                        if base in module.classes
                    ],
                )
            )

    return AuditResult(modules, classes, sorted(set(versions) - claimed))


def _module_target(name: str, package: str, mock: Any) -> Any:
    """The mock itself for the package (``indigo``), or its attribute for a submodule (``indigo.utils``)."""
    if name == package:
        return mock
    return lookup(mock, name.removeprefix(f"{package}."))


def _members(
    members,
    target: Any,
    owner: str,
    versions: dict[str, ApiVersion],
    claimed: set[str],
) -> list[MemberResult]:
    results = []
    for member in members:
        drift: tuple[str, ...] = ()
        reason = None
        enforced: dict = {"function": None, "params": {}}
        if target is _MISSING:
            status = Status.MISSING
        elif (
            isinstance(target, type)
            and member.kind is Kind.ATTRIBUTE
            and _is_instance_attribute(target, member.name)
        ):
            # Only set on instances
            status = Status.IMPLEMENTED
        elif _inherited_from_outside(target, member.name):
            # Indigo's class defines its own, which the mock doesn't have
            status = Status.MISSING
        else:
            value = lookup(target, member.name)
            status = classify(value)
            drift = _drift(member.params, value)
            enforced = _enforced(value)
        if status is Status.MISSING and f"{owner}.{member.name}" in NOT_IN_INDIGO:
            status = Status.NOT_IN_INDIGO
            reason = NOT_IN_INDIGO[f"{owner}.{member.name}"]
        gates = _gates(member, f"{owner}.{member.name}", versions, claimed, enforced)
        results.append(
            MemberResult(
                member.name,
                member.kind,
                status,
                member.annotation,
                drift,
                reason,
                gates,
            )
        )

    return results


def _enforced(value: Any) -> dict:
    """The versions the mock enforces for a member, as set by ``@min_api_version``, or none."""
    if isinstance(value, property):
        value = value.fget
    elif isinstance(value, staticmethod | classmethod):
        value = value.__func__

    # A subclass would otherwise get its base class's gate
    gates = (
        vars(value).get(MIN_API_ATTRIBUTE)
        if isinstance(value, type)
        else getattr(value, MIN_API_ATTRIBUTE, None)
    )
    return gates or {"function": None, "params": {}}


def _gates(
    member: StubMember,
    name: str,
    versions: dict[str, ApiVersion],
    claimed: set[str],
    enforced: dict,
) -> tuple[Gate, ...]:
    """
    The member's gates: its own, then one per parameter that the map or the mock gates.

    The map's keys for the member are its name, or its name and a parameter of the stub's method. They are added to
    ``claimed``, so the audit can report the keys that nothing claims.
    """
    gates = []

    def add(param: str | None, key: str, enforced_in: str | None) -> None:
        entry = versions.get(key)
        if entry is None and enforced_in is None:
            return
        claimed.add(key)
        gates.append(
            Gate(
                param,
                entry and entry.added,
                enforced_in,
                NOT_ENFORCEABLE.get(key) if entry and not enforced_in else None,
            )
        )

    add(None, name, enforced["function"])
    stub_params = {param.name for param in member.params or ()}
    for param in sorted(stub_params | set(enforced["params"])):
        add(param, f"{name}.{param}", enforced["params"].get(param))

    return tuple(gates)


def _inherited_from_outside(target: Any, name: str) -> bool:
    """
    True when ``target`` only gets ``name`` from a base class outside its own top-level package, such as
    ``json.JSONEncoder.default`` or ``Exception.__init__``.

    The stubs declare the member on Indigo's class, so Indigo's class defines its own, which behaves differently from
    the base class's. To count a base class's member as implemented, a mock class names it in its own body, for
    example ``keys = dict.keys``.
    """
    if isinstance(target, type):
        klass = target
    elif name in vars(target):
        return False
    else:
        klass = type(target)

    for base in klass.__mro__:
        if base is not object and name in vars(base):
            return _package(base) != _package(klass)
    return False


def _package(klass: type) -> str:
    return klass.__module__.partition(".")[0]


def _drift(stub: tuple[Param, ...] | None, value: Any) -> tuple[str, ...]:
    """How a method on the mock differs from the stub's signature. Properties and values aren't compared."""
    if isinstance(value, staticmethod | classmethod):
        value = value.__func__
    if stub is None or not callable(value) or isinstance(value, type):
        return ()
    runtime = runtime_params(value)
    return () if runtime is None else tuple(compare(stub, runtime))


def _is_instance_attribute(klass: type, name: str) -> bool:
    """
    True when one of the methods of ``klass`` or a base sets ``self.name``.

    An annotation alone doesn't count: ``Lock: str`` in a class body declares an attribute without giving it a value.
    """
    bases = [base for base in klass.__mro__ if base is not object]
    return any(name in _assigned_to_self(base) for base in bases)


@cache
def _assigned_to_self(klass: type) -> frozenset[str]:
    """The attributes a class's own methods assign to ``self``, such as ``self.logger = ...`` in ``__init__``."""
    try:
        tree = ast.parse(textwrap.dedent(inspect.getsource(klass)))
    except (OSError, TypeError):
        # A builtin, or a class defined outside a file
        return frozenset()

    return frozenset(
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.ctx, ast.Store)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    )


class _Anchors:
    """
    Finds the mock's class for each stub class. In order:

    1. The class is exported by the mock's module, for example ``indigo.Device``.
    2. It is the type of an attribute whose stub annotation names it, for example ``devices: DeviceList``.
    3. A class of the same name is a base or a subclass of a class already found, for example ``BaseElem`` behind
       ``Device``, or ``Folder``, which the mock doesn't export, below ``BaseElem``.
    4. It is nested in a class already found, for example ``PluginBase.StopThread``.
    5. A stub subclass of it was found: its members are looked up on that subclass.
    """

    def __init__(self, stub_modules: list[StubModule], targets: dict[str, Any]):
        self.classes = {
            stub_class.name: stub_class
            for module in stub_modules
            for stub_class in module.classes.values()
        }
        self.found: dict[str, tuple[type, str]] = {}

        for module in stub_modules:
            target = targets[module.name]
            if target is _MISSING:
                continue
            self._from_exports(module, target)
            self._from_attributes(
                module.name, module.members.values(), target, via=module.name
            )

        while self._from_hierarchy() | self._from_nesting():
            pass
        self._from_subclasses()

    def _add(self, name: str, runtime: Any, via: str) -> bool:
        if name in self.found or not isinstance(runtime, type):
            return False
        self.found[name] = (runtime, via)
        return True

    def _from_exports(self, module: StubModule, target: Any) -> None:
        for qualname in module.classes:
            if "." not in qualname:
                self._add(
                    f"{module.name}.{qualname}",
                    lookup(target, qualname),
                    f"{module.name}.{qualname}",
                )

    def _from_attributes(self, module: str, members, instance: Any, via: str) -> None:
        """Follow annotated attributes that hold plain values, without running properties."""
        for member in members:
            stub_name = f"{module}.{member.annotation}"
            if member.kind is not Kind.ATTRIBUTE or stub_name not in self.classes:
                continue

            value = lookup(instance, member.name)
            if value is _MISSING or hasattr(type(value), "__get__"):
                continue

            if self._add(stub_name, type(value), f"{via}.{member.name}"):
                self._from_attributes(
                    module,
                    self._members_with_bases(self.classes[stub_name]),
                    value,
                    f"{via}.{member.name}",
                )

    def _members_with_bases(self, stub_class: StubClass) -> list[StubMember]:
        """The stub class's members, then those it inherits from other stub classes."""
        members = list(stub_class.members.values())
        for base in stub_class.bases:
            parent = self.classes.get(f"{stub_class.module}.{base}")
            if parent is not None:
                members += self._members_with_bases(parent)
        return members

    def _from_hierarchy(self) -> bool:
        changed = False
        for name, (runtime, _) in list(self.found.items()):
            module = self.classes[name].module
            related = [(base, f"base of {name}") for base in runtime.__mro__[1:]]
            related += [
                (sub, f"subclass of {name}") for sub in _all_subclasses(runtime)
            ]
            for klass, via in related:
                stub_name = f"{module}.{klass.__name__}"
                if stub_name in self.classes:
                    changed |= self._add(stub_name, klass, via)
        return changed

    def _from_nesting(self) -> bool:
        changed = False
        for name, stub_class in self.classes.items():
            parent = name.rpartition(".")[0]
            if "." in stub_class.qualname and parent in self.found:
                nested = lookup(
                    self.found[parent][0], stub_class.qualname.rpartition(".")[2]
                )
                changed |= self._add(name, nested, f"nested in {parent}")
        return changed

    def _from_subclasses(self) -> None:
        for name, stub_class in self.classes.items():
            if name in self.found:
                continue
            for subclass in self._stub_subclasses(stub_class):
                if subclass.name in self.found:
                    self._add(
                        name,
                        self.found[subclass.name][0],
                        f"stub subclass {subclass.name}",
                    )
                    break

    def _stub_subclasses(self, stub_class: StubClass) -> list[StubClass]:
        """Every stub class that inherits from ``stub_class``, directly or not, in stub order."""
        result: list[StubClass] = []
        for candidate in self.classes.values():
            if candidate.module == stub_class.module and self._inherits(
                candidate, stub_class.qualname
            ):
                result.append(candidate)
        return result

    def _inherits(self, stub_class: StubClass, base: str) -> bool:
        for name in stub_class.bases:
            parent = self.classes.get(f"{stub_class.module}.{name}")
            if name == base or (parent is not None and self._inherits(parent, base)):
                return True
        return False


def _all_subclasses(klass: type) -> list[type]:
    result = []
    for subclass in klass.__subclasses__():
        result += [subclass, *_all_subclasses(subclass)]
    return result
