from __future__ import annotations

from typing import Any

from pytest_indigo.decorators import not_implemented
from pytest_indigo.indigo.base import ElemKey
from pytest_indigo.indigo.collections import Dict, List
from pytest_indigo.indigo.trigger.models import (
    DeviceStateChangeTrigger,
    PluginEventTrigger,
    Trigger,
    VarValueChangeTrigger,
)


class EventTriggerCmds:
    """
    Command interface for general trigger operations (``indigo.trigger``).
    Defined in CEventTrigger_pyglue.cpp.
    """

    @not_implemented
    def duplicate(self, elem: ElemKey, duplicateName: str = "") -> Trigger:
        """Duplicate an existing trigger."""

    @not_implemented
    def delete(self, elem: ElemKey) -> None:
        """Delete a trigger from the Indigo Server."""

    @not_implemented
    def getDependencies(self, elem: ElemKey | List | tuple) -> Any:
        """Return all element dependencies for the given trigger(s)."""

    @not_implemented
    def moveToFolder(self, elem: ElemKey, value: ElemKey) -> None:
        """Move a trigger to a different folder."""

    @not_implemented
    def displayInRemoteUI(self, elem: ElemKey, value: bool) -> None:
        """Change a trigger's remote UI display visibility."""

    @not_implemented
    def enable(
        self, elem: ElemKey, value: bool, delay: int = 0, duration: int = 0
    ) -> None:
        """Enable or disable a trigger with optional delay and duration (in seconds)."""

    @not_implemented
    def execute(
        self,
        elem: ElemKey,
        ignoreConditions: bool = False,
        trigger_data: Dict | dict | None = None,
    ) -> None:
        """
        Execute all actions in a trigger. Conditionals can optionally be ignored.
        trigger_data is an optional dict passed through the trigger pipeline.
        """

    @not_implemented
    def removeDelayedActions(self, elem: ElemKey) -> None:
        """Remove all pending delayed actions started by this trigger."""


class TriggerDevStateChangeCmds(EventTriggerCmds):
    """
    Command interface for device state change trigger operations.
    Defined in CEventDevStateChange_pyglue.cpp.
    """

    @not_implemented
    def create(
        self, name: str = "", description: str = "", folder: ElemKey | None = None
    ) -> DeviceStateChangeTrigger:
        """Add a new device state change trigger to the Indigo Server."""


class TriggerVarValChangeCmds(EventTriggerCmds):
    """
    Command interface for variable value change trigger operations.
    Defined in CEventVarValChange_pyglue.cpp.
    """

    @not_implemented
    def create(
        self, name: str = "", description: str = "", folder: ElemKey | None = None
    ) -> VarValueChangeTrigger:
        """Add a new variable value change trigger to the Indigo Server."""


class TriggerPluginEventCmds(EventTriggerCmds):
    """
    Command interface for plugin trigger operations.
    Defined in CEventPluginTrigger_pyglue.cpp.
    """

    @not_implemented
    def create(
        self,
        name: str = "",
        description: str = "",
        folder: ElemKey | None = None,
        pluginId: str = "",
        pluginTypeId: str = "",
        props: Dict | None = None,
        configured: bool = True,
    ) -> PluginEventTrigger:
        """Add a new plugin trigger to the Indigo Server."""
