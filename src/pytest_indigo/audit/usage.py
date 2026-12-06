"""
Find which Indigo APIs a plugin uses, so the unimplemented ones can be ranked by use.

A plugin's source is read with ``ast``. Uses are found in five ways:

1. ``indigo.*`` attribute chains, followed through the stubs: ``indigo.devices.folders.create`` is ``create`` on
   ``FolderCmds``, because ``devices`` is a ``DeviceList`` and its ``folders`` a ``FolderCmds``.
2. The plugin's own ``PluginBase`` members: ``self.X`` in a ``PluginBase`` subclass, and ``indigo.activePlugin.X``.
   Names the plugin defines itself are skipped.
3. Attributes of the action that Indigo passes to a ``PluginBase`` callback such as ``actionControlDevice``, whatever
   its parameter is called: ``action.deviceAction`` is ``deviceAction`` on ``DeviceAction``.
4. Attributes of variables named like Indigo objects, for example ``device.updateStateOnServer``. A variable's name is
   only a guess at its type, so these uses are never reported as missing from the stubs.
5. Keyword arguments of hand-made fakes in tests, for example ``MagicMock(deviceAction=...)``.

Names from 1 to 3 that the stubs don't declare are listed separately: they are gaps to report to the Indigo team.
"""

import ast
import fnmatch
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from .resolve import AuditResult, Status
from .stubs import Kind, StubClass, StubModule

DEFAULT_EXCLUDES = (
    "*/__pycache__/*",
    "*/.claude/worktrees/*",
    "*/.venv/*",
    "*/site-packages/*",
)
"""Paths skipped when scanning, relative to the scanned folder. Worktree copies would count every use many times."""

FAKES = (
    "Mock",
    "MagicMock",
    "NonCallableMagicMock",
    "NonCallableMock",
    "SimpleNamespace",
    "create_autospec",
)
"""Calls whose keyword arguments describe a fake object."""

MOCK_ARGUMENTS = {
    "spec",
    "spec_set",
    "name",
    "side_effect",
    "return_value",
    "wraps",
    "autospec",
    "unsafe",
    "instance",
}
"""Keyword arguments of the fakes that configure the fake itself."""

ACTION = "BaseAction"

ACTION_CALLBACKS = {
    "actionControlDevice": "DeviceAction",
    "actionControlDimmerRelay": "DeviceAction",
    "actionControlSensor": "SensorAction",
    "actionControlSpeedControl": "SpeedControlAction",
    "actionControlSprinkler": "SprinklerAction",
    "actionControlThermostat": "ThermostatAction",
    "actionControlUniversal": "UniversalAction",
}
"""
``PluginBase`` callbacks, and the stub class of the action Indigo passes as their first parameter after ``self``. The
stubs don't declare the callbacks, so they're listed here.
"""

OBJECT_NAMES = (
    (re.compile(r"(?i)(^|_)dev(ice)?$"), "Device"),
    (re.compile(r"(?i)action$"), ACTION),
    (re.compile(r"(?i)(^|_)trigger$"), "Trigger"),
    (re.compile(r"(?i)(^|_)var(iable)?$"), "Variable"),
)
"""Variable names that suggest an Indigo object, and the stub class whose family their attributes are looked up in."""


class Source(StrEnum):
    CHAIN = "indigo.*"
    PLUGIN = "plugin"
    CALLBACK = "callback"
    NAME = "variable name"
    FAKE = "test fake"


@dataclass(frozen=True)
class Api:
    scope: str
    """The stub class that declares the member, for example ``indigo.DeviceCmds``, or the module."""
    name: str


@dataclass
class ApiUse:
    api: Api
    status: Status
    kind: Kind
    uses: Counter = field(default_factory=Counter)
    """Uses per plugin."""
    shown_as: Counter = field(default_factory=Counter)
    """How the plugins wrote it, for example ``indigo.dimmer.turnOn``."""
    sources: set[Source] = field(default_factory=set)

    @property
    def display(self) -> str:
        return self.shown_as.most_common(1)[0][0]


@dataclass
class UsageResult:
    plugins: dict[str, int]
    """Files scanned per plugin."""
    apis: dict[Api, ApiUse]
    not_in_stubs: dict[str, Counter]
    """Names used but not declared in the stubs, with their uses per plugin."""
    probably_not_in_stubs: dict[str, Counter] = field(default_factory=dict)
    """
    Likely Indigo names the stubs don't declare: attributes of action variables, and fake keywords set to ``indigo``
    values.
    """
    unreadable: list[str] = field(default_factory=list)
    """Files that couldn't be parsed."""

    def ranked(self) -> list[ApiUse]:
        """APIs that aren't implemented, used by most plugins first, then by most uses."""
        unimplemented = [
            use for use in self.apis.values() if use.status is not Status.IMPLEMENTED
        ]
        return sorted(
            unimplemented,
            key=lambda use: (-len(use.uses), -sum(use.uses.values()), use.display),
        )

    def ranked_not_in_stubs(self) -> list[tuple[str, Counter]]:
        return _ranked(self.not_in_stubs)

    def ranked_probably_not_in_stubs(self) -> list[tuple[str, Counter]]:
        return _ranked(self.probably_not_in_stubs)


def _ranked(names: dict[str, Counter]) -> list[tuple[str, Counter]]:
    """Names used by the most plugins first, then by the most uses."""
    return sorted(
        names.items(),
        key=lambda item: (-len(item[1]), -sum(item[1].values()), item[0]),
    )


def python_files(root: Path, excludes: Iterable[str] = DEFAULT_EXCLUDES) -> list[Path]:
    """The ``.py`` files under ``root``, without the excluded paths."""
    files = []
    for file in sorted(root.rglob("*.py")):
        relative = "/" + file.relative_to(root).as_posix()
        if not any(fnmatch.fnmatch(relative, pattern) for pattern in excludes):
            files.append(file)
    return files


def scan(
    paths: list[Path],
    stub_modules: list[StubModule],
    audit: AuditResult,
    excludes: Iterable[str] = DEFAULT_EXCLUDES,
) -> UsageResult:
    """Scan each plugin folder in ``paths``. A plugin is named after its folder."""
    stubs = _Stubs(stub_modules, audit)
    result = UsageResult(plugins={}, apis={}, not_in_stubs={})

    for path in paths:
        plugin = path.resolve().name
        trees = []
        for file in python_files(path, excludes):
            try:
                trees.append(ast.parse(file.read_text(), str(file)))
            except (SyntaxError, UnicodeDecodeError):
                result.unreadable.append(str(file))
        result.plugins[plugin] = len(trees)

        own_names = set().union(*(_defined_names(tree) for tree in trees))
        for tree in trees:
            _Scanner(stubs, result, plugin, own_names).visit(tree)

    return result


class _Stubs:
    """Looks up stub members, through the stub's base classes, and their statuses from the audit."""

    def __init__(self, stub_modules: list[StubModule], audit: AuditResult):
        self.package = stub_modules[0]
        self.classes: dict[str, StubClass] = {
            c.name: c for m in stub_modules for c in m.classes.values()
        }
        self.statuses: dict[Api, tuple[Status, Kind]] = {}
        for module in audit.modules:
            for member in module.members:
                self.statuses[Api(module.name, member.name)] = (
                    member.status,
                    member.kind,
                )
        for klass in audit.classes:
            for member in klass.members:
                self.statuses[Api(klass.name, member.name)] = (
                    member.status,
                    member.kind,
                )

    def module_member(self, name: str) -> tuple[Api, str | None] | None:
        """A member of the ``indigo`` module, and the stub class its value is, if any."""
        member = self.package.members.get(name)
        if member is None:
            return None
        if member.kind is Kind.CLASS:
            return Api(self.package.name, name), f"{self.package.name}.{name}"
        return Api(self.package.name, name), self._class_of(member.annotation)

    def class_member(self, klass: str, name: str) -> tuple[Api, str | None] | None:
        """A member of a stub class, looked up through its stub bases, and the stub class its value is, if any."""
        stub_class = self.classes.get(klass)
        if stub_class is None:
            return None
        member = stub_class.members.get(name)
        if member is not None:
            nested = (
                f"{klass}.{name}"
                if member.kind is Kind.CLASS
                else self._class_of(member.annotation)
            )
            return Api(klass, name), nested
        for base in stub_class.bases:
            found = self.class_member(f"{stub_class.module}.{base}", name)
            if found is not None:
                return found
        return None

    def family(self, root: str) -> list[str]:
        """``root`` and every stub class that inherits from it, subclasses first."""
        root_name = f"{self.package.name}.{root}"
        members = [
            name
            for name in self.classes
            if name != root_name and self._inherits(name, root_name)
        ]
        return [*reversed(members), root_name]

    def status(self, api: Api) -> tuple[Status, Kind]:
        return self.statuses.get(api, (Status.MISSING, Kind.METHOD))

    def _class_of(self, annotation: str | None) -> str | None:
        name = f"{self.package.name}.{annotation}"
        return name if annotation and name in self.classes else None

    def _inherits(self, name: str, base: str) -> bool:
        stub_class = self.classes[name]
        for parent in stub_class.bases:
            full = f"{stub_class.module}.{parent}"
            if full == base or (full in self.classes and self._inherits(full, base)):
                return True
        return False


class _Scanner(ast.NodeVisitor):
    def __init__(
        self, stubs: _Stubs, result: UsageResult, plugin: str, own_names: set[str]
    ):
        self.stubs = stubs
        self.result = result
        self.plugin = plugin
        self.own_names = own_names
        self.in_plugin_class = False
        self.actions: dict[str, str] = {}
        """Parameters of the enclosing functions that hold an Indigo action, and the action's stub class."""

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        outer = self.in_plugin_class
        self.in_plugin_class = any(
            ast.unparse(base).endswith("PluginBase") for base in node.bases
        )
        # Skip the bases: subclassing indigo.PluginBase isn't a use of the API
        for child in [*node.decorator_list, *node.keywords, *node.body]:
            self.visit(child)
        self.in_plugin_class = outer

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        outer = self.actions
        params = [*node.args.posonlyargs, *node.args.args]
        # A parameter hides an outer function's action of the same name
        self.actions = {
            name: klass
            for name, klass in outer.items()
            if name
            not in {arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg)}
        }
        if self.in_plugin_class and node.name in ACTION_CALLBACKS and len(params) > 1:
            self.actions[params[1].arg] = (
                f"{self.stubs.package.name}.{ACTION_CALLBACKS[node.name]}"
            )
        self.generic_visit(node)
        self.actions = outer

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Attribute(self, node: ast.Attribute) -> None:
        chain = _chain(node)
        if chain and chain[0] == self.stubs.package.name:
            self._chain(chain)
            return  # The chain's inner attributes are part of it
        if isinstance(node.value, ast.Name) and node.value.id in self.actions:
            self._action_member(self.actions[node.value.id], node.value.id, node.attr)
        elif isinstance(node.value, ast.Name) and node.value.id == "self":
            if self.in_plugin_class:
                self._plugin_member(node.attr, f"self.{node.attr}")
        else:
            self._by_variable_name(node)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if _call_name(node) in FAKES:
            for keyword in node.keywords:
                if keyword.arg and keyword.arg not in MOCK_ARGUMENTS:
                    self._fake(keyword)
        self.generic_visit(node)

    def _chain(self, chain: list[str]) -> None:
        """Follow ``indigo.a.b.c`` through the stubs, counting every step that resolves."""
        package = chain[0]
        if len(chain) > 2 and chain[1] == "activePlugin":
            self._count(
                Api(package, "activePlugin"), f"{package}.activePlugin", Source.CHAIN
            )
            self._plugin_member(chain[2], f"{package}.activePlugin.{chain[2]}")
            return

        found = self.stubs.module_member(chain[1])
        if found is None:
            self._not_in_stubs(".".join(chain[:2]))
            return
        api, klass = found
        self._count(api, ".".join(chain[:2]), Source.CHAIN)

        for index in range(2, len(chain)):
            written = ".".join(chain[: index + 1])
            if klass is None:
                return
            found = self.stubs.class_member(klass, chain[index])
            if found is None:
                self._not_in_stubs(written)
                return
            api, klass = found
            self._count(api, written, Source.CHAIN)

    def _plugin_member(self, name: str, written: str) -> None:
        """A ``PluginBase`` member. A name the stubs don't declare is the plugin's own if the plugin defines it."""
        found = self.stubs.class_member(f"{self.stubs.package.name}.PluginBase", name)
        if found is not None:
            self._count(found[0], written, Source.PLUGIN)
        elif name not in self.own_names:
            self._not_in_stubs(written)

    def _action_member(self, klass: str, receiver: str, name: str) -> None:
        """An attribute of the action passed to a callback, which is known to be a ``klass``."""
        found = self.stubs.class_member(klass, name)
        if found is not None:
            self._count(found[0], f"{receiver}.{name}", Source.CALLBACK)
        else:
            self._not_in_stubs(f"{klass}.{name}")

    def _by_variable_name(self, node: ast.Attribute) -> None:
        receiver = _last_name(node.value)
        if receiver is None:
            return
        for pattern, root in OBJECT_NAMES:
            if pattern.search(receiver):
                for klass in self.stubs.family(root):
                    found = self.stubs.class_member(klass, node.attr)
                    if found is not None:
                        self._count(found[0], f"{receiver}.{node.attr}", Source.NAME)
                        return
                if root == ACTION:
                    # Plugins wrap devices in their own objects, but not actions, so these are Indigo's
                    self._probably_not_in_stubs(f"action.{node.attr}")
                return

    def _fake(self, keyword: ast.keyword) -> None:
        name = keyword.arg
        for klass in self.stubs.classes:
            member = self.stubs.classes[klass].members.get(name)
            if member is not None and member.kind is not Kind.CLASS:
                self._count(Api(klass, name), f"{klass}.{name}", Source.FAKE)
                return
        if self._uses_indigo(keyword.value):
            self._probably_not_in_stubs(f"MagicMock({name}=...)")

    def _uses_indigo(self, node: ast.expr) -> bool:
        package = self.stubs.package.name
        return any(isinstance(n, ast.Name) and n.id == package for n in ast.walk(node))

    def _probably_not_in_stubs(self, written: str) -> None:
        self.result.probably_not_in_stubs.setdefault(written, Counter())[
            self.plugin
        ] += 1

    def _count(self, api: Api, written: str, source: Source) -> None:
        use = self.result.apis.get(api)
        if use is None:
            status, kind = self.stubs.status(api)
            use = self.result.apis[api] = ApiUse(api, status, kind)
        use.uses[self.plugin] += 1
        use.shown_as[written] += 1
        use.sources.add(source)

    def _not_in_stubs(self, written: str) -> None:
        self.result.not_in_stubs.setdefault(written, Counter())[self.plugin] += 1


def _chain(node: ast.Attribute) -> list[str] | None:
    """``a.b.c`` as ``["a", "b", "c"]``, or ``None`` when it doesn't start with a name."""
    parts = []
    current: ast.expr = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if not isinstance(current, ast.Name):
        return None
    parts.append(current.id)
    return list(reversed(parts))


def _last_name(node: ast.expr) -> str | None:
    """The last name in a receiver: ``device`` for ``device``, ``device`` for ``self.shelly.device``."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _call_name(node: ast.Call) -> str | None:
    return _last_name(node.func)


def _defined_names(tree: ast.Module) -> set[str]:
    """Names a plugin defines itself: functions and classes, class attributes, and ``self.X`` assignments."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            names.add(node.attr)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for statement in node.body:
                if isinstance(statement, ast.Assign):
                    names.update(
                        t.id for t in statement.targets if isinstance(t, ast.Name)
                    )
                elif isinstance(statement, ast.AnnAssign) and isinstance(
                    statement.target, ast.Name
                ):
                    names.add(statement.target.id)
    return names
