from types import ModuleType
from typing import Any, Generic

from typing_extensions import TypeVar

from pytest_indigo.decorators import not_implemented
from pytest_indigo.indigo import Dict, List, utils
from pytest_indigo.indigo.action_group.collection import ActionGroupList
from pytest_indigo.indigo.action_group.commands import ActionGroupCmds
from pytest_indigo.indigo.action_group.models import ActionGroup
from pytest_indigo.indigo.actions import (
    BaseAction,
    DeviceAction,
    PluginAction,
    SensorAction,
    SpeedControlAction,
    SprinklerAction,
    ThermostatAction,
    UniversalAction,
)
from pytest_indigo.indigo.base import ElemKey
from pytest_indigo.indigo.base.element import BaseElem
from pytest_indigo.indigo.base.event import Event
from pytest_indigo.indigo.control_page.collection import ControlPageList
from pytest_indigo.indigo.control_page.commands import ControlPageCmds
from pytest_indigo.indigo.control_page.models import ControlPage
from pytest_indigo.indigo.device.collection import DeviceList
from pytest_indigo.indigo.device.commands import (
    DeviceCmds,
    DimmerDeviceCmds,
    MultiIODeviceCmds,
    RelayDeviceCmds,
    SensorDeviceCmds,
    SpeedControlDeviceCmds,
    SprinklerDeviceCmds,
    ThermostatDeviceCmds,
)
from pytest_indigo.indigo.device.models import (
    Device,
    DimmerDevice,
    MultiIODevice,
    RelayDevice,
    SensorDevice,
    SpeedControlDevice,
    SprinklerDevice,
    ThermostatDevice,
)
from pytest_indigo.indigo.enums import (
    DeviceSubTypes,
    DimmerDeviceSubTypes,
    RelayDeviceSubTypes,
    SensorDeviceSubTypes,
    kAcctCommResult,
    kAllDeviceSel,
    kDateType,
    kDeprecatedTypeId,
    kDeviceAction,
    kDeviceSourceType,
    kDimmerRelayAction,
    kElemTypeId,
    kEmailFilter,
    kFanMode,
    kHvacMode,
    kInsteonCmd,
    kInterface,
    kLicenseStatus,
    kProgressDescType,
    kProtocol,
    kSensorAction,
    kSpeedControlAction,
    kSprinklerAction,
    kStateChange,
    kStateImageSel,
    kSubAtomicTypeId,
    kThermostatAction,
    kTimeType,
    kTriggerKeyType,
    kUniversalAction,
    kVarChange,
    kX10AvButton,
    kX10Cmd,
)
from pytest_indigo.indigo.folder.commands import FolderCmds
from pytest_indigo.indigo.folder.models import Folder
from pytest_indigo.indigo.ids import IndigoIds
from pytest_indigo.indigo.plugin import CallbackCompleteHandler, PluginInfo
from pytest_indigo.indigo.plugin_base import IndigoLogger, PluginBase
from pytest_indigo.indigo.protocols import (
    InsteonCmd,
    InsteonCmdInterface,
    X10Cmd,
    X10CmdInterface,
    ZWaveInterface,
)
from pytest_indigo.indigo.schedule.collection import ScheduleList
from pytest_indigo.indigo.schedule.commands import EventScheduleCmds
from pytest_indigo.indigo.schedule.models import Schedule
from pytest_indigo.indigo.server import HostInfo, ServerInfo
from pytest_indigo.indigo.trigger.collection import TriggerList
from pytest_indigo.indigo.trigger.commands import (
    EventTriggerCmds,
    TriggerDevStateChangeCmds,
    TriggerPluginEventCmds,
    TriggerVarValChangeCmds,
)
from pytest_indigo.indigo.trigger.models import (
    DeviceStateChangeTrigger,
    PluginEventTrigger,
    Trigger,
    VarValueChangeTrigger,
)
from pytest_indigo.indigo.variable.collection import VariableList
from pytest_indigo.indigo.variable.commands import VariableCmds
from pytest_indigo.indigo.variable.models import Variable

DEFAULT_API_VERSION = "3"
"""The Indigo Server plugin API version mocked when no other version is configured."""

PluginT = TypeVar("PluginT", bound=PluginBase, default=PluginBase)
"""The type of indigo.activePlugin. Only used by type checkers."""


class IndigoMock(ModuleType, Generic[PluginT]):
    """
    The mocked indigo module.

    Generic over the type of indigo.activePlugin, so tests can annotate
    ``indigo: IndigoMock[Plugin]`` to get type hints for their plugin class.
    """

    Dict = Dict
    List = List

    ids: IndigoIds

    Device = Device
    RelayDevice = RelayDevice
    DimmerDevice = DimmerDevice
    SensorDevice = SensorDevice
    SpeedControlDevice = SpeedControlDevice
    ThermostatDevice = ThermostatDevice
    SprinklerDevice = SprinklerDevice
    MultiIODevice = MultiIODevice

    IndigoLogger = IndigoLogger
    PluginBase = PluginBase

    # ---- Enumerations ----
    kProtocol = kProtocol
    kAllDeviceSel = kAllDeviceSel
    kStateImageSel = kStateImageSel
    kHvacMode = kHvacMode
    kFanMode = kFanMode
    kDateType = kDateType
    kTimeType = kTimeType
    kDeviceSourceType = kDeviceSourceType
    kInterface = kInterface
    kTriggerKeyType = kTriggerKeyType
    kStateChange = kStateChange
    kVarChange = kVarChange
    kLicenseStatus = kLicenseStatus
    kAcctCommResult = kAcctCommResult
    kDeviceAction = kDeviceAction
    kDimmerRelayAction = kDimmerRelayAction
    kSensorAction = kSensorAction
    kSpeedControlAction = kSpeedControlAction
    kSprinklerAction = kSprinklerAction
    kThermostatAction = kThermostatAction
    kUniversalAction = kUniversalAction
    kInsteonCmd = kInsteonCmd
    kX10Cmd = kX10Cmd
    kX10AvButton = kX10AvButton
    kEmailFilter = kEmailFilter
    kElemTypeId = kElemTypeId
    kSubAtomicTypeId = kSubAtomicTypeId
    kProgressDescType = kProgressDescType
    kDeprecatedTypeId = kDeprecatedTypeId

    # ---- Collections ----
    devices: DeviceList
    """Dict-like collection of all Indigo devices, keyed by device ID or name."""
    variables: VariableList
    """Dict-like collection of all Indigo variables, keyed by variable ID or name."""
    triggers: TriggerList
    """Dict-like collection of all Indigo triggers, keyed by trigger ID or name."""
    schedules: ScheduleList
    """Dict-like collection of all Indigo schedules, keyed by schedule ID or name."""
    actionGroups: ActionGroupList
    """Dict-like collection of all Indigo action groups, keyed by ID or name."""
    controlPages: ControlPageList
    """Dict-like collection of all Indigo control pages, keyed by ID or name."""

    # ---- Device command interfaces ----
    device: DeviceCmds
    """General device command interface."""
    relay: RelayDeviceCmds
    """Relay device command interface."""
    dimmer: DimmerDeviceCmds
    """Dimmer device command interface."""
    sensor: SensorDeviceCmds
    """Sensor device command interface."""
    speedcontrol: SpeedControlDeviceCmds
    """Speed control device command interface."""
    thermostat: ThermostatDeviceCmds
    """Thermostat device command interface."""
    sprinkler: SprinklerDeviceCmds
    """Sprinkler device command interface."""
    iodevice: MultiIODeviceCmds
    """Multi-I/O device command interface."""

    # ---- Other command interfaces ----
    variable: VariableCmds
    """Variable command interface."""
    trigger: EventTriggerCmds
    """Trigger command interface."""
    schedule: EventScheduleCmds
    """Schedule command interface."""
    actionGroup: ActionGroupCmds
    """Action group command interface."""
    controlPage: ControlPageCmds
    """Control page command interface."""

    # ---- Protocol interfaces ----
    insteon: InsteonCmdInterface
    """INSTEON protocol command interface."""
    x10: X10CmdInterface
    """X10 protocol command interface."""
    zwave: ZWaveInterface
    """Z-Wave protocol command interface."""

    # ---- Server / host interfaces ----
    server: ServerInfo
    """Indigo server properties and commands."""
    host: HostInfo
    """Internal host interface (not for plugin use)."""

    # ---- Active plugin instance ----
    activePlugin: PluginT
    """
    The currently running plugin instance. Set by IndigoPluginHost3 at startup.

    Defaults to a bare PluginBase. Tests act as IndigoPluginHost3 and assign the
    plugin under test. The type parameter is only a hint, it is not checked.
    """

    # ---- Debug / plugin mode constants ----
    kPluginDebugMode_none = 0
    """Plugin debug mode: no debugging."""
    kPluginDebugMode_debugPdb = 100
    """Plugin debug mode: use pdb debugger."""
    kPluginDebugMode_debugPudb = 101
    """Plugin debug mode: use pudb debugger."""
    kPluginDebugMode_debugPyCharm = 102
    """Plugin debug mode: use PyCharm remote debugger."""

    # ---- Device sub-type constants ----
    kRelayDeviceSubType: RelayDeviceSubTypes
    """String sub-type constants for relay devices (indigo.kRelayDeviceSubType.*)."""
    kDimmerDeviceSubType: DimmerDeviceSubTypes
    """String sub-type constants for dimmer devices (indigo.kDimmerDeviceSubType.*)."""
    kSensorDeviceSubType: SensorDeviceSubTypes
    """String sub-type constants for sensor devices (indigo.kSensorDeviceSubType.*)."""
    kDeviceSubType: DeviceSubTypes
    """String sub-type constants for generic devices (indigo.kDeviceSubType.*)."""

    # ---- Classes and submodules ----
    RelayDeviceSubTypes = RelayDeviceSubTypes
    DimmerDeviceSubTypes = DimmerDeviceSubTypes
    SensorDeviceSubTypes = SensorDeviceSubTypes
    DeviceSubTypes = DeviceSubTypes
    VariableList = VariableList
    TriggerList = TriggerList
    ScheduleList = ScheduleList
    ActionGroupList = ActionGroupList
    ControlPageList = ControlPageList
    Variable = Variable
    VariableCmds = VariableCmds
    Event = Event
    Trigger = Trigger
    PluginEventTrigger = PluginEventTrigger
    DeviceStateChangeTrigger = DeviceStateChangeTrigger
    VarValueChangeTrigger = VarValueChangeTrigger
    EventTriggerCmds = EventTriggerCmds
    TriggerDevStateChangeCmds = TriggerDevStateChangeCmds
    TriggerVarValChangeCmds = TriggerVarValChangeCmds
    TriggerPluginEventCmds = TriggerPluginEventCmds
    Schedule = Schedule
    EventScheduleCmds = EventScheduleCmds
    ActionGroup = ActionGroup
    ActionGroupCmds = ActionGroupCmds
    ControlPage = ControlPage
    ControlPageCmds = ControlPageCmds
    BaseAction = BaseAction
    PluginAction = PluginAction
    UniversalAction = UniversalAction
    DeviceAction = DeviceAction
    ThermostatAction = ThermostatAction
    SensorAction = SensorAction
    SprinklerAction = SprinklerAction
    SpeedControlAction = SpeedControlAction
    InsteonCmd = InsteonCmd
    InsteonCmdInterface = InsteonCmdInterface
    X10Cmd = X10Cmd
    X10CmdInterface = X10CmdInterface
    ZWaveInterface = ZWaveInterface
    PluginInfo = PluginInfo
    CallbackCompleteHandler = CallbackCompleteHandler
    HostInfo = HostInfo
    ElemKey = ElemKey
    BaseElem = BaseElem
    Folder = Folder
    FolderCmds = FolderCmds
    DeviceList = DeviceList
    DeviceCmds = DeviceCmds
    RelayDeviceCmds = RelayDeviceCmds
    DimmerDeviceCmds = DimmerDeviceCmds
    SensorDeviceCmds = SensorDeviceCmds
    SpeedControlDeviceCmds = SpeedControlDeviceCmds
    ThermostatDeviceCmds = ThermostatDeviceCmds
    SprinklerDeviceCmds = SprinklerDeviceCmds
    MultiIODeviceCmds = MultiIODeviceCmds
    ServerInfo = ServerInfo
    utils = utils

    def __init__(self):
        self.reset()

    def reset(self, api_version: str = DEFAULT_API_VERSION):
        """
        Reset the mock to a clean Indigo Server.

        :param api_version: The plugin API version reported by indigo.server.apiVersion.
        """
        self.ids = IndigoIds()

        # ---- Collections ----
        self.devices = DeviceList(
            ids=self.ids, active_plugin_id=lambda: self.activePlugin.pluginId
        )
        self.variables = VariableList(ids=self.ids)
        self.triggers = TriggerList(ids=self.ids)
        self.schedules = ScheduleList(ids=self.ids)
        self.actionGroups = ActionGroupList(ids=self.ids)
        self.controlPages = ControlPageList(ids=self.ids)

        # ---- Device command interfaces ----
        self.device = DeviceCmds()
        self.relay = RelayDeviceCmds()
        self.dimmer = DimmerDeviceCmds()
        self.sensor = SensorDeviceCmds()
        self.speedcontrol = SpeedControlDeviceCmds()
        self.thermostat = ThermostatDeviceCmds()
        self.sprinkler = SprinklerDeviceCmds()
        self.iodevice = MultiIODeviceCmds()

        # ---- Other command interfaces ----
        self.variable = VariableCmds()
        self.trigger = EventTriggerCmds()
        self.schedule = EventScheduleCmds()
        self.actionGroup = ActionGroupCmds()
        self.controlPage = ControlPageCmds()

        # ---- Protocol interfaces ----
        self.insteon = InsteonCmdInterface()
        self.x10 = X10CmdInterface()
        self.zwave = ZWaveInterface()

        # ---- Server / host interfaces ----
        self.server = ServerInfo(api_version=api_version)
        self.host = HostInfo()

        # ---- Device sub-type constants ----
        self.kRelayDeviceSubType = RelayDeviceSubTypes()
        self.kDimmerDeviceSubType = DimmerDeviceSubTypes()
        self.kSensorDeviceSubType = SensorDeviceSubTypes()
        self.kDeviceSubType = DeviceSubTypes()

        # ---- Active plugin instance ----
        # Until the plugin under test is assigned, the active plugin is a bare PluginBase
        self.activePlugin = PluginBase(  # type: ignore[assignment]
            "com.pytest-indigo.plugin", "pytest-indigo", "0.0.0", Dict()
        )

    @not_implemented
    def debugger(self) -> None:
        """
        Drop into the configured Python debugger (pdb, pudb, or PyCharm remote debugger)
        based on the current debug mode. No-op if debug mode is none.
        Defined in indigo_base.py.
        """

    @not_implemented
    def rawServerCommand(self, name: str, args: Any = None) -> None:
        """
        Sends the raw named command to the server. Optional argument
        args can be: boolean, integer, float, string, or dict.
        Only use if directed by developer support.
        """

    @not_implemented
    def rawServerRequest(self, name: str, args: Any = None) -> Any:
        """
        Sends the raw named request to the server. Optional argument
        args can be: boolean, integer, float, string, or dict.
        Only use if directed by developer support.
        """
