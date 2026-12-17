import datetime

import pytest

from pytest_indigo.indigo import Dict
from pytest_indigo.indigo.device.collection import DeviceList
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
from pytest_indigo.indigo.enums import kFanMode, kHvacMode, kProtocol, kStateImageSel
from pytest_indigo.indigo.ids import IndigoIds

ME = "com.example.me"
OTHER = "com.example.other"


class Env:
    def __init__(self):
        self.plugin_id = ME
        self.devices = DeviceList(
            ids=IndigoIds(), active_plugin_id=lambda: self.plugin_id
        )

    def add(self, cls=Device, name="dev", **fields) -> Device:
        fields.setdefault("pluginId", ME)
        dev = cls.__create__(next(self.devices._ids), name, **fields)
        self.devices._add(dev)
        return dev


@pytest.fixture()
def env() -> Env:
    return Env()


@pytest.fixture()
def server(env) -> Device:
    return env.add(deviceTypeId="thing")


@pytest.fixture()
def dev(env, server) -> Device:
    """A local copy, as indigo.devices[x] returns"""
    return env.devices[server.id]


# MARK: fields
class TestFields:
    def test_defaults(self):
        d = Device.__create__(1, "dev")

        assert d.enabled is True
        assert d.configured is True
        assert d.protocol == kProtocol.Plugin
        assert d.states == {}
        assert d.errorState == ""
        assert d.displayStateId == ""
        assert d.displayStateImageSel == kStateImageSel.Auto
        assert d.batteryLevel is None
        assert d.folderId == 0
        assert isinstance(d.lastChanged, datetime.datetime)
        assert isinstance(d.lastSuccessfulComm, datetime.datetime)

    def test_defaults_are_not_shared(self):
        a = RelayDevice.__create__(1, "a")
        b = RelayDevice.__create__(2, "b")
        a.ledStates.append(True)

        assert b.ledStates == []

    def test_fields_by_create(self):
        d = Device.__create__(1, "dev", pluginId=ME, model="M", batteryLevel=50)

        assert (d.pluginId, d.model, d.batteryLevel) == (ME, "M", 50)

    def test_unknown_field_raises(self):
        with pytest.raises(TypeError, match="Device has no fields named nope, zip"):
            Device.__create__(1, "dev", nope=1, zip=2)

    def test_subclass_fields(self):
        assert RelayDevice.__create__(1, "d", onState=True).onState is True
        assert DimmerDevice.__create__(1, "d", brightness=40).brightness == 40
        assert DimmerDevice.__create__(1, "d").onState is False
        assert SensorDevice.__create__(1, "d").onState is None
        assert SpeedControlDevice.__create__(1, "d").speedIndexCount == 3
        assert SprinklerDevice.__create__(1, "d").zoneNames == []
        assert MultiIODevice.__create__(1, "d").binaryOutputs == []
        with pytest.raises(TypeError):
            Device.__create__(1, "d", onState=True)

    def test_read_only_fields(self):
        d = Device.__create__(1, "dev")

        with pytest.raises(AttributeError):
            d.pluginId = "x"  # type: ignore[misc]

    def test_writable_fields_locally(self):
        d = Device.__create__(1, "dev")
        d.model = "M"
        d.configured = False
        d.displayStateId = "x"

        assert (d.model, d.configured, d.displayStateId) == ("M", False, "x")

    def test_field_doc(self):
        assert Device.model.__doc__ == "Model name string."

    def test_dict_of_device(self):
        d = RelayDevice.__create__(1, "dev", pluginId=ME)
        as_dict = dict(d)

        assert as_dict["class"] == "indigo.RelayDevice"
        assert (as_dict["id"], as_dict["name"]) == (1, "dev")
        assert as_dict["description"] == ""
        assert as_dict["remoteDisplay"] is True
        assert as_dict["pluginId"] == ME
        assert as_dict["onState"] is False


class TestThermostat:
    @pytest.mark.parametrize(
        "mode, name",
        [
            (kHvacMode.Off, "Off"),
            (kHvacMode.Heat, "Heat"),
            (kHvacMode.Cool, "Cool"),
            (kHvacMode.HeatCool, "HeatCool"),
            (kHvacMode.ProgramHeat, "ProgramHeat"),
            (kHvacMode.ProgramCool, "ProgramCool"),
            (kHvacMode.ProgramHeatCool, "ProgramHeatCool"),
        ],
    )
    def test_hvac_mode_flags(self, mode, name):
        d = ThermostatDevice.__create__(1, "t", hvacMode=mode)
        flags = {
            n for n in dir(d) if n.startswith("hvacOperationModeIs") and getattr(d, n)
        }

        assert flags == {f"hvacOperationModeIs{name}"}

    def test_fan_mode_flags(self):
        auto = ThermostatDevice.__create__(1, "t")
        on = ThermostatDevice.__create__(1, "t", fanMode=kFanMode.AlwaysOn)

        assert (auto.hvacFanModeIsAuto, auto.hvacFanModeIsAlwaysOn) == (True, False)
        assert (on.hvacFanModeIsAuto, on.hvacFanModeIsAlwaysOn) == (False, True)

    def test_running_flags_follow_states(self):
        d = ThermostatDevice.__create__(1, "t")

        assert (d.fanIsOn, d.coolIsOn, d.heatIsOn) == (False, False, False)

        d = ThermostatDevice.__create__(
            1,
            "t",
            states={
                "hvacFanIsOn": True,
                "hvacCoolerIsOn": True,
                "hvacHeaterIsOn": True,
            },
        )

        assert (d.fanIsOn, d.coolIsOn, d.heatIsOn) == (True, True, True)

    def test_input_counts(self):
        d = ThermostatDevice.__create__(
            1, "t", temperatureInputsAll=[1.0, 2.0], humidityInputsAll=[5.0]
        )

        assert (d.numTemperatureInputs, d.numHumidityInputs) == (2, 1)


# MARK: copies
class TestCopies:
    def test_lookup_returns_local_copy(self, server, dev):
        assert dev is not server
        assert dev._server_object() is server
        assert server._server_object() is server

    def test_local_changes_stay_local(self, server, dev):
        dev.states["x"] = 1
        dev.name = "changed"
        dev.model = "M"

        assert server.states == {}
        assert server.name == "dev"
        assert server.model == ""

    def test_replace_on_server_pushes_writable_fields(self, env, server, dev):
        dev.name = "new"
        dev.description = "desc"
        dev.remoteDisplay = False
        dev.configured = False
        dev.model = "M"
        dev.subModel = "S"
        dev.subType = 3
        dev.version = "1.2"
        dev.address = "AA"
        dev.displayStateId = "ignored"
        dev.states["x"] = 1
        dev._fields["batteryLevel"] = 3
        dev.replaceOnServer()

        assert (server.name, server.description, server.remoteDisplay) == (
            "new",
            "desc",
            False,
        )
        assert server.configured is False
        assert (server.model, server.subModel, server.subType) == ("M", "S", 3)
        assert (server.version, server.address) == ("1.2", "AA")
        # Read-only or not pushed by replaceOnServer
        assert server.displayStateId == ""
        assert server.states == {}
        assert server.batteryLevel is None
        assert env.devices["new"].id == server.id

    def test_replace_on_server_on_server_object(self, server):
        server.model = "M"
        server.replaceOnServer()

        assert server.model == "M"

    def test_refresh_from_server(self, env, server, dev):
        server._seed(batteryLevel=10, states={"x": 5})
        server.name = "renamed"
        dev.states["y"] = 1

        dev.refreshFromServer()

        assert dev.batteryLevel == 10
        assert dev.states == {"x": 5}
        assert dev.name == "renamed"
        assert dev._server_object() is server

    def test_refresh_from_server_on_server_object(self, server):
        server.refreshFromServer()

        assert server._server_object() is server

    def test_copy_of_copy_refers_to_server(self, server, dev):
        assert dev._copy_from_server()._server_object() is server


# MARK: seed
class TestSeed:
    def test_seeds_server_fields_and_states(self, server):
        server._seed(batteryLevel=80, states={"a": 1})
        server._seed(states={"b": 2})

        assert server.batteryLevel == 80
        assert server.states == {"a": 1, "b": 2}

    def test_seeds_read_only_subclass_fields(self, env):
        t = env.add(ThermostatDevice)
        t._seed(coolSetpoint=75.0, hvacMode=kHvacMode.Cool)

        assert t.coolSetpoint == 75.0
        assert t.hvacOperationModeIsCool is True

    def test_through_local_copy_writes_server(self, server, dev):
        dev._seed(batteryLevel=5, states={"a": 1})

        assert server.batteryLevel == 5
        assert server.states == {"a": 1}
        assert dev.batteryLevel is None
        assert dev.states == {}

    def test_unknown_field_raises(self, server, dev):
        with pytest.raises(TypeError, match="Device has no fields named nope"):
            dev._seed(nope=1)

    def test_does_not_share_values(self, server):
        states = {"a": [1]}
        server._seed(states=states)
        states["a"].append(2)

        assert server.states == {"a": [1]}


# MARK: states
class TestUpdateStates:
    def test_updates_server_and_caller(self, server, dev):
        dev.updateStateOnServer("onOffState", True)

        assert server.states == {"onOffState": True}
        assert dev.states == {"onOffState": True}

    def test_other_copies_are_stale_until_refresh(self, env, server, dev):
        other = env.devices[server.id]
        dev.updateStateOnServer("a", 1)

        assert other.states == {}
        other.refreshFromServer()
        assert other.states == {"a": 1}

    def test_on_server_object(self, server):
        server.updateStateOnServer("a", 1)

        assert server.states == {"a": 1}

    def test_ui_value(self, server, dev):
        dev.updateStateOnServer("temp", 21.5, uiValue="21.5 C")

        assert server.states == {"temp": 21.5, "temp.ui": "21.5 C"}
        assert dev.states == server.states

    def test_ui_value_cleared_by_update_without_one(self, server, dev):
        dev.updateStateOnServer("temp", 21.5, uiValue="21.5 C")
        dev.updateStateOnServer("temp", 22)

        assert server.states == {"temp": 22}

    def test_decimal_places_round_and_format(self, server, dev):
        dev.updateStateOnServer("temp", 21.5678, decimalPlaces=1)

        assert server.states == {"temp": 21.6, "temp.ui": "21.6"}

    def test_decimal_places_keep_given_ui_value(self, server, dev):
        dev.updateStateOnServer("temp", 21.5678, uiValue="warm", decimalPlaces=2)

        assert server.states == {"temp": 21.57, "temp.ui": "warm"}

    def test_decimal_places_ignored_for_other_types(self, server, dev):
        dev.updateStateOnServer("n", 3, decimalPlaces=2)
        dev.updateStateOnServer("s", "text", decimalPlaces=2)

        assert server.states == {"n": 3, "s": "text"}

    def test_clears_error_state_by_default(self, server, dev):
        dev.setErrorStateOnServer("bad")
        dev.updateStateOnServer("a", 1)

        assert server.errorState == ""
        assert dev.errorState == ""

    def test_keeps_error_state_on_request(self, server, dev):
        dev.setErrorStateOnServer("bad")
        dev.updateStateOnServer("a", 1, clearErrorState=False)

        assert server.errorState == "bad"
        assert dev.errorState == "bad"

    def test_last_changed_only_when_value_changes(self, server, dev):
        server._seed(states={"a": 1})
        old = datetime.datetime(2000, 1, 1)
        server._fields["lastChanged"] = old
        dev.refreshFromServer()

        dev.updateStateOnServer("a", 1)
        assert server.lastChanged == old

        dev.updateStateOnServer("a", 2)
        assert server.lastChanged > old
        assert dev.lastChanged == server.lastChanged

        server._fields["lastChanged"] = old
        dev.updateStateOnServer("new", 2)
        assert server.lastChanged > old

    def test_update_states(self, server, dev):
        dev.updateStatesOnServer(
            [
                {"key": "a", "value": 1},
                {"key": "b", "value": 2.345, "decimalPlaces": 1, "uiValue": "two"},
                Dict({"key": "c", "value": 3}),
            ]
        )

        assert server.states == {
            "a": 1,
            "b": 2.3,
            "b.ui": "two",
            "c": 3,
        }
        assert dev.states == server.states

    def test_set_error_state(self, server, dev):
        dev.setErrorStateOnServer("broken")

        assert server.errorState == "broken"
        assert dev.errorState == "broken"

        dev.setErrorStateOnServer(None)

        assert server.errorState == ""
        assert dev.errorState == ""

        dev.setErrorStateOnServer("broken")
        dev.setErrorStateOnServer("")

        assert server.errorState == ""

    def test_state_image(self, server, dev):
        dev.updateStateImageOnServer(kStateImageSel.PowerOn)

        assert server.displayStateImageSel == kStateImageSel.PowerOn
        assert dev.displayStateImageSel == kStateImageSel.PowerOn

    def test_time_stamp(self, server, dev):
        old = datetime.datetime(2000, 1, 1)
        server._fields["lastSuccessfulComm"] = old
        dev.updateTimeStampOnServer()

        assert server.lastSuccessfulComm > old
        assert dev.lastSuccessfulComm == server.lastSuccessfulComm

    def test_state_list_or_display_state_id_changed(self, server, dev):
        dev.displayStateId = "temp"

        assert server.displayStateId == ""

        dev.stateListOrDisplayStateIdChanged()

        assert server.displayStateId == "temp"


class TestDisplayState:
    def test_raw_and_ui(self, server, dev):
        dev.displayStateId = "temp"
        dev.stateListOrDisplayStateIdChanged()
        dev.updateStateOnServer("temp", 20.5, uiValue="20.5 C")

        assert dev.displayStateValRaw == 20.5
        assert dev.displayStateValUi == "20.5 C"

    def test_ui_falls_back_to_the_raw_value(self, server, dev):
        dev.displayStateId = "on"
        dev.updateStateOnServer("on", True)
        assert dev.displayStateValUi == "true"

        dev.updateStateOnServer("on", 5)
        assert dev.displayStateValUi == "5"

    def test_no_display_state(self, dev):
        assert dev.displayStateValRaw is None
        assert dev.displayStateValUi == ""


# MARK: props
class TestProps:
    def test_plugin_props_are_scoped_by_active_plugin(self, env, server, dev):
        dev.replacePluginPropsOnServer({"k": "v"})

        assert server.globalProps == {ME: {"k": "v"}}
        assert dev.pluginProps == {"k": "v"}
        assert env.devices[server.id].pluginProps == {"k": "v"}

        env.plugin_id = OTHER

        assert env.devices[server.id].pluginProps == {}
        assert env.devices[server.id].ownerProps == {"k": "v"}

    def test_owner_props_use_the_owning_plugin(self, env):
        mine = env.add(pluginId=OTHER)
        mine._set_plugin_props(OTHER, {"o": 1})

        assert env.devices[mine.id].ownerProps == {"o": 1}
        assert env.devices[mine.id].pluginProps == {}

    def test_replace_writes_the_active_plugin_namespace(self, env, server, dev):
        env.plugin_id = OTHER
        dev.replacePluginPropsOnServer({"mine": 1})
        server._set_plugin_props(ME, {"owner": 1})

        assert server.globalProps == {OTHER: {"mine": 1}, ME: {"owner": 1}}

    def test_props_are_copies(self, server, dev):
        dev.replacePluginPropsOnServer({"k": [1]})
        props = dev.pluginProps
        props["k"].append(2)
        props["new"] = 1
        owner = dev.ownerProps
        owner["new"] = 1

        assert dev.pluginProps == {"k": [1]}
        assert server.globalProps == {ME: {"k": [1]}}

    def test_replace_copies_the_given_props(self, server, dev):
        props = {"k": [1]}
        dev.replacePluginPropsOnServer(props)
        props["k"].append(2)

        assert dev.pluginProps == {"k": [1]}
        assert server.pluginProps == {"k": [1]}

    def test_replace_plugin_props_on_server_object(self, env, server):
        server.replacePluginPropsOnServer({"k": 1})

        assert server.pluginProps == {"k": 1}

    def test_unbound_device_has_no_props(self):
        assert Device.__create__(1, "d").pluginProps == {}

    def test_shared_props(self, server, dev):
        dev.replaceSharedPropsOnServer({"s": [1]})
        shared = dev.sharedProps
        shared["s"].append(2)

        assert server.sharedProps == {"s": [1]}
        assert dev.sharedProps == {"s": [1]}
        assert isinstance(dev.sharedProps, Dict)


# MARK: ownership
class TestOwnership:
    """Messages checked on a real server, from a script that doesn't own the device"""

    @pytest.fixture(params=["local", "server"])
    def mine(self, request, env, server, dev) -> Device:
        return dev if request.param == "local" else server

    @pytest.fixture(params=["local", "server"])
    def theirs(self, request, env) -> Device:
        server = env.add(pluginId=OTHER, deviceTypeId="thing")
        return env.devices[server.id] if request.param == "local" else server

    @pytest.mark.parametrize(
        "field, value, exception, message",
        [
            ("model", "M", TypeError, "model name updating of devices is private"),
            (
                "subModel",
                "S",
                TypeError,
                "sub-type name updating of devices is private",
            ),
            ("subType", 3, TypeError, "sub-type name updating of devices is private"),
            (
                "version",
                "1.0",
                AttributeError,
                'the attribute "version" is read-only on this instance',
            ),
            (
                "address",
                "AA",
                AttributeError,
                'the attribute "address" is read-only on this instance',
            ),
        ],
    )
    def test_fields(self, mine, theirs, field, value, exception, message):
        with pytest.raises(exception) as error:
            setattr(theirs, field, value)

        assert str(error.value) == message
        assert getattr(theirs, field) != value
        assert getattr(theirs._server_object(), field) != value

        setattr(mine, field, value)

        assert getattr(mine, field) == value

    def test_other_fields_can_still_be_set(self, theirs):
        theirs.configured = False
        theirs.displayStateId = "x"

        assert theirs.configured is False

    def test_owner_pushes_the_fields(self, env, server, dev):
        dev.model = "M"
        dev.version = "1"
        dev.replaceOnServer()

        assert (server.model, server.version) == ("M", "1")

    def test_replace_on_server_does_not_need_the_setters(self, theirs):
        theirs._fields["model"] = "M"
        theirs.name = "renamed"
        theirs.replaceOnServer()

        assert theirs._server_object().model == "M"
        assert theirs._server_object().name == "renamed"

    @pytest.mark.parametrize("kwargs", [{}, {"decimalPlaces": 1}, {"uiValue": "one"}])
    def test_update_state(self, mine, theirs, kwargs):
        with pytest.raises(TypeError) as error:
            theirs.updateStateOnServer("a", 1.23, **kwargs)

        assert str(error.value) == "state value updating of plugin devices is private"
        assert theirs.states == {}
        assert theirs._server_object().states == {}

        mine.updateStateOnServer("a", 1.23, **kwargs)

        assert mine.states["a"] in (1.23, 1.2)

    def test_update_states(self, mine, theirs):
        with pytest.raises(
            TypeError, match="state value updating of plugin devices is private"
        ):
            theirs.updateStatesOnServer([{"key": "a", "value": 1}])

        assert theirs._server_object().states == {}

        mine.updateStatesOnServer([{"key": "a", "value": 1}])

        assert mine._server_object().states == {"a": 1}

    def test_non_owner_changes_nothing(self, theirs):
        theirs._seed(errorState="bad")

        with pytest.raises(TypeError):
            theirs.updateStateOnServer("a", 1)

        assert theirs._server_object().errorState == "bad"
        assert theirs._server_object().states == {}

    def test_the_mock_itself_is_not_checked(self, theirs):
        theirs._seed(model="M", batteryLevel=5, states={"a": 1})
        theirs.refreshFromServer()

        assert (theirs.model, theirs.batteryLevel, theirs.states) == ("M", 5, {"a": 1})

    def test_follows_the_active_plugin(self, env, server):
        env.plugin_id = OTHER

        with pytest.raises(TypeError):
            env.devices[server.id].updateStateOnServer("a", 1)

        env.plugin_id = ME
        env.devices[server.id].updateStateOnServer("a", 1)

    def test_unbound_device_counts_as_owned(self):
        dev = Device.__create__(1, "dev", pluginId=ME)
        dev.model = "M"
        dev.updateStateOnServer("a", 1)

        assert (dev.model, dev.states) == ("M", {"a": 1})

    def test_device_without_a_plugin_id_counts_as_owned(self, env):
        dev = env.devices[env.add(pluginId="").id]
        dev.model = "M"
        dev.updateStatesOnServer([{"key": "a", "value": 1}])

        assert (dev.model, dev.states) == ("M", {"a": 1})
