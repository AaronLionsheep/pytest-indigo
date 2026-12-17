import datetime
from collections.abc import Callable, Iterator
from copy import deepcopy
from typing import Any, Self

from pytest_indigo.decorators import min_api_version
from pytest_indigo.indigo.base.element import BaseElem
from pytest_indigo.indigo.collections import Dict
from pytest_indigo.indigo.enums import kFanMode, kHvacMode, kProtocol, kStateImageSel

_ELEMENT_PROPERTIES = ("name", "description", "remoteDisplay")
"""Properties every element has, and replaceOnServer() pushes."""


def _read_only(name: str) -> AttributeError:
    return AttributeError(f'the attribute "{name}" is read-only on this instance')


class _Field(property):
    """
    A device property backed by a value in the device's ``_fields``.

    It is read-only, like most of Indigo's device properties, unless *writable* or *local* is set. A writable field is
    one Indigo lets the owning plugin change on its local copy, and replaceOnServer() pushes it to the server. A
    local field can be changed locally, but something else pushes it. The default is *default*, or what *factory*
    returns.
    """

    def __init__(
        self,
        default: Any = None,
        doc: str = "",
        *,
        factory: Callable[[], Any] | None = None,
        writable: bool = False,
        local: bool = False,
        min_api: str | None = None,
        non_owner: Callable[[str], Exception] | None = None,
    ):
        super().__init__(doc=doc.strip())
        self.__doc__ = doc.strip()
        self.name = ""
        self.pushed = writable
        self.min_api = min_api
        self.non_owner = non_owner
        self.__settable = writable or local
        self.__default = default
        self.__factory = factory

    def __set_name__(self, owner: type, name: str) -> None:
        """
        Build the accessors, now the name is known. They are named after the property, and gated by *min_api* with
        ``@min_api_version``, which a property would otherwise lose: the coverage audit reads the gate from the getter.
        """
        self.name = name

        def get(instance: "Device") -> Any:
            return instance._fields[name]

        def set(instance: "Device", value: Any) -> None:
            if self.non_owner and not instance._owned_by_active_plugin():
                raise self.non_owner(name)

            instance._fields[name] = value

        accessors = []
        for accessor in (get, set):
            accessor.__name__ = name
            accessor.__qualname__ = f"{owner.__qualname__}.{name}"
            accessor.__module__ = owner.__module__
            accessors.append(
                min_api_version(self.min_api)(accessor) if self.min_api else accessor
            )

        super().__init__(
            accessors[0], accessors[1] if self.__settable else None, doc=self.__doc__
        )

    def default(self) -> Any:
        """A new default value."""
        return self.__factory() if self.__factory else deepcopy(self.__default)


def _ui_string(value: Any) -> str:
    """The text Indigo shows for a state value that has no UI value."""
    if value is None:
        return ""

    return str(value).lower() if isinstance(value, bool) else str(value)


class Device(BaseElem):
    """
    Base class for all Indigo device types.

    Exposed in Python as ``indigo.Device``.
    Properties defined in CDeviceBase_pyglue.cpp.
    """

    _fields: dict[str, Any]

    @classmethod
    def _field_properties(cls) -> dict[str, _Field]:
        """Every field of the class, including those inherited."""
        return {
            name: value
            for klass in reversed(cls.__mro__)
            for name, value in vars(klass).items()
            if isinstance(value, _Field)
        }

    @classmethod
    def __create__(
        cls, id: int, name: str, server_ref: Self | None = None, **fields: Any
    ):
        """
        Create a device. Keyword arguments set its fields, such as ``pluginId``, ``deviceTypeId``, ``enabled`` or
        ``states``. The fields a device doesn't have raise TypeError.
        """
        instance = super().__create__(id, name, server_ref)
        properties = cls._field_properties()

        if unknown := sorted(set(fields) - set(properties)):
            raise TypeError(f"{cls.__name__} has no fields named {', '.join(unknown)}")

        instance._fields = {
            name: fields[name] if name in fields else field.default()
            for name, field in properties.items()
        }

        return instance

    def _owner_plugin(self) -> str:
        return self.pluginId

    def _seed(self, states: dict[str, Any] | None = None, **fields: Any) -> None:
        """
        Set fields and states on the server object, even those that are read-only in Indigo (``onState``,
        ``coolSetpoint``, ``batteryLevel``), for setting up a test. Seeded states are added to the existing states.
        """
        server = self._server_object()
        properties = type(server)._field_properties()

        if unknown := sorted(set(fields) - set(properties)):
            raise TypeError(
                f"{type(server).__name__} has no fields named {', '.join(unknown)}"
            )

        server._fields.update(deepcopy(fields))
        server._fields["states"].update(deepcopy(states or {}))

    # ---- Configuration / identity ----
    configured = _Field(
        True, """True if the device has been fully configured.""", writable=True
    )
    enabled = _Field(True, """True if the device is enabled for Indigo processing.""")
    protocol = _Field(
        kProtocol.Plugin,
        """Protocol used by this device (one of indigo.kProtocol.*).""",
    )
    # Checked on a real server, from a script that doesn't own the device. Whether the owning plugin can really set
    # these is not confirmed, the mock lets it.
    model = _Field(
        "",
        """Model name string.""",
        writable=True,
        non_owner=lambda name: TypeError("model name updating of devices is private"),
    )
    subType = _Field(
        0,
        """Device sub-type integer.""",
        writable=True,
        non_owner=lambda name: TypeError(
            "sub-type name updating of devices is private"
        ),
    )
    subModel = _Field(
        "",
        """Sub-model name string.""",
        writable=True,
        non_owner=lambda name: TypeError(
            "sub-type name updating of devices is private"
        ),
    )
    version = _Field(
        "",
        """Device version string.""",
        writable=True,
        non_owner=_read_only,
    )
    address = _Field(
        "",
        """Protocol address string (e.g. INSTEON address "AA.BB.CC").""",
        writable=True,
        non_owner=_read_only,
    )
    deviceTypeId = _Field("", """Plugin-defined device type ID string.""")
    pluginId = _Field("", """ID of the plugin that owns this device.""")

    # ---- State / display ----
    errorState = _Field(
        "",
        """
        Current error state string, or empty string if no error.
        Set via setErrorStateOnServer().
        """,
    )
    displayStateId = _Field(
        "",
        """
        State key ID used for the primary display state. Read-only; set
        this locally (dev.displayStateId = "key") then call
        stateListOrDisplayStateIdChanged() to notify the server.
        """,
        local=True,
        min_api="1.15",
    )

    @property
    @min_api_version("1.15")
    def displayStateValRaw(self) -> Any:
        """Raw value of the display state."""
        return self.states.get(self.displayStateId)

    @property
    @min_api_version("1.15")
    def displayStateValUi(self) -> str:
        """Human-readable UI string of the display state."""
        ui = self.states.get(f"{self.displayStateId}.ui")
        return ui if ui is not None else _ui_string(self.displayStateValRaw)

    displayStateImageSel = _Field(
        kStateImageSel.Auto,
        """Image selector for the display state (one of indigo.kStateImageSel.*).""",
        min_api="1.18",
    )
    states = _Field(
        {},
        """
        Dict of all device states keyed by state name. Read/write locally;
        use updateStateOnServer() / updateStatesOnServer() to persist.
        """,
    )
    # ---- Hardware / timing ----
    buttonGroupCount = _Field(0, """Number of button groups on this device.""")
    lastChanged = _Field(
        factory=datetime.datetime.now, doc="""Datetime of the last state change."""
    )
    lastSuccessfulComm = _Field(
        factory=datetime.datetime.now,
        doc="""Datetime of the last successful communication.""",
    )
    batteryLevel = _Field(
        None, """Battery level (0-100), or None if not supported.""", min_api="1.9"
    )
    # ---- Energy monitoring ----
    energyCurLevel = _Field(
        None,
        """Current energy consumption in watts, or None if not available.""",
        min_api="1.9",
    )
    energyAccumTotal = _Field(
        None,
        """Accumulated energy total in watt-hours, or None if not available.""",
        min_api="1.9",
    )
    energyAccumBaseTime = _Field(
        None,
        """Base time for energy accumulation, or None if not available.""",
        min_api="1.11",
    )
    energyAccumTimeDelta = _Field(
        None,
        """Time delta for energy accumulation in seconds, or None.""",
        min_api="1.11",
    )
    # ---- Folder ----
    folderId = _Field(0, """ID of the folder containing this device (0 = root).""")
    # ---- Capability flags ----
    supportsOnState = _Field(False, """True if the device supports an on/off state.""")
    supportsAllLightsOnOff = _Field(
        False, """True if the device responds to All Lights On/Off commands."""
    )
    supportsAllOff = _Field(
        False, """True if the device responds to All Off commands."""
    )
    supportsStatusRequest = _Field(
        False, """True if the device supports status request commands."""
    )

    # ---- Methods ----
    def refreshFromServer(self, waitUntilServerIdle: bool = False) -> None:
        """Refresh all device properties from the server."""
        server = self._server_object()

        if server is not self:
            self.__dict__.update(server._copy_from_server().__dict__)

    def replaceOnServer(self) -> None:
        """
        Push local changes of the device to the server: its name, description, remote display, and the fields the
        owning plugin can change (configured, model, subType, subModel, version, address). Everything else is
        read-only, and changes to it are only local.
        """
        pushed = [
            *_ELEMENT_PROPERTIES,
            *(n for n, f in self._field_properties().items() if f.pushed),
        ]

        for target in self._targets():
            for name in pushed:
                # The fields go through _fields, since the setters only let the owning plugin change them
                if name in _ELEMENT_PROPERTIES:
                    setattr(target, name, deepcopy(getattr(self, name)))
                else:
                    target._fields[name] = deepcopy(self._fields[name])

    def replacePluginPropsOnServer(self, newProps: dict) -> None:
        """Replace the entire pluginProps dict on the server."""
        for target in self._targets():
            target._set_plugin_props(self._active_plugin(), newProps)

    @min_api_version("2.3")
    def replaceSharedPropsOnServer(self, newProps: dict) -> None:
        """Replace the shared props dict on the server."""
        for target in self._targets():
            target._set_shared_props(newProps)

    def setErrorStateOnServer(self, errorState: str | None) -> None:
        """Set (or clear, with an empty string or None) the device error state on the server."""
        for target in self._targets():
            target._fields["errorState"] = errorState or ""

    def stateListOrDisplayStateIdChanged(self) -> None:
        """
        Notify the server that the device's state list definition or
        displayStateId has changed. Called after modifying displayStateId locally.
        """
        for target in self._targets():
            target._fields["displayStateId"] = self._fields["displayStateId"]

    @min_api_version("1.6", params=["uiValue"])
    def updateStateOnServer(
        self,
        key: str,
        value: Any,
        uiValue: str | None = None,
        clearErrorState: bool = True,
        decimalPlaces: int | None = None,
    ) -> None:
        """
        Update a single device state on the server, and on this copy of the device. The UI value is kept
        as the state ``<key>.ui``. A float rounds to *decimalPlaces*, and formats with them if there is no UI value.
        """
        self._check_state_owner()
        self._update_state(key, value, uiValue, clearErrorState, decimalPlaces)

    def _check_state_owner(self) -> None:
        # Checked on a real server, from a script that doesn't own the device
        if not self._owned_by_active_plugin():
            raise TypeError("state value updating of plugin devices is private")

    def _update_state(
        self,
        key: str,
        value: Any,
        uiValue: str | None,
        clearErrorState: bool,
        decimalPlaces: int | None,
    ) -> None:
        if decimalPlaces is not None and isinstance(value, float):
            value = round(value, decimalPlaces)
            if uiValue is None:
                uiValue = f"{value:.{decimalPlaces}f}"

        now = datetime.datetime.now()

        for target in self._targets():
            states = target._fields["states"]

            if key not in states or states[key] != value:
                target._fields["lastChanged"] = now

            states[key] = value

            if uiValue is None:
                states.pop(f"{key}.ui", None)
            else:
                states[f"{key}.ui"] = uiValue

            if clearErrorState:
                target._fields["errorState"] = ""

    def updateStatesOnServer(self, stateList: list[Dict]) -> None:
        """
        Update multiple device states on the server in a single call.
        Each dict in stateList should have keys: 'key', 'value', and optionally
        'uiValue', 'decimalPlaces'.
        """
        self._check_state_owner()

        for state in stateList:
            self._update_state(
                state["key"],
                state["value"],
                state.get("uiValue"),
                True,
                state.get("decimalPlaces"),
            )

    @min_api_version("1.18")
    def updateStateImageOnServer(self, imageSelector: kStateImageSel) -> None:
        """Update the device's state image on the server (indigo.kStateImageSel.*)."""
        for target in self._targets():
            target._fields["displayStateImageSel"] = imageSelector

    @min_api_version("1.7")
    def updateTimeStampOnServer(self) -> None:
        """Update the lastSuccessfulComm timestamp on the server to now."""
        now = datetime.datetime.now()

        for target in self._targets():
            target._fields["lastSuccessfulComm"] = now

    @min_api_version("2.6")
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yields (key, value) pairs so dict(dev) works: the class, the element properties, and every field."""
        yield "class", f"indigo.{type(self).__name__}"
        yield "id", self.id
        yield "name", self.name
        yield "description", self.description
        yield "remoteDisplay", self.remoteDisplay
        yield from self._fields.items()


class RelayDevice(Device):
    """
    A relay (on/off) device.

    Exposed in Python as ``indigo.RelayDevice``.
    Properties defined in CDeviceRelay_pyglue.cpp.
    """

    onState = _Field(
        False,
        """True if the relay is currently on. Read-only; use indigo.device.turnOn/Off/toggle() to change.""",
    )

    buttonConfiguredCount = _Field(
        0, """Number of configured buttons on this device."""
    )
    ledStates = _Field([], """List of boolean LED states.""")


class DimmerDevice(RelayDevice):
    """
    A dimmer (variable brightness) device.

    Exposed in Python as ``indigo.DimmerDevice``.
    Properties defined in CDeviceDimmer_pyglue.cpp.
    """

    brightness = _Field(
        0,
        """Current brightness level (0-100). Read-only; use indigo.dimmer.setBrightness() to change.""",
    )
    defaultBrightness = _Field(
        100, """Default brightness level (0-100) when turned on. Read-only."""
    )
    onBrightensToDefaultToggle = _Field(
        False, """True if turning on brightens to the default level. Read-only."""
    )
    onBrightensToLast = _Field(
        True,
        """True if turning on brightens to the last brightness level. Read-only.""",
    )
    # ---- Color ----
    supportsColor = _Field(False, """True if the device supports color control.""")
    supportsRGB = _Field(False, """True if the device supports RGB color.""")
    supportsWhite = _Field(False, """True if the device supports a white channel.""")
    supportsTwoWhiteLevels = _Field(
        False, """True if the device supports two independent white level channels."""
    )
    supportsWhiteTemperature = _Field(
        False, """True if the device supports white color temperature."""
    )
    supportsRGBandWhiteSimultaneously = _Field(
        False, """True if RGB and white channels can be active simultaneously."""
    )
    redLevel = _Field(
        0,
        """Red color channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change.""",
    )
    greenLevel = _Field(
        0,
        """Green color channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change.""",
    )
    blueLevel = _Field(
        0,
        """Blue color channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change.""",
    )
    whiteLevel = _Field(
        0,
        """White channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change.""",
    )
    whiteLevel2 = _Field(
        0,
        """Second white channel level (0-100). Read-only; use indigo.dimmer.setColorLevels() to change.""",
    )
    whiteTemperature = _Field(
        0,
        """White color temperature in Kelvin. Read-only; use indigo.dimmer.setColorLevels() to change.""",
    )


class SensorDevice(Device):
    """
    A sensor (read-only state) device.

    Exposed in Python as ``indigo.SensorDevice``.
    Properties defined in CDeviceSensor_pyglue.cpp.
    """

    onState = _Field(
        None, """Boolean on/off state of the sensor, or None if not applicable."""
    )

    allowOnStateChange = _Field(
        False,
        """True if plugins are allowed to change the onState via updateStateOnServer.""",
        min_api="1.6",
    )
    sensorValue = _Field(
        None, """Numeric sensor value, or None if not applicable.""", min_api="1.6"
    )
    allowSensorValueChange = _Field(
        False,
        """True if plugins are allowed to change the sensorValue via updateStateOnServer.""",
        min_api="1.6",
    )
    supportsSensorValue = _Field(
        False, """True if this sensor supports a numeric sensorValue."""
    )


class SpeedControlDevice(Device):
    """
    A multi-speed fan/motor control device.

    Exposed in Python as ``indigo.SpeedControlDevice``.
    Properties defined in CDeviceSpeedControl_pyglue.cpp.
    """

    onState = _Field(
        False,
        """True if the speed control device is on (speedIndex > 0). Read-only; use indigo.speedcontrol.turnOn/Off() to change.""",
    )

    speedLevel = _Field(
        0,
        """Current speed as a percentage (0-100). Read-only; use indigo.speedcontrol.setSpeedLevel() to change.""",
    )
    speedIndex = _Field(
        0,
        """Current speed as an index (0 = off, 1-N = speed steps). Read-only; use indigo.speedcontrol.setSpeedIndex() to change.""",
    )
    speedIndexCount = _Field(3, """Total number of speed steps (excluding off).""")


class ThermostatDevice(Device):
    """
    A thermostat device.

    Exposed in Python as ``indigo.ThermostatDevice``.
    Properties defined in CDeviceThermostat_pyglue.cpp.
    """

    hvacMode = _Field(
        kHvacMode.Off,
        """Current HVAC operating mode (one of indigo.kHvacMode.*). Read-only; use indigo.thermostat.setHvacMode() to change.""",
    )
    fanMode = _Field(
        kFanMode.Auto,
        """Current fan mode (one of indigo.kFanMode.*). Read-only; use indigo.thermostat.setFanMode() to change.""",
    )
    coolSetpoint = _Field(
        0.0,
        """Cool setpoint temperature. Read-only; use indigo.thermostat.setCoolSetpoint() to change.""",
    )
    heatSetpoint = _Field(
        0.0,
        """Heat setpoint temperature. Read-only; use indigo.thermostat.setHeatSetpoint() to change.""",
    )
    temperatures = _Field([], """List of current temperatures (one per sensor zone).""")
    humidities = _Field([], """List of current humidity values (one per sensor).""")
    coolSetpoints = _Field(
        [], """List of cool setpoints (for multi-zone thermostats)."""
    )
    heatSetpoints = _Field(
        [], """List of heat setpoints (for multi-zone thermostats)."""
    )

    @property
    def hvacOperationModeIsOff(self) -> bool:
        """True if HVAC mode is Off."""
        return self.hvacMode == kHvacMode.Off

    @property
    def hvacOperationModeIsHeat(self) -> bool:
        """True if HVAC mode is Heat."""
        return self.hvacMode == kHvacMode.Heat

    @property
    def hvacOperationModeIsCool(self) -> bool:
        """True if HVAC mode is Cool."""
        return self.hvacMode == kHvacMode.Cool

    @property
    def hvacOperationModeIsHeatCool(self) -> bool:
        """True if HVAC mode is Heat/Cool."""
        return self.hvacMode == kHvacMode.HeatCool

    @property
    def hvacOperationModeIsProgramHeat(self) -> bool:
        """True if HVAC mode is Program Heat."""
        return self.hvacMode == kHvacMode.ProgramHeat

    @property
    def hvacOperationModeIsProgramCool(self) -> bool:
        """True if HVAC mode is Program Cool."""
        return self.hvacMode == kHvacMode.ProgramCool

    @property
    def hvacOperationModeIsProgramHeatCool(self) -> bool:
        """True if HVAC mode is Program Heat/Cool."""
        return self.hvacMode == kHvacMode.ProgramHeatCool

    @property
    def hvacFanModeIsAuto(self) -> bool:
        """True if fan mode is Auto."""
        return self.fanMode == kFanMode.Auto

    @property
    def hvacFanModeIsAlwaysOn(self) -> bool:
        """True if fan mode is Always On."""
        return self.fanMode == kFanMode.AlwaysOn

    @property
    def fanIsOn(self) -> bool:
        """True if the fan is currently running (shortcut for dev.states['hvacFanIsOn'])."""
        return bool(self.states.get("hvacFanIsOn", False))

    @property
    def coolIsOn(self) -> bool:
        """True if the cooling system (compressor) is currently running (shortcut for dev.states['hvacCoolerIsOn'])."""
        return bool(self.states.get("hvacCoolerIsOn", False))

    @property
    def heatIsOn(self) -> bool:
        """True if the heater is currently running (shortcut for dev.states['hvacHeaterIsOn'])."""
        return bool(self.states.get("hvacHeaterIsOn", False))

    temperatureInputsAll = _Field([], """All temperature input values.""")
    humidityInputsAll = _Field([], """All humidity input values.""")

    @property
    def numTemperatureInputs(self) -> int:
        """Number of temperature inputs."""
        return len(self.temperatureInputsAll)

    @property
    def numHumidityInputs(self) -> int:
        """Number of humidity inputs."""
        return len(self.humidityInputsAll)

    supportsHvacOperationMode = _Field(False, """Supports hvac operation mode.""")
    supportsHvacFanMode = _Field(False, """Supports hvac fan mode.""")
    supportsCoolSetpoint = _Field(False, """Supports cool setpoint.""")
    supportsHeatSetpoint = _Field(False, """Supports heat setpoint.""")
    supportsTemperatureReporting = _Field(False, """Supports temperature reporting.""")
    supportsHumidityReporting = _Field(False, """Supports humidity reporting.""")


class SprinklerDevice(Device):
    """
    A sprinkler/irrigation controller device.

    Exposed in Python as ``indigo.SprinklerDevice``.
    Properties defined in CDeviceSprinkler_pyglue.cpp.
    """

    activeZone = _Field(
        None,
        """1-based index of the currently active zone, or None if all zones are off.""",
    )
    zoneCount = _Field(0, """Number of zones on this device.""")
    zoneEnableList = _Field(
        [], """List of booleans indicating which zones are enabled.""", min_api="1.13"
    )
    zoneNames = _Field([], """List of zone name strings.""")
    zoneMaxDurations = _Field(
        [], """List of maximum zone durations in minutes (None if unlimited)."""
    )
    zoneScheduledDurations = _Field(
        [], """List of scheduled zone durations in minutes."""
    )
    pausedScheduleZone = _Field(
        None,
        """1-based index of the paused zone, or None if not paused.""",
        min_api="1.16",
    )
    pausedScheduleRemainingZoneDuration = _Field(
        None,
        """Remaining duration in minutes for the paused zone, or None.""",
        min_api="1.16",
    )


class MultiIODevice(Device):
    """
    A multi-I/O device (digital/analog inputs and outputs).

    Exposed in Python as ``indigo.MultiIODevice``.
    Properties defined in CDeviceMultiIO_pyglue.cpp.
    """

    analogInputCount = _Field(0, """Number of analog inputs.""")
    binaryInputCount = _Field(0, """Number of binary (digital) inputs.""")
    sensorInputCount = _Field(0, """Number of sensor inputs.""")
    binaryOutputCount = _Field(0, """Number of binary (relay) outputs.""")
    analogInputs = _Field([], """List of current analog input values.""")
    binaryInputs = _Field([], """List of current binary input states.""")
    sensorInputs = _Field([], """List of current sensor input values.""")
    binaryOutputs = _Field([], """List of current binary output states.""")
