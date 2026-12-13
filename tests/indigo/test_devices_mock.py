from pytest_indigo.indigo.device.models import Device


def test_devices_self_filter_follows_active_plugin(indigo):
    indigo.devices._add(Device.__create__(1, "a", pluginId="com.pytest-indigo.plugin"))
    indigo.devices._add(Device.__create__(2, "b", pluginId="other"))

    assert indigo.devices.keys("self") == [1]

    indigo.activePlugin.pluginId = "other"

    assert indigo.devices.keys("self") == [2]
