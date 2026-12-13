import datetime
from collections.abc import Iterator
from typing import Any, Self

from pytest_indigo.decorators import not_implemented
from pytest_indigo.indigo.base.element import BaseElem
from pytest_indigo.indigo.collections import Dict
from pytest_indigo.indigo.enums import kFanMode, kHvacMode, kProtocol, kStateImageSel


class Device(BaseElem):
    """
    Base class for all Indigo device types.

    Exposed in Python as ``indigo.Device``.
    Properties defined in CDeviceBase_pyglue.cpp.
    """

    __enabled: bool
    __device_type_id: str
    __plugin_id: str

    @classmethod
    def __create__(
        cls,
        id: int,
        name: str,
        server_ref: Self | None = None,
        *,
        pluginId: str = "",
        deviceTypeId: str = "",
        enabled: bool = True,
    ):
        instance = super().__create__(id, name, server_ref)

        instance.__plugin_id = pluginId
        instance.__device_type_id = deviceTypeId
        instance.__enabled = enabled

        return instance

    # ---- Configuration / identity ----
    @property
    @not_implemented
    def configured(self) -> bool:
        """True if the device has been fully configured."""

    @configured.setter
    @not_implemented
    def configured(self, value: bool) -> None:
        """Owning plugin only: set the configured state directly on the local object,
        then call replaceOnServer() to persist."""

    @property
    def enabled(self) -> bool:
        """True if the device is enabled for Indigo processing."""
        return self.__enabled

    @property
    @not_implemented
    def protocol(self) -> kProtocol:
        """Protocol used by this device (one of indigo.kProtocol.*)."""

    @property
    @not_implemented
    def model(self) -> str:
        """Model name string."""

    @property
    @not_implemented
    def subType(self) -> int:
        """Device sub-type integer."""

    @property
    @not_implemented
    def subModel(self) -> str:
        """Sub-model name string."""

    @property
    @not_implemented
    def version(self) -> str:
        """Device version string."""

    @property
    @not_implemented
    def address(self) -> str:
        """Protocol address string (e.g. INSTEON address "AA.BB.CC")."""

    @property
    def deviceTypeId(self) -> str:
        """Plugin-defined device type ID string."""
        return self.__device_type_id

    @property
    def pluginId(self) -> str:
        """ID of the plugin that owns this device."""
        return self.__plugin_id

    # ---- State / display ----
    @property
    @not_implemented
    def errorState(self) -> str:
        """
        Current error state string, or empty string if no error.
        Set via setErrorStateOnServer().
        """

    @property
    @not_implemented
    def displayStateId(self) -> str:
        """
        State key ID used for the primary display state. Read-only; set
        this locally (dev.displayStateId = "key") then call
        stateListOrDisplayStateIdChanged() to notify the server.
        """

    @property
    @not_implemented
    def displayStateValRaw(self) -> Any:
        """Raw value of the display state."""

    @property
    @not_implemented
    def displayStateValUi(self) -> str:
        """Human-readable UI string of the display state."""

    @property
    @not_implemented
    def displayStateImageSel(self) -> kStateImageSel:
        """Image selector for the display state (one of indigo.kStateImageSel.*)."""

    @property
    @not_implemented
    def states(self) -> dict:
        """
        Dict of all device states keyed by state name. Read/write locally;
        use updateStateOnServer() / updateStatesOnServer() to persist.
        """

    # ---- Hardware / timing ----
    @property
    @not_implemented
    def buttonGroupCount(self) -> int:
        """Number of button groups on this device."""

    @property
    @not_implemented
    def lastChanged(self) -> datetime.datetime:
        """Datetime of the last state change."""

    @property
    @not_implemented
    def lastSuccessfulComm(self) -> datetime.datetime:
        """Datetime of the last successful communication."""

    @property
    @not_implemented
    def batteryLevel(self) -> int | None:
        """Battery level (0-100), or None if not supported."""

    # ---- Energy monitoring ----
    @property
    @not_implemented
    def energyCurLevel(self) -> float | None:
        """Current energy consumption in watts, or None if not available."""

    @property
    @not_implemented
    def energyAccumTotal(self) -> float | None:
        """Accumulated energy total in watt-hours, or None if not available."""

    @property
    @not_implemented
    def energyAccumBaseTime(self) -> datetime.datetime | None:
        """Base time for energy accumulation, or None if not available."""

    @property
    @not_implemented
    def energyAccumTimeDelta(self) -> float | None:
        """Time delta for energy accumulation in seconds, or None."""

    # ---- Folder ----
    @property
    @not_implemented
    def folderId(self) -> int:
        """ID of the folder containing this device (0 = root)."""

    # ---- Capability flags ----
    @property
    @not_implemented
    def supportsOnState(self) -> bool:
        """True if the device supports an on/off state."""

    @property
    @not_implemented
    def supportsAllLightsOnOff(self) -> bool:
        """True if the device responds to All Lights On/Off commands."""

    @property
    @not_implemented
    def supportsAllOff(self) -> bool:
        """True if the device responds to All Off commands."""

    @property
    @not_implemented
    def supportsStatusRequest(self) -> bool:
        """True if the device supports status request commands."""

    # ---- Methods ----
    @not_implemented
    def refreshFromServer(self, waitUntilServerIdle: bool = False) -> None:
        """Refresh all device properties from the server."""

    @not_implemented
    def replaceOnServer(self) -> None:
        """Push local changes of the device to the server."""

    @not_implemented
    def replacePluginPropsOnServer(self, newProps: dict) -> None:
        """Replace the entire pluginProps dict on the server."""

    @not_implemented
    def replaceSharedPropsOnServer(self, newProps: dict) -> None:
        """Replace the shared props dict on the server."""

    @not_implemented
    def setErrorStateOnServer(self, errorState: str) -> None:
        """Set (or clear) the device error state on the server."""

    @not_implemented
    def stateListOrDisplayStateIdChanged(self) -> None:
        """
        Notify the server that the device's state list definition or
        displayStateId has changed. Called after modifying displayStateId locally.
        """

    @not_implemented
    def updateStateOnServer(
        self,
        key: str,
        value: Any,
        uiValue: str | None = None,
        clearErrorState: bool = True,
        decimalPlaces: int | None = None,
    ) -> None:
        """Update a single device state on the server."""

    @not_implemented
    def updateStatesOnServer(self, stateList: list[Dict]) -> None:
        """
        Update multiple device states on the server in a single call.
        Each dict in stateList should have keys: 'key', 'value', and optionally
        'uiValue', 'decimalPlaces'.
        """

    @not_implemented
    def updateStateImageOnServer(self, imageSelector: kStateImageSel) -> None:
        """Update the device's state image on the server (indigo.kStateImageSel.*)."""

    @not_implemented
    def updateTimeStampOnServer(self) -> None:
        """Update the lastSuccessfulComm timestamp on the server to now."""

    @not_implemented
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yields (key, value) pairs so dict(dev) works. Patched in by utils.py."""


class RelayDevice(Device):
    """
    A relay (on/off) device.

    Exposed in Python as ``indigo.RelayDevice``.
    Properties defined in CDeviceRelay_pyglue.cpp.
    """

    @property
    @not_implemented
    def onState(self) -> bool:
        """True if the relay is currently on. Read-only; use indigo.device.turnOn/Off/toggle() to change."""

    @property
    @not_implemented
    def buttonConfiguredCount(self) -> int:
        """Number of configured buttons on this device."""

    @property
    @not_implemented
    def ledStates(self) -> list[bool]:
        """List of boolean LED states."""


class DimmerDevice(RelayDevice):
    """
    A dimmer (variable brightness) device.

    Exposed in Python as ``indigo.DimmerDevice``.
    Properties defined in CDeviceDimmer_pyglue.cpp.
    """

    @property
    @not_implemented
    def brightness(self) -> int:
        """Current brightness level (0-100). Read-only; use indigo.dimmer.setBrightness() to change."""

    @property
    @not_implemented
    def defaultBrightness(self) -> int:
        """Default brightness level (0-100) when turned on. Read-only."""

    @property
    @not_implemented
    def onBrightensToDefaultToggle(self) -> bool:
        """True if turning on brightens to the default level. Read-only."""

    @property
    @not_implemented
    def onBrightensToLast(self) -> bool:
        """True if turning on brightens to the last brightness level. Read-only."""

    # ---- Color ----
    @property
    @not_implemented
    def supportsColor(self) -> bool:
        """True if the device supports color control."""

    @property
    @not_implemented
    def supportsRGB(self) -> bool:
        """True if the device supports RGB color."""

    @property
    @not_implemented
    def supportsWhite(self) -> bool:
        """True if the device supports a white channel."""

    @property
    @not_implemented
    def supportsTwoWhiteLevels(self) -> bool:
        """True if the device supports two independent white level channels."""

    @property
    @not_implemented
    def supportsWhiteTemperature(self) -> bool:
        """True if the device supports white color temperature."""

    @property
    @not_implemented
    def supportsRGBandWhiteSimultaneously(self) -> bool:
        """True if RGB and white channels can be active simultaneously."""

    @property
    @not_implemented
    def redLevel(self) -> int:
        """Red color channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change."""

    @property
    @not_implemented
    def greenLevel(self) -> int:
        """Green color channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change."""

    @property
    @not_implemented
    def blueLevel(self) -> int:
        """Blue color channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change."""

    @property
    @not_implemented
    def whiteLevel(self) -> int:
        """White channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change."""

    @property
    @not_implemented
    def whiteLevel2(self) -> int:
        """Second white channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change."""

    @property
    @not_implemented
    def whiteTemperature(self) -> int:
        """White color temperature in Kelvin. Read-only; use indigo.dimmer.setColorLevels() to change."""


class SensorDevice(Device):
    """
    A sensor (read-only state) device.

    Exposed in Python as ``indigo.SensorDevice``.
    Properties defined in CDeviceSensor_pyglue.cpp.
    """

    @property
    @not_implemented
    def onState(self) -> bool | None:
        """Boolean on/off state of the sensor, or None if not applicable."""

    @property
    @not_implemented
    def allowOnStateChange(self) -> bool:
        """True if plugins are allowed to change the onState via updateStateOnServer."""

    @property
    @not_implemented
    def sensorValue(self) -> float | None:
        """Numeric sensor value, or None if not applicable."""

    @property
    @not_implemented
    def allowSensorValueChange(self) -> bool:
        """True if plugins are allowed to change the sensorValue via updateStateOnServer."""

    @property
    @not_implemented
    def supportsSensorValue(self) -> bool:
        """True if this sensor supports a numeric sensorValue."""


class SpeedControlDevice(Device):
    """
    A multi-speed fan/motor control device.

    Exposed in Python as ``indigo.SpeedControlDevice``.
    Properties defined in CDeviceSpeedControl_pyglue.cpp.
    """

    @property
    @not_implemented
    def onState(self) -> bool:
        """True if the speed control device is on (speedIndex > 0). Read-only; use indigo.speedcontrol.turnOn/Off() to change."""

    @property
    @not_implemented
    def speedLevel(self) -> int:
        """Current speed as a percentage (0-100). Read-only; use indigo.speedcontrol.setSpeedLevel() to change."""

    @property
    @not_implemented
    def speedIndex(self) -> int:
        """Current speed as an index (0 = off, 1-N = speed steps). Read-only; use indigo.speedcontrol.setSpeedIndex() to change."""

    @property
    @not_implemented
    def speedIndexCount(self) -> int:
        """Total number of speed steps (excluding off)."""


class ThermostatDevice(Device):
    """
    A thermostat device.

    Exposed in Python as ``indigo.ThermostatDevice``.
    Properties defined in CDeviceThermostat_pyglue.cpp.
    """

    @property
    @not_implemented
    def hvacMode(self) -> kHvacMode:
        """Current HVAC operating mode (one of indigo.kHvacMode.*). Read-only; use indigo.thermostat.setHvacMode() to change."""

    @property
    @not_implemented
    def fanMode(self) -> kFanMode:
        """Current fan mode (one of indigo.kFanMode.*). Read-only; use indigo.thermostat.setFanMode() to change."""

    @property
    @not_implemented
    def coolSetpoint(self) -> float:
        """Cool setpoint temperature. Read-only; use indigo.thermostat.setCoolSetpoint() to change."""

    @property
    @not_implemented
    def heatSetpoint(self) -> float:
        """Heat setpoint temperature. Read-only; use indigo.thermostat.setHeatSetpoint() to change."""

    @property
    @not_implemented
    def temperatures(self) -> list[float]:
        """List of current temperatures (one per sensor zone)."""

    @property
    @not_implemented
    def humidities(self) -> list[float]:
        """List of current humidity values (one per sensor)."""

    @property
    @not_implemented
    def coolSetpoints(self) -> list[float]:
        """List of cool setpoints (for multi-zone thermostats)."""

    @property
    @not_implemented
    def heatSetpoints(self) -> list[float]:
        """List of heat setpoints (for multi-zone thermostats)."""

    @property
    @not_implemented
    def hvacOperationModeIsOff(self) -> bool:
        """True if HVAC mode is Off."""

    @property
    @not_implemented
    def hvacOperationModeIsHeat(self) -> bool:
        """True if HVAC mode is Heat."""

    @property
    @not_implemented
    def hvacOperationModeIsCool(self) -> bool:
        """True if HVAC mode is Cool."""

    @property
    @not_implemented
    def hvacOperationModeIsHeatCool(self) -> bool:
        """True if HVAC mode is Heat/Cool."""

    @property
    @not_implemented
    def hvacOperationModeIsProgramHeat(self) -> bool:
        """True if HVAC mode is Program Heat."""

    @property
    @not_implemented
    def hvacOperationModeIsProgramCool(self) -> bool:
        """True if HVAC mode is Program Cool."""

    @property
    @not_implemented
    def hvacOperationModeIsProgramHeatCool(self) -> bool:
        """True if HVAC mode is Program Heat/Cool."""

    @property
    @not_implemented
    def hvacFanModeIsAuto(self) -> bool:
        """True if fan mode is Auto."""

    @property
    @not_implemented
    def hvacFanModeIsAlwaysOn(self) -> bool:
        """True if fan mode is Always On."""

    @property
    @not_implemented
    def fanIsOn(self) -> bool:
        """True if the fan is currently running (shortcut for dev.states['hvacFanIsOn'])."""

    @property
    @not_implemented
    def coolIsOn(self) -> bool:
        """True if the cooling system (compressor) is currently running (shortcut for dev.states['hvacCoolerIsOn'])."""

    @property
    @not_implemented
    def heatIsOn(self) -> bool:
        """True if the heater is currently running (shortcut for dev.states['hvacHeaterIsOn'])."""

    @property
    @not_implemented
    def temperatureInputsAll(self) -> list[float]:
        """All temperature input values."""

    @property
    @not_implemented
    def humidityInputsAll(self) -> list[float]:
        """All humidity input values."""

    @property
    @not_implemented
    def numTemperatureInputs(self) -> int:
        """Number of temperature inputs."""

    @property
    @not_implemented
    def numHumidityInputs(self) -> int:
        """Number of humidity inputs."""

    @property
    @not_implemented
    def supportsHvacOperationMode(self) -> bool: ...

    @property
    @not_implemented
    def supportsHvacFanMode(self) -> bool: ...

    @property
    @not_implemented
    def supportsCoolSetpoint(self) -> bool: ...

    @property
    @not_implemented
    def supportsHeatSetpoint(self) -> bool: ...

    @property
    @not_implemented
    def supportsTemperatureReporting(self) -> bool: ...

    @property
    @not_implemented
    def supportsHumidityReporting(self) -> bool: ...


class SprinklerDevice(Device):
    """
    A sprinkler/irrigation controller device.

    Exposed in Python as ``indigo.SprinklerDevice``.
    Properties defined in CDeviceSprinkler_pyglue.cpp.
    """

    @property
    @not_implemented
    def activeZone(self) -> int | None:
        """1-based index of the currently active zone, or None if all zones are off."""

    @property
    @not_implemented
    def zoneCount(self) -> int:
        """Number of zones on this device."""

    @property
    @not_implemented
    def zoneEnableList(self) -> list[bool]:
        """List of booleans indicating which zones are enabled."""

    @property
    @not_implemented
    def zoneNames(self) -> list[str]:
        """List of zone name strings."""

    @property
    @not_implemented
    def zoneMaxDurations(self) -> list[float | None]:
        """List of maximum zone durations in minutes (None if unlimited)."""

    @property
    @not_implemented
    def zoneScheduledDurations(self) -> list[float]:
        """List of scheduled zone durations in minutes."""

    @property
    @not_implemented
    def pausedScheduleZone(self) -> int | None:
        """1-based index of the paused zone, or None if not paused."""

    @property
    @not_implemented
    def pausedScheduleRemainingZoneDuration(self) -> float | None:
        """Remaining duration in minutes for the paused zone, or None."""


class MultiIODevice(Device):
    """
    A multi-I/O device (digital/analog inputs and outputs).

    Exposed in Python as ``indigo.MultiIODevice``.
    Properties defined in CDeviceMultiIO_pyglue.cpp.
    """

    @property
    @not_implemented
    def analogInputCount(self) -> int:
        """Number of analog inputs."""

    @property
    @not_implemented
    def binaryInputCount(self) -> int:
        """Number of binary (digital) inputs."""

    @property
    @not_implemented
    def sensorInputCount(self) -> int:
        """Number of sensor inputs."""

    @property
    @not_implemented
    def binaryOutputCount(self) -> int:
        """Number of binary (relay) outputs."""

    @property
    @not_implemented
    def analogInputs(self) -> list[int]:
        """List of current analog input values."""

    @property
    @not_implemented
    def binaryInputs(self) -> list[bool]:
        """List of current binary input states."""

    @property
    @not_implemented
    def sensorInputs(self) -> list[int]:
        """List of current sensor input values."""

    @property
    @not_implemented
    def binaryOutputs(self) -> list[bool]:
        """List of current binary output states."""
