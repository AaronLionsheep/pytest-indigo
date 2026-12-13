from __future__ import annotations

from pytest_indigo.decorators import not_implemented


class BaseAction:
    """
    Base class for all Indigo action objects passed to plugin callbacks.
    Defined in CActionBase_pyglue.cpp.
    """

    @property
    @not_implemented
    def configured(self) -> bool:
        """True if the action has been fully configured."""

    @configured.setter
    @not_implemented
    def configured(self, value: bool) -> None:
        """Owning plugin only: set the configured state directly on the local object,
        then call replaceOnServer() to persist."""

    @property
    @not_implemented
    def description(self) -> str:
        """Human-readable description of the action."""

    @property
    @not_implemented
    def delayAmount(self) -> int:
        """Delay in seconds before the action executes."""

    @property
    @not_implemented
    def replaceExisting(self) -> bool:
        """True if this action replaces any existing delayed action."""

    @property
    @not_implemented
    def textToSpeak(self) -> str:
        """Text to speak when the action executes (if applicable)."""


class PluginAction(BaseAction):
    """
    A plugin-defined action. Passed to executeAction() callbacks.
    Defined in CActionPlugin_pyglue.cpp.
    """

    @property
    @not_implemented
    def deviceId(self) -> int:
        """ID of the device associated with this action. Read-only (received object)."""

    @property
    @not_implemented
    def props(self) -> dict:
        """Plugin-specific properties for this action."""

    @property
    @not_implemented
    def pluginId(self) -> str:
        """ID of the plugin that owns this action. Read-only (received object)."""

    @property
    @not_implemented
    def pluginTypeId(self) -> str:
        """Plugin-defined action type ID string. Read-only (received object)."""


class UniversalAction(BaseAction):
    """A universal (built-in) action. Passed to executeAction() callbacks."""


class DeviceAction(BaseAction):
    """A device control action. Passed to executeAction() callbacks."""


class ThermostatAction(BaseAction):
    """A thermostat control action. Passed to executeAction() callbacks."""


class SensorAction(BaseAction):
    """A sensor control action. Passed to executeAction() callbacks."""


class SprinklerAction(BaseAction):
    """A sprinkler control action. Passed to executeAction() callbacks."""


class SpeedControlAction(BaseAction):
    """A speed control action. Passed to executeAction() callbacks."""
