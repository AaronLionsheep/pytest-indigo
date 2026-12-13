from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any, Tuple  # noqa: UP035

from pytest_indigo.decorators import api_version_at_least, does_nothing
from pytest_indigo.indigo.collections import Dict
from pytest_indigo.indigo.trigger.models import PluginEventTrigger

if TYPE_CHECKING:
    from pytest_indigo.indigo.action_group.models import ActionGroup
    from pytest_indigo.indigo.control_page.models import ControlPage
    from pytest_indigo.indigo.device.models import Device
    from pytest_indigo.indigo.schedule.models import Schedule
    from pytest_indigo.indigo.trigger.models import Trigger
    from pytest_indigo.indigo.variable.models import Variable

# Indigo adds a THREADDEBUG level below DEBUG for more detailed debugging
logging.addLevelName(5, "THREADDEBUG")
logging.THREADDEBUG = 5  # type: ignore[attr-defined]


class IndigoLogger(logging.Logger):
    """
    Logger subclass registered via logging.setLoggerClass() in plugin_base.py.
    Adds the ``threaddebug`` method (level 5, below DEBUG) used by plugins.
    ``self.logger`` on PluginBase instances is always an IndigoLogger.
    """

    def threaddebug(self, msg: object, *args: object, **kwargs: Any) -> None:
        """Log at level THREADDEBUG (5), below DEBUG. No-op if level is not enabled."""
        if self.isEnabledFor(logging.THREADDEBUG):  # type: ignore[attr-defined]
            self._log(logging.THREADDEBUG, msg, args, **kwargs)  # type: ignore[attr-defined]


# Indigo creates all loggers as IndigoLoggers
logging.setLoggerClass(IndigoLogger)


class IndigoLogHandler(logging.Handler):
    """Logging handler that emits log messages into the Indigo Event Log."""

    def __init__(self, display_name: str, level: int = logging.NOTSET):
        super().__init__(level)
        self.display_name = display_name

    def emit(self, record: logging.LogRecord) -> None:
        from pytest_indigo import indigo_mock as indigo

        # Indigo's log() only takes a level from api 2.4, so an older server gets the message without one
        extra = {"level": record.levelno} if api_version_at_least("2.4") else {}
        indigo.server.log(message=self.format(record), type=self.display_name, **extra)


class PluginBase:
    """
    Base class for all Indigo plugins. Plugin developers subclass this in plugin.py.
    Defined in Py3 Libraries/plugin_base.py and injected into the indigo namespace.

    Like Indigo, the snake_case methods are the implementations and the camelCase
    names are class-level aliases bound to them. Indigo calls a plugin's callbacks
    through ``_dispatch``, which prefers an overridden snake_case method.

    Indigo's PluginBase doesn't define ``startup``, ``shutdown`` or
    ``runConcurrentThread``: it calls them only when the plugin does, so the mock
    leaves them out too.
    """

    # ---- Nested exception classes ----
    class InterfaceError(Exception):
        """Raised when a hardware interface operation fails."""

    class PluginDisabled(Exception):
        """Raised when an operation requires a plugin that is installed but disabled."""

    class PluginNotInstalled(Exception):
        """Raised when an operation requires a plugin that is not installed."""

    class InvalidAction(Exception):
        """Raised when an action type ID is not valid for the target plugin."""

    class InvalidParameter(Exception):
        """Raised when a parameter passed to a plugin method is invalid."""

    class StopThread(Exception):
        """Raised internally to signal the plugin's concurrent thread to stop."""

    def __init__(
        self,
        pluginId: str,
        pluginDisplayName: str,
        pluginVersion: str,
        pluginPrefs: dict,
        **kwargs: Any,
    ) -> None:
        """Initialize the plugin. Call super().__init__() in your subclass."""
        self.plugin_id = self.pluginId = pluginId
        self.plugin_display_name = self.pluginDisplayName = pluginDisplayName
        self.plugin_version = self.pluginVersion = pluginVersion
        self.plugin_prefs = self.pluginPrefs = pluginPrefs

        # Indigo provides these from the plugin bundle, which is not loaded by pytest-indigo
        self.plugin_folder_path = self.pluginFolderPath = ""
        self.plugin_support_url = self.pluginSupportURL = ""

        self._debug = False
        self.logger: IndigoLogger = logging.getLogger("Plugin")  # type: ignore[assignment]
        self.logger.setLevel(logging.THREADDEBUG)  # type: ignore[attr-defined]

        # Replace the handlers added by any previous plugin instance (ex: an earlier test)
        for handler in list(self.logger.handlers):
            self.logger.removeHandler(handler)

        self.indigo_log_handler: logging.Handler = IndigoLogHandler(
            pluginDisplayName, logging.INFO
        )
        self.indigo_log_handler.setFormatter(logging.Formatter("%(message)s"))
        self.logger.addHandler(self.indigo_log_handler)

        # Indigo writes all levels to the plugin's log file, which pytest-indigo does not create
        self.plugin_file_handler: logging.Handler = logging.NullHandler(
            logging.THREADDEBUG  # type: ignore[attr-defined]
        )
        self.logger.addHandler(self.plugin_file_handler)

        self.stop_thread = self.stopThread = False
        # Indigo wakes sleep() through a pipe, the mock through an event
        self._stop_thread_event = threading.Event()

        # Indigo reads these from Devices.xml, Events.xml and Actions.xml, which pytest-indigo doesn't load
        self.devices_type_dict = self.devicesTypeDict = Dict()
        self.events_type_dict = self.eventsTypeDict = Dict()
        self.actions_type_dict = self.actionsTypeDict = Dict()

    @property
    def debug(self) -> bool:
        """True when debug logging is enabled for this plugin."""
        return self._debug

    @debug.setter
    def debug(self, value: bool) -> None:
        self._debug = value

        # Only the Indigo log handler changes, the plugin log file always shows debug logging
        if value:
            self.indigo_log_handler.setLevel(logging.DEBUG)
        else:
            self.indigo_log_handler.setLevel(logging.INFO)

    # ---- Plugin preferences UI ----
    def get_prefs_config_ui_values(self) -> Tuple[Dict, Dict]:  # noqa: UP006
        """Return (valuesDict, errorsDict) for the plugin preferences UI."""
        values_dict = self.plugin_prefs
        error_msg_dict = Dict()
        return (values_dict, error_msg_dict)  # type: ignore[return-value]

    getPrefsConfigUiValues = get_prefs_config_ui_values

    def validate_prefs_config_ui(self, valuesDict: dict) -> Tuple[bool, Dict, Dict]:  # noqa: UP006
        """Validate plugin preferences UI values."""
        return (True, valuesDict)  # type: ignore[return-value]

    validatePrefsConfigUi = validate_prefs_config_ui

    @does_nothing
    def closed_prefs_config_ui(self, valuesDict: dict, userCancelled: bool) -> None:
        """Called after the plugin preferences dialog is closed."""

    closedPrefsConfigUi = closed_prefs_config_ui

    # ---- Concurrent thread ----
    def stop_concurrent_thread(self) -> None:
        """Called when the plugin should stop its concurrent thread."""
        self.logger.debug("stop_concurrent_thread called")
        self.stop_thread = self.stopThread = True
        self._stop_thread_event.set()

    stopConcurrentThread = stop_concurrent_thread

    def sleep(self, seconds: float) -> None:
        """Sleep for the specified number of seconds. Raises StopThread if stopping."""
        if self.stop_thread or self.stopThread:
            raise self.StopThread
        if seconds <= 0.0:
            return
        # Returns early when stop_concurrent_thread() is called
        self._stop_thread_event.wait(seconds)
        if self.stop_thread or self.stopThread:
            raise self.StopThread

    # ---- Devices ----
    @does_nothing
    def device_start_comm(self, device: Device) -> None:
        """Called when a device is started (enabled and communication begins)."""

    deviceStartComm = device_start_comm

    @does_nothing
    def device_stop_comm(self, device: Device) -> None:
        """Called when a device is stopped."""

    deviceStopComm = device_stop_comm

    def did_device_comm_property_change(self, origDev: Device, newDev: Device) -> bool:
        """Return True if a property change requires stopping/restarting device communication."""
        return origDev.pluginProps != newDev.pluginProps

    didDeviceCommPropertyChange = did_device_comm_property_change

    def device_created(self, device: Device) -> None:
        """Called when a new device of this plugin's type is created."""
        if device.pluginId != self.plugin_id:
            return
        if device.configured and device.enabled:
            self._dispatch("device_start_comm", "deviceStartComm")(device)

    deviceCreated = device_created

    def device_deleted(self, device: Device) -> None:
        """Called when a device of this plugin's type is deleted."""
        if device.pluginId != self.plugin_id:
            return
        if device.configured and device.enabled:
            self._dispatch("device_stop_comm", "deviceStopComm")(device)

    deviceDeleted = device_deleted

    def device_updated(self, origDev: Device, newDev: Device) -> None:
        """Called when a device's properties are updated on the server."""
        if origDev.pluginId != self.plugin_id and newDev.pluginId != self.plugin_id:
            return

        changed = (
            origDev.pluginId != newDev.pluginId
            or origDev.deviceTypeId != newDev.deviceTypeId
            or (origDev.configured and origDev.enabled)
            != (newDev.configured and newDev.enabled)
            or (
                newDev.configured
                and self._dispatch(
                    "did_device_comm_property_change", "didDeviceCommPropertyChange"
                )(origDev, newDev)
            )
        )
        if not changed:
            return

        if (
            origDev.pluginId == self.plugin_id
            and origDev.configured
            and origDev.enabled
        ):
            self._dispatch("device_stop_comm", "deviceStopComm")(origDev)
        if newDev.pluginId == self.plugin_id and newDev.configured and newDev.enabled:
            self._dispatch("device_start_comm", "deviceStartComm")(newDev)

    deviceUpdated = device_updated

    def get_device_config_ui_values(
        self, pluginProps: dict, typeId: str, devId: int
    ) -> Tuple[Dict, Dict]:  # noqa: UP006
        """Return (valuesDict, errorsDict) for the device config UI."""
        return (pluginProps, Dict())  # type: ignore[return-value]

    getDeviceConfigUiValues = get_device_config_ui_values

    def validate_device_config_ui(
        self, valuesDict: dict, typeId: str, devId: int
    ) -> Tuple[bool, Dict, Dict]:  # noqa: UP006
        """Validate device config UI values."""
        return (True, valuesDict)  # type: ignore[return-value]

    validateDeviceConfigUi = validate_device_config_ui

    @does_nothing
    def closed_device_config_ui(
        self, valuesDict: dict, userCancelled: bool, typeId: str, devId: int
    ) -> None:
        """Called after the device config dialog is closed."""

    closedDeviceConfigUi = closed_device_config_ui

    def get_device_state_list(self, device: Device) -> list[Dict]:
        """Return the list of state definitions for a dynamic device."""
        if device.deviceTypeId in self.devices_type_dict:
            return self.devices_type_dict[device.deviceTypeId]["States"]
        return None  # type: ignore[return-value]

    getDeviceStateList = get_device_state_list

    def get_device_display_state_id(self, device: Device) -> str:
        """Return the state key ID to use as the primary display state."""
        if device.deviceTypeId in self.devices_type_dict:
            return self.devices_type_dict[device.deviceTypeId]["DisplayStateId"]
        return None  # type: ignore[return-value]

    getDeviceDisplayStateId = get_device_display_state_id

    # ---- Actions ----
    def get_action_config_ui_values(
        self, pluginProps: dict, typeId: str, devId: int
    ) -> Tuple[Dict, Dict]:  # noqa: UP006
        """Return (valuesDict, errorsDict) for the action config UI."""
        return (pluginProps, Dict())  # type: ignore[return-value]

    getActionConfigUiValues = get_action_config_ui_values

    def validate_action_config_ui(
        self, valuesDict: dict, typeId: str, devId: int
    ) -> Tuple[bool, Dict, Dict]:  # noqa: UP006
        """Validate action config UI values."""
        return (True, valuesDict)  # type: ignore[return-value]

    validateActionConfigUi = validate_action_config_ui

    @does_nothing
    def closed_action_config_ui(
        self, valuesDict: dict, userCancelled: bool, typeId: str, devId: int
    ) -> None:
        """Called after the action config dialog is closed."""

    closedActionConfigUi = closed_action_config_ui

    # ---- Triggers ----
    def trigger_created(self, trigger: Trigger) -> None:
        """Called when a new trigger of this plugin's type is created."""
        if _trigger_plugin_id(trigger) != self.plugin_id:
            return
        if trigger.configured and trigger.enabled:
            self._dispatch("trigger_start_processing", "triggerStartProcessing")(
                trigger
            )

    triggerCreated = trigger_created

    def trigger_deleted(self, trigger: Trigger) -> None:
        """Called when a trigger of this plugin's type is deleted."""
        if _trigger_plugin_id(trigger) != self.plugin_id:
            return
        if trigger.configured and trigger.enabled:
            self._dispatch("trigger_stop_processing", "triggerStopProcessing")(trigger)

    triggerDeleted = trigger_deleted

    def trigger_updated(self, origTrigger: Trigger, newTrigger: Trigger) -> None:
        """Called when a trigger is updated."""
        orig_plugin_id = _trigger_plugin_id(origTrigger)
        new_plugin_id = _trigger_plugin_id(newTrigger)
        if orig_plugin_id != self.plugin_id and new_plugin_id != self.plugin_id:
            return

        changed = (
            orig_plugin_id != new_plugin_id
            # Both are this plugin's triggers by here, so both have a type
            or origTrigger.pluginTypeId != newTrigger.pluginTypeId  # type: ignore[attr-defined]
            or (origTrigger.configured and origTrigger.enabled)
            != (newTrigger.configured and newTrigger.enabled)
            or (
                newTrigger.configured
                and self._dispatch(
                    "did_trigger_processing_property_change",
                    "didTriggerProcessingPropertyChange",
                )(origTrigger, newTrigger)
            )
        )
        if not changed:
            return

        if (
            orig_plugin_id == self.plugin_id
            and origTrigger.configured
            and origTrigger.enabled
        ):
            self._dispatch("trigger_stop_processing", "triggerStopProcessing")(
                origTrigger
            )
        if (
            new_plugin_id == self.plugin_id
            and newTrigger.configured
            and newTrigger.enabled
        ):
            self._dispatch("trigger_start_processing", "triggerStartProcessing")(
                newTrigger
            )

    triggerUpdated = trigger_updated

    @does_nothing
    def trigger_start_processing(self, trigger: Trigger) -> None:
        """Called when a trigger is enabled and starts processing."""

    triggerStartProcessing = trigger_start_processing

    @does_nothing
    def trigger_stop_processing(self, trigger: Trigger) -> None:
        """Called when a trigger is disabled and stops processing."""

    triggerStopProcessing = trigger_stop_processing

    def did_trigger_processing_property_change(
        self, origTrigger: Trigger, newTrigger: Trigger
    ) -> bool:
        """Return True if a property change requires stopping/restarting trigger processing."""
        return origTrigger.pluginProps != newTrigger.pluginProps

    didTriggerProcessingPropertyChange = did_trigger_processing_property_change

    # ---- Other elements: Indigo's callbacks do nothing until a plugin overrides them ----
    @does_nothing
    def action_group_created(self, actionGroup: ActionGroup) -> None:
        """Called when an action group is created."""

    actionGroupCreated = action_group_created

    @does_nothing
    def action_group_deleted(self, actionGroup: ActionGroup) -> None:
        """Called when an action group is deleted."""

    actionGroupDeleted = action_group_deleted

    @does_nothing
    def action_group_updated(
        self, origActionGroup: ActionGroup, newActionGroup: ActionGroup
    ) -> None:
        """Called when an action group is updated."""

    actionGroupUpdated = action_group_updated

    @does_nothing
    def control_page_created(self, controlPage: ControlPage) -> None:
        """Called when a control page is created."""

    controlPageCreated = control_page_created

    @does_nothing
    def control_page_deleted(self, controlPage: ControlPage) -> None:
        """Called when a control page is deleted."""

    controlPageDeleted = control_page_deleted

    @does_nothing
    def control_page_updated(
        self, origControlPage: ControlPage, newControlPage: ControlPage
    ) -> None:
        """Called when a control page is updated."""

    controlPageUpdated = control_page_updated

    @does_nothing
    def schedule_created(self, schedule: Schedule) -> None:
        """Called when a schedule is created."""

    scheduleCreated = schedule_created

    @does_nothing
    def schedule_deleted(self, schedule: Schedule) -> None:
        """Called when a schedule is deleted."""

    scheduleDeleted = schedule_deleted

    @does_nothing
    def schedule_updated(self, origSchedule: Schedule, newSchedule: Schedule) -> None:
        """Called when a schedule is updated."""

    scheduleUpdated = schedule_updated

    @does_nothing
    def variable_created(self, variable: Variable) -> None:
        """Called when a variable is created."""

    variableCreated = variable_created

    @does_nothing
    def variable_deleted(self, variable: Variable) -> None:
        """Called when a variable is deleted."""

    variableDeleted = variable_deleted

    @does_nothing
    def variable_updated(self, origVariable: Variable, newVariable: Variable) -> None:
        """Called when a variable is updated."""

    variableUpdated = variable_updated

    # ---- Menu items ----
    def get_menu_action_config_ui_values(self, menuId: str) -> Tuple[Dict, Dict]:  # noqa: UP006
        """Return (valuesDict, errorsDict) for a menu action UI."""
        return (Dict(), Dict())  # type: ignore[return-value]

    getMenuActionConfigUiValues = get_menu_action_config_ui_values

    def _dispatch(self, snake_case: str, camel_case: str) -> Any:
        """
        The plugin's callback: its snake_case override if it has one, otherwise the camelCase name, which is either
        its own override or the alias of PluginBase's method. Stands in for Indigo's ``_resolvePluginFuncFromName``.
        """
        if getattr(type(self), snake_case) is not getattr(PluginBase, snake_case):
            return getattr(self, snake_case)
        return getattr(self, camel_case)


def _trigger_plugin_id(trigger: Trigger) -> str | None:
    """The plugin that defines the trigger's type, or None when it isn't a plugin trigger."""
    if not isinstance(trigger, PluginEventTrigger):
        return None
    return trigger.pluginId
