import pytest

from pytest_indigo.exceptions import NotImplementedException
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
from pytest_indigo.indigo.ids import IndigoIds
from pytest_indigo.indigo.variable.collection import VariableList

ME = "com.example.me"
OTHER = "com.example.other"


@pytest.fixture()
def ids() -> IndigoIds:
    return IndigoIds()


@pytest.fixture()
def devices(ids) -> DeviceList:
    return DeviceList(ids=ids, active_plugin_id=lambda: ME)


def add(devices: DeviceList, name, cls=Device, **kwargs) -> Device:
    dev = cls.__create__(next(devices._ids), name, **kwargs)
    devices._add(dev)
    return dev


class TestDeviceFields:
    def test_defaults(self):
        dev = Device.__create__(1, "dev")

        assert dev.pluginId == ""
        assert dev.deviceTypeId == ""
        assert dev.enabled is True

    def test_set_on_create(self):
        dev = RelayDevice.__create__(
            1, "dev", pluginId=ME, deviceTypeId="relay", enabled=False
        )

        assert isinstance(dev, RelayDevice)
        assert (dev.pluginId, dev.deviceTypeId, dev.enabled) == (ME, "relay", False)
        assert dev._copy_from_server().pluginId == ME


class TestLookup:
    def test_by_id_name_and_device(self, devices):
        dev = add(devices, "lamp")

        assert devices[dev.id].id == dev.id
        assert devices["lamp"].id == dev.id
        assert devices[dev].id == dev.id
        assert devices[dev.id] is not dev

    def test_missing(self, devices):
        with pytest.raises(KeyError, match="key id 9 not found in database"):
            devices[9]

    def test_get(self, devices):
        dev = add(devices, "lamp")

        assert devices.get(dev.id).name == "lamp"
        assert devices.get(99) is None
        assert devices.get("nope", 5) == 5

    def test_contains_len_has_key(self, devices):
        dev = add(devices, "lamp")

        assert dev.id in devices
        assert "lamp" in devices
        assert dev in devices
        assert 99 not in devices
        assert devices.has_key("lamp")
        assert len(devices) == 1
        assert devices.len() == 1

    def test_get_name_and_id(self, devices):
        dev = add(devices, "lamp")

        assert devices.getName(dev.id) == "lamp"
        assert devices.getName(99) == ""
        assert devices.getId("lamp") == dev.id
        assert devices.getId("nope") == 0

    def test_iter_yields_values_and_copies(self, devices):
        dev = add(devices, "lamp")

        assert [d.id for d in devices] == [dev.id]
        (copy,) = devices.iter()
        assert copy is not dev
        assert [d.id for d in devices.itervalues()] == [dev.id]
        assert list(devices.iterkeys()) == [dev.id]
        assert devices.keys() == [dev.id]


class TestFilters:
    @pytest.fixture()
    def populated(self, devices):
        return {
            "mine_relay": add(devices, "a", RelayDevice, pluginId=ME, deviceTypeId="r"),
            "mine_off": add(
                devices, "b", DimmerDevice, pluginId=ME, deviceTypeId="d", enabled=False
            ),
            "other": add(devices, "c", SensorDevice, pluginId=OTHER, deviceTypeId="s"),
            "speed": add(devices, "d", SpeedControlDevice),
            "thermo": add(devices, "e", ThermostatDevice),
            "sprinkler": add(devices, "f", SprinklerDevice),
            "io": add(devices, "g", MultiIODevice),
            "plain": add(devices, "h"),
            "enabled_type": add(devices, "i", pluginId=ME, deviceTypeId="enabled"),
        }

    def ids_for(self, devices, filter):
        found = sorted(d.id for d in devices.iter(filter))
        # Every variant must agree
        assert found == sorted(devices.keys(filter))
        assert found == sorted(devices.iterkeys(filter))
        assert found == sorted(d.id for d in devices.itervalues(filter))
        assert devices.len(filter) == len(found)
        return found

    @pytest.mark.parametrize(
        "filter, expected",
        [
            (
                "",
                [
                    "mine_relay",
                    "mine_off",
                    "other",
                    "speed",
                    "thermo",
                    "sprinkler",
                    "io",
                    "plain",
                    "enabled_type",
                ],
            ),
            ("self", ["mine_relay", "mine_off", "enabled_type"]),
            # "enabled" is a device type ID, not a keyword
            ("self.enabled", ["enabled_type"]),
            ("self.r", ["mine_relay"]),
            ("self.d", ["mine_off"]),
            ("self.nope", []),
            (OTHER, ["other"]),
            (f"{OTHER}.s", ["other"]),
            (f"{OTHER}.r", []),
            ("com.unknown", []),
            ("indigo.relay", ["mine_relay"]),
            ("indigo.dimmer", ["mine_off"]),
            ("indigo.sensor", ["other"]),
            ("indigo.speedcontrol", ["speed"]),
            ("indigo.thermostat", ["thermo"]),
            ("indigo.sprinkler", ["sprinkler"]),
            ("indigo.iodevice", ["io"]),
        ],
    )
    def test_filter(self, devices, populated, filter, expected):
        assert self.ids_for(devices, filter) == sorted(
            populated[name].id for name in expected
        )

    @pytest.mark.parametrize(
        "filter", ["indigo.insteon", "indigo.dimmer, indigo.relay", "a,b"]
    )
    def test_unsupported_filter_raises(self, devices, populated, filter):
        with pytest.raises(NotImplementedException, match=filter):
            devices.iter(filter)
        with pytest.raises(NotImplementedException, match=filter):
            devices.keys(filter)
        with pytest.raises(NotImplementedException, match=filter):
            devices.len(filter)

    def test_unsupported_filter_raises_when_empty(self, devices):
        with pytest.raises(NotImplementedException, match="indigo.zwave"):
            devices.iter("indigo.zwave")


class TestOtherCollections:
    def test_unsupported_filter_names_the_filter(self, ids):
        variables = VariableList(ids=ids)

        with pytest.raises(NotImplementedException, match="'self'"):
            variables.iter("self")

    def test_empty_filter_ok(self, ids):
        assert VariableList(ids=ids).keys("") == []

    def test_folders_filter(self, ids):
        variables = VariableList(ids=ids)
        variables.folders.create("f")

        assert variables.folders.keys() == [1]
        with pytest.raises(NotImplementedException, match="'x'"):
            variables.folders.keys("x")

    def test_subscribe_to_changes(self, ids):
        variables = VariableList(ids=ids)

        assert variables._subscribed_to_changes is False
        variables.subscribeToChanges()
        assert variables._subscribed_to_changes is True


def test_iter_dunder_yields_copies(devices):
    dev = add(devices, "lamp")

    for item in devices:
        item.name = "UPDATED"

    assert devices._elements[dev.id].name == "lamp"
