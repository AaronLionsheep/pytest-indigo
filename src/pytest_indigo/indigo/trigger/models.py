from __future__ import annotations

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.base.event import Event
from pytest_indigo.indigo.enums import kStateChange, kVarChange


class Trigger(Event):
    """
    Base class for all Indigo trigger types.

    Exposed in Python as ``indigo.Trigger``.
    Properties defined in CEventTrigger_pyglue.cpp.
    """

    @not_implemented
    def refreshFromServer(self, waitUntilServerIdle: bool = False) -> None:
        """Refresh all trigger properties from the server."""

    @not_implemented
    def replaceOnServer(self) -> None:
        """Push local changes of the trigger to the server."""

    @not_implemented
    def replacePluginPropsOnServer(self, newProps: dict) -> None:
        """Replace the entire pluginProps dict on the server."""

    @min_api_version("2.3")
    @not_implemented
    def replaceSharedPropsOnServer(self, newProps: dict) -> None:
        """Replace the shared props dict on the server."""


class PluginEventTrigger(Trigger):
    """
    A plugin-defined custom trigger.

    Exposed in Python as ``indigo.PluginEventTrigger``.
    Defined in CEventPluginTrigger_pyglue.cpp.
    """

    @property
    @not_implemented
    def pluginId(self) -> str:
        """ID of the plugin that defines this trigger type."""

    @property
    @not_implemented
    def pluginTypeId(self) -> str:
        """Plugin-defined trigger type ID string."""


class DeviceStateChangeTrigger(Trigger):
    """
    A trigger that fires when a device state changes.

    Exposed in Python as ``indigo.DeviceStateChangeTrigger``.
    Defined in CEventDevStateChange_pyglue.cpp.
    """

    @property
    @not_implemented
    def deviceId(self) -> int:
        """ID of the device being watched."""

    @deviceId.setter
    @not_implemented
    def deviceId(self, value: int) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def stateChangeType(self) -> kStateChange:
        """State change type (one of indigo.kStateChange.*)."""

    @stateChangeType.setter
    @not_implemented
    def stateChangeType(self, value: kStateChange) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def stateSelector(self) -> str:
        """Base name of the device state being watched."""

    @stateSelector.setter
    @not_implemented
    def stateSelector(self, value: str) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def stateSelectorIndex(self) -> int:
        """Index portion of the device state selector (0 if none)."""

    @stateSelectorIndex.setter
    @not_implemented
    def stateSelectorIndex(self, value: int) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def stateValue(self) -> str:
        """Value to compare against for BecomesEqual / etc. change types."""

    @stateValue.setter
    @not_implemented
    def stateValue(self, value: str) -> None:
        """Not implemented by pytest-indigo."""


class VarValueChangeTrigger(Trigger):
    """
    A trigger that fires when a variable value changes.

    Exposed in Python as ``indigo.VarValueChangeTrigger``.
    Defined in CEventVarValChange_pyglue.cpp.
    """

    @property
    @not_implemented
    def variableId(self) -> int:
        """ID of the variable being watched."""

    @variableId.setter
    @not_implemented
    def variableId(self, value: int) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def variableChangeType(self) -> kVarChange:
        """Variable change type (one of indigo.kVarChange.*)."""

    @variableChangeType.setter
    @not_implemented
    def variableChangeType(self, value: kVarChange) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def variableValue(self) -> str:
        """Value to compare against for BecomesEqual / etc. change types."""

    @variableValue.setter
    @not_implemented
    def variableValue(self, value: str) -> None:
        """Not implemented by pytest-indigo."""
