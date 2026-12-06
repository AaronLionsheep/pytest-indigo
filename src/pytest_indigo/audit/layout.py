"""
Arrange an audit result the way the Indigo Object Model (IOM) reference is organized.

Plugin authors know the API by how they reach it, for example ``indigo.devices`` and ``indigo.dimmer.*``, not by the
stub's class names (``DeviceList``, ``DimmerDeviceCmds``). So the report groups entries by topic and names each entry
by how a plugin uses it.

Every entry lists only the members its stub class declares. Inherited members are listed under the entry that declares
them, for example ``name`` under "Every element".
"""

from dataclasses import dataclass, field

from .resolve import AuditResult, ClassResult, Kind, MemberResult


@dataclass(frozen=True)
class Entry:
    title: str
    """How a plugin reaches it, for example ``indigo.dimmer.*``."""
    stub_class: str | None = None
    """The stub class's full name, for example ``indigo.DimmerDeviceCmds``."""
    note: str = ""
    members: tuple[str, ...] = ()
    """Module-level members to list here, by full name, for example ``indigo.debugger``."""
    module: str | None = None
    """A module whose members no other entry claims are listed here, for example ``indigo.utils``."""

    @property
    def named_after_class(self) -> bool:
        """True for ``indigo.Device``, false for an access path such as ``indigo.devices``."""
        return self.stub_class is not None and self.title in (
            self.stub_class,
            self.stub_class.rpartition(".")[2],
        )


@dataclass(frozen=True)
class Group:
    title: str
    entries: tuple[Entry, ...]
    note: str = ""


def _objects(*names: str, module: str = "indigo") -> tuple[Entry, ...]:
    """Entries for classes that plugins use by their class name, for example ``indigo.Device``."""
    return tuple(Entry(f"{module}.{name}", f"{module}.{name}") for name in names)


NO_ACCESS_PATH = "The stubs don't say how plugins reach these commands."

GROUPS: tuple[Group, ...] = (
    Group(
        "All elements",
        (
            Entry(
                "Every element",
                "indigo.BaseElem",
                "Members of every device, variable, trigger, schedule, action group, control page and folder.",
            ),
            Entry(
                "Every collection",
                "indigo._ElemCollection",
                "Members of `indigo.devices`, `indigo.variables`, `indigo.triggers`, `indigo.schedules`, "
                "`indigo.actionGroups` and `indigo.controlPages`.",
            ),
        ),
    ),
    Group(
        "Devices",
        (
            Entry("indigo.devices", "indigo.DeviceList"),
            Entry("indigo.device.*", "indigo.DeviceCmds"),
            Entry("indigo.relay.*", "indigo.RelayDeviceCmds"),
            Entry("indigo.dimmer.*", "indigo.DimmerDeviceCmds"),
            Entry("indigo.sensor.*", "indigo.SensorDeviceCmds"),
            Entry("indigo.speedcontrol.*", "indigo.SpeedControlDeviceCmds"),
            Entry("indigo.thermostat.*", "indigo.ThermostatDeviceCmds"),
            Entry("indigo.sprinkler.*", "indigo.SprinklerDeviceCmds"),
            Entry("indigo.iodevice.*", "indigo.MultiIODeviceCmds"),
            *_objects(
                "Device",
                "RelayDevice",
                "DimmerDevice",
                "SensorDevice",
                "SpeedControlDevice",
                "ThermostatDevice",
                "SprinklerDevice",
                "MultiIODevice",
            ),
        ),
    ),
    Group(
        "Variables",
        (
            Entry("indigo.variables", "indigo.VariableList"),
            Entry("indigo.variable.*", "indigo.VariableCmds"),
            *_objects("Variable"),
        ),
    ),
    Group(
        "Triggers",
        (
            Entry("indigo.triggers", "indigo.TriggerList"),
            Entry("indigo.trigger.*", "indigo.EventTriggerCmds"),
            Entry(
                "TriggerDevStateChangeCmds",
                "indigo.TriggerDevStateChangeCmds",
                NO_ACCESS_PATH,
            ),
            Entry(
                "TriggerVarValChangeCmds",
                "indigo.TriggerVarValChangeCmds",
                NO_ACCESS_PATH,
            ),
            Entry(
                "TriggerPluginEventCmds",
                "indigo.TriggerPluginEventCmds",
                NO_ACCESS_PATH,
            ),
            Entry("indigo.Event", "indigo.Event", "Shared by triggers and schedules."),
            *_objects(
                "Trigger",
                "DeviceStateChangeTrigger",
                "VarValueChangeTrigger",
                "PluginEventTrigger",
            ),
        ),
    ),
    Group(
        "Schedules",
        (
            Entry("indigo.schedules", "indigo.ScheduleList"),
            Entry("indigo.schedule.*", "indigo.EventScheduleCmds"),
            *_objects("Schedule"),
        ),
    ),
    Group(
        "Action groups",
        (
            Entry("indigo.actionGroups", "indigo.ActionGroupList"),
            Entry("indigo.actionGroup.*", "indigo.ActionGroupCmds"),
            *_objects("ActionGroup"),
        ),
    ),
    Group(
        "Control pages",
        (
            Entry("indigo.controlPages", "indigo.ControlPageList"),
            Entry("indigo.controlPage.*", "indigo.ControlPageCmds"),
            *_objects("ControlPage"),
        ),
    ),
    Group(
        "Folders",
        (
            Entry(
                "indigo.<collection>.folders",
                "indigo.FolderCmds",
                "The folders of each collection, for example `indigo.devices.folders`.",
            ),
            *_objects("Folder"),
        ),
    ),
    Group(
        "Server",
        (
            Entry("indigo.server.*", "indigo.ServerInfo"),
            Entry(
                "indigo.host.*",
                "indigo.HostInfo",
                "Internal to Indigo; not for plugins.",
            ),
            Entry(
                "indigo.PluginInfo",
                "indigo.PluginInfo",
                "Returned by `indigo.server.getPlugin()` and `indigo.server.getPluginList()`.",
            ),
        ),
    ),
    Group(
        "Plugins",
        (
            Entry(
                "indigo.PluginBase",
                "indigo.PluginBase",
                "The base class of a plugin, and `indigo.activePlugin`.",
            ),
            Entry(
                "indigo.IndigoLogger",
                "indigo.IndigoLogger",
                "The plugin's `self.logger`.",
            ),
            Entry(
                "indigo.CallbackCompleteHandler",
                "indigo.CallbackCompleteHandler",
                "Passed to plugin callbacks that broadcast to subscribers or return a result.",
            ),
        ),
    ),
    Group(
        "Actions",
        _objects(
            "BaseAction",
            "PluginAction",
            "UniversalAction",
            "DeviceAction",
            "ThermostatAction",
            "SensorAction",
            "SprinklerAction",
            "SpeedControlAction",
        ),
        "The action objects Indigo passes to plugin action callbacks.",
    ),
    Group(
        "Protocols",
        (
            Entry("indigo.insteon.*", "indigo.InsteonCmdInterface"),
            Entry("indigo.x10.*", "indigo.X10CmdInterface"),
            Entry("indigo.zwave.*", "indigo.ZWaveInterface"),
            *_objects("InsteonCmd", "X10Cmd"),
        ),
    ),
    Group(
        "Constants",
        (
            *_objects(
                "kProtocol",
                "kAllDeviceSel",
                "kStateImageSel",
                "kHvacMode",
                "kFanMode",
                "kDateType",
                "kTimeType",
                "kDeviceSourceType",
                "kInterface",
                "kTriggerKeyType",
                "kStateChange",
                "kVarChange",
                "kLicenseStatus",
                "kAcctCommResult",
                "kDeviceAction",
                "kDimmerRelayAction",
                "kSensorAction",
                "kSpeedControlAction",
                "kSprinklerAction",
                "kThermostatAction",
                "kUniversalAction",
                "kInsteonCmd",
                "kX10Cmd",
                "kX10AvButton",
                "kEmailFilter",
                "kElemTypeId",
                "kSubAtomicTypeId",
                "kProgressDescType",
                "kDeprecatedTypeId",
            ),
            Entry("indigo.kRelayDeviceSubType", "indigo.RelayDeviceSubTypes"),
            Entry("indigo.kDimmerDeviceSubType", "indigo.DimmerDeviceSubTypes"),
            Entry("indigo.kSensorDeviceSubType", "indigo.SensorDeviceSubTypes"),
            Entry("indigo.kDeviceSubType", "indigo.DeviceSubTypes"),
            Entry(
                "indigo.kPluginDebugMode_*",
                members=(
                    "indigo.kPluginDebugMode_none",
                    "indigo.kPluginDebugMode_debugPdb",
                    "indigo.kPluginDebugMode_debugPudb",
                    "indigo.kPluginDebugMode_debugPyCharm",
                ),
            ),
        ),
    ),
    Group("Dict and List", _objects("Dict", "List")),
    Group(
        "Utilities",
        (
            Entry("indigo.utils.*", members=("indigo.utils",), module="indigo.utils"),
            *_objects(
                "JSONDateEncoder",
                "ValidationError",
                "Size",
                "Point",
                "RGBColor",
                "ControlPageBaseEnum",
                "CaptionPlacementEnum",
                "PageElementTypeEnum",
                "TextAlignmentTypeEnum",
                "FontTypeEnum",
                "ClientActionTypeEnum",
                "ServerActionClassEnum",
                "PageElement",
                "DetailControlPage",
                module="indigo.utils",
            ),
        ),
    ),
    Group(
        "The indigo module",
        (
            Entry(
                "indigo.*",
                members=(
                    "indigo.debugger",
                    "indigo.rawServerCommand",
                    "indigo.rawServerRequest",
                    "indigo.ElemKey",
                ),
                note="Functions and names directly on the `indigo` module.",
            ),
        ),
    ),
)

OTHER = "Other"


@dataclass
class EntryResult:
    title: str
    note: str = ""
    klass: ClassResult | None = None
    """The stub class's result, when the entry has a stub class."""
    missing_module: bool = False
    """True when the entry lists a module's members and the mock doesn't have that module."""
    inherits: list[str] = field(default_factory=list)
    """Titles of the entries for the stub class's bases."""
    members: list[MemberResult] = field(default_factory=list)
    """Module-level members first, by full name, then the stub class's own members."""


@dataclass
class GroupResult:
    title: str
    entries: list[EntryResult]
    note: str = ""

    def members(self) -> list[MemberResult]:
        return [member for entry in self.entries for member in entry.members]


def arrange(
    result: AuditResult, groups: tuple[Group, ...] = GROUPS
) -> list[GroupResult]:
    """
    Arrange ``result`` into ``groups``, then an "Other" group for anything the groups don't cover.

    Module-level members are listed by full name in the entry that claims them:

    1. An entry that names the member, for example ``indigo.debugger``.
    2. The entry for the class a member exports, for example ``indigo.Device``. The export is left out when the entry
       is named after an access path instead, for example ``indigo.DeviceList`` under ``indigo.devices``: plugins
       don't use those classes by name.
    3. The entry for the class of an attribute's annotation, for example ``indigo.devices: DeviceList``.
    4. An entry that takes the rest of the member's module, for example ``indigo.utils``.

    A nested class with members of its own is listed after its parent; without members, it is only a member of its
    parent.
    """
    by_class = {
        entry.stub_class: entry
        for group in groups
        for entry in group.entries
        if entry.stub_class
    }
    by_member = {
        name: entry
        for group in groups
        for entry in group.entries
        for name in entry.members
    }
    by_module = {
        entry.module: entry
        for group in groups
        for entry in group.entries
        if entry.module
    }
    classes = {klass.name: klass for klass in result.classes}

    results: dict[Entry, EntryResult] = {}
    for group in groups:
        for entry in group.entries:
            klass = classes.pop(entry.stub_class, None) if entry.stub_class else None
            results[entry] = EntryResult(entry.title, entry.note, klass)

    other: list[EntryResult] = []

    for module in result.modules:
        for member in module.members:
            full_name = f"{module.name}.{member.name}"
            exporter = by_class.get(full_name) if member.kind is Kind.CLASS else None
            if (
                full_name not in by_member
                and exporter is not None
                and not exporter.named_after_class
            ):
                continue

            entry = (
                by_member.get(full_name)
                or exporter
                or (
                    by_class.get(f"{module.name}.{member.annotation}")
                    if member.annotation
                    else None
                )
                or by_module.get(module.name)
            )
            listed = MemberResult(
                full_name, member.kind, member.status, member.annotation
            )
            if entry is None:
                other.append(EntryResult(full_name, members=[listed]))
            else:
                results[entry].members.append(listed)

        if module.name in by_module:
            results[by_module[module.name]].missing_module = not module.present

    titles = {entry.stub_class: entry.title for entry in by_class.values()}
    for entry, entry_result in results.items():
        if entry_result.klass is not None:
            entry_result.members += entry_result.klass.members
            entry_result.inherits = [
                titles[base] for base in entry_result.klass.bases if base in titles
            ]

    group_results = [
        GroupResult(
            group.title, [results[entry] for entry in group.entries], group.note
        )
        for group in groups
    ]

    for klass in classes.values():
        parent = _parent_entry(klass.name, group_results)
        if parent is not None:
            if klass.members:
                group, index = parent
                group.entries.insert(
                    index + 1,
                    EntryResult(klass.name, klass=klass, members=list(klass.members)),
                )
        else:
            other.append(
                EntryResult(klass.name, klass=klass, members=list(klass.members))
            )

    if other:
        group_results.append(
            GroupResult(
                OTHER, other, "Not placed in a group yet: add these to `GROUPS`."
            )
        )

    return group_results


def _parent_entry(
    name: str, groups: list[GroupResult]
) -> tuple[GroupResult, int] | None:
    """The group and position of the entry for the class that ``name`` is nested in, if any."""
    parent = name.rpartition(".")[0]
    for group in groups:
        for index, entry in enumerate(group.entries):
            if entry.klass is not None and entry.klass.name == parent:
                return group, index
    return None
