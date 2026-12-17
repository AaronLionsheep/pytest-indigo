import pytest

from pytest_indigo.exceptions import ApiVersionException
from pytest_indigo.indigo.device.models import Device, SensorDevice, SprinklerDevice
from pytest_indigo.indigo.enums import kStateImageSel


def add(indigo, cls=Device, **fields):
    dev = cls.__create__(next(indigo.ids), "dev", **fields)
    indigo.devices._add(dev)
    return indigo.devices[dev.id]


@pytest.mark.indigo_api_version("1.5")
class TestOldApi:
    def test_internal_code_keeps_working(self, indigo):
        dev = add(indigo, SensorDevice)
        server = dev._server_object()

        dev._seed(batteryLevel=5, sensorValue=1.5, states={"a": 1})
        dev.updateStateOnServer("a", 2)
        dev.updateStatesOnServer(
            [{"key": "a", "value": 3, "uiValue": "three", "decimalPlaces": 1}]
        )
        dev._fields["displayStateId"] = "a"
        dev.stateListOrDisplayStateIdChanged()
        dev.setErrorStateOnServer("bad")
        dev.replaceOnServer()
        dev.replacePluginPropsOnServer({"k": 1})
        dev.refreshFromServer()
        copy = dev._copy_from_server()

        assert server._fields["displayStateId"] == "a"
        assert server._fields["batteryLevel"] == 5
        assert server.states["a.ui"] == "three"
        assert copy.states["a"] == 3
        assert list(indigo.devices.iter()) != []
        assert indigo.devices.keys() == [dev.id]

    @pytest.mark.parametrize(
        "member",
        [
            "batteryLevel",
            "energyCurLevel",
            "energyAccumTotal",
            "energyAccumBaseTime",
            "energyAccumTimeDelta",
            "displayStateId",
            "displayStateValRaw",
            "displayStateValUi",
            "displayStateImageSel",
        ],
    )
    def test_device_properties(self, indigo, member):
        dev = add(indigo)

        with pytest.raises(ApiVersionException, match=member):
            getattr(dev, member)

    def test_setting_a_gated_property(self, indigo):
        dev = add(indigo)

        with pytest.raises(ApiVersionException, match="displayStateId"):
            dev.displayStateId = "x"

    @pytest.mark.parametrize(
        "member",
        ["sensorValue", "allowOnStateChange", "allowSensorValueChange"],
    )
    def test_sensor_properties(self, indigo, member):
        with pytest.raises(ApiVersionException, match=member):
            getattr(add(indigo, SensorDevice), member)

    @pytest.mark.parametrize(
        "member",
        ["zoneEnableList", "pausedScheduleZone", "pausedScheduleRemainingZoneDuration"],
    )
    def test_sprinkler_properties(self, indigo, member):
        with pytest.raises(ApiVersionException, match=member):
            getattr(add(indigo, SprinklerDevice), member)

    def test_methods(self, indigo):
        dev = add(indigo)

        with pytest.raises(ApiVersionException, match="updateTimeStampOnServer"):
            dev.updateTimeStampOnServer()
        with pytest.raises(ApiVersionException, match="updateStateImageOnServer"):
            dev.updateStateImageOnServer(kStateImageSel.Auto)
        with pytest.raises(ApiVersionException, match="replaceSharedPropsOnServer"):
            dev.replaceSharedPropsOnServer({})
        with pytest.raises(ApiVersionException, match="__iter__"):
            dict(dev)

    def test_ui_value_parameter(self, indigo):
        dev = add(indigo)

        with pytest.raises(ApiVersionException, match="uiValue"):
            dev.updateStateOnServer("a", 1, "ui")
        with pytest.raises(ApiVersionException, match="uiValue"):
            dev.updateStateOnServer("a", 1, uiValue="ui")

        dev.updateStateOnServer("a", 1, decimalPlaces=1)

    def test_gates_are_recorded_on_the_getter(self):
        gate = Device.batteryLevel.fget.__pytest_indigo_min_api__

        assert gate == {"function": "1.9", "params": {}}
        assert Device.batteryLevel.name == "batteryLevel"
        assert Device.batteryLevel.default() is None


@pytest.mark.indigo_api_version("1.9")
def test_gate_opens_at_the_version(indigo):
    dev = add(indigo, batteryLevel=9)

    assert dev.batteryLevel == 9
    with pytest.raises(ApiVersionException):
        _ = dev.energyAccumTimeDelta


def test_everything_is_available_on_the_current_api(indigo):
    dev = add(indigo, SensorDevice, batteryLevel=3)
    dev.updateStateOnServer("a", 1, uiValue="one")
    dev.updateStateImageOnServer(kStateImageSel.Auto)
    dev.updateTimeStampOnServer()
    dev.replaceSharedPropsOnServer({"a": 1})

    assert dev.batteryLevel == 3
    assert dev.displayStateValUi == ""
    assert dict(dev)["batteryLevel"] == 3
    assert dev.sensorValue is None
