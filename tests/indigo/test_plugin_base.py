import logging
import threading
import time
from types import SimpleNamespace

import pytest

from pytest_indigo import IndigoMock
from pytest_indigo.indigo import Dict, IndigoLogger, PluginBase
from pytest_indigo.indigo.trigger.models import PluginEventTrigger


@pytest.fixture()
def plugin(indigo: IndigoMock) -> PluginBase:
    return PluginBase("com.example.pytest", "Pytest", "1.0.0", Dict({"key": "value"}))


# MARK: __init__()
class TestInit:
    def test_attributes(self, plugin: PluginBase):
        assert plugin.plugin_id == plugin.pluginId == "com.example.pytest"
        assert plugin.plugin_display_name == plugin.pluginDisplayName == "Pytest"
        assert plugin.plugin_version == plugin.pluginVersion == "1.0.0"
        assert plugin.plugin_prefs == {"key": "value"}
        assert plugin.pluginPrefs is plugin.plugin_prefs

    def test_stop_thread(self, plugin: PluginBase):
        assert plugin.stop_thread is False
        assert plugin.stopThread is False


# MARK: Logging
class TestLogging:
    def test_logger_is_indigo_logger(self, plugin: PluginBase):
        assert isinstance(plugin.logger, IndigoLogger)

    def test_indigo_log_handler_level(self, plugin: PluginBase):
        assert plugin.indigo_log_handler.level == logging.INFO

    def test_plugin_file_handler_level(self, plugin: PluginBase):
        assert plugin.plugin_file_handler.level == logging.THREADDEBUG  # type: ignore[attr-defined]

    def test_replaces_previous_handlers(self, indigo: IndigoMock, plugin: PluginBase):
        other = PluginBase("com.example.other", "Other", "1.0.0", Dict())

        assert other.logger.handlers == [
            other.indigo_log_handler,
            other.plugin_file_handler,
        ]

    def test_logs_to_indigo_server(
        self, indigo: IndigoMock, plugin: PluginBase, monkeypatch
    ):
        entries = []
        monkeypatch.setattr(
            indigo.server, "log", lambda **kwargs: entries.append(kwargs)
        )

        plugin.logger.info("Hello")

        assert entries == [
            {"message": "Hello", "type": "Pytest", "level": logging.INFO}
        ]

    def test_threaddebug(self, plugin: PluginBase, caplog):
        with caplog.at_level(logging.THREADDEBUG, logger="Plugin"):  # type: ignore[attr-defined]
            plugin.logger.threaddebug("Hello")

        assert [(r.levelname, r.message) for r in caplog.records] == [
            ("THREADDEBUG", "Hello")
        ]

    def test_threaddebug_disabled(self, plugin: PluginBase, caplog):
        plugin.logger.setLevel(logging.DEBUG)

        with caplog.at_level(logging.THREADDEBUG):  # type: ignore[attr-defined]
            plugin.logger.threaddebug("Hello")

        assert caplog.records == []


# MARK: debug
class TestDebug:
    def test_default(self, plugin: PluginBase):
        assert plugin.debug is False

    def test_enable(self, plugin: PluginBase):
        plugin.debug = True

        assert plugin.debug is True
        assert plugin.indigo_log_handler.level == logging.DEBUG

    def test_disable(self, plugin: PluginBase):
        plugin.debug = True
        plugin.debug = False

        assert plugin.debug is False
        assert plugin.indigo_log_handler.level == logging.INFO


# MARK: Plugin preferences UI
class TestPrefsConfigUi:
    def test_get_prefs_config_ui_values(self, plugin: PluginBase):
        values_dict, errors = plugin.get_prefs_config_ui_values()

        assert values_dict is plugin.plugin_prefs
        assert isinstance(errors, Dict)
        assert errors == {}

    def test_validate_prefs_config_ui(self, plugin: PluginBase):
        values_dict = Dict({"key": "value"})

        assert plugin.validate_prefs_config_ui(values_dict) == (True, values_dict)

    def test_closed_prefs_config_ui(self, plugin: PluginBase):
        assert plugin.closed_prefs_config_ui(Dict(), userCancelled=False) is None

    @pytest.mark.parametrize(
        ("camel_case", "snake_case"),
        [
            ("getPrefsConfigUiValues", "get_prefs_config_ui_values"),
            ("validatePrefsConfigUi", "validate_prefs_config_ui"),
            ("closedPrefsConfigUi", "closed_prefs_config_ui"),
        ],
    )
    def test_camel_case_aliases(self, camel_case, snake_case):
        assert getattr(PluginBase, camel_case) is getattr(PluginBase, snake_case)

    def test_aliases_bound_to_base_implementation(self, indigo: IndigoMock):
        """Like Indigo, overriding the snake_case method does not change the camelCase alias"""

        class Plugin(indigo.PluginBase):
            def get_prefs_config_ui_values(self):
                return Dict({"overridden": True}), Dict()

        plugin = Plugin("com.example.pytest", "Pytest", "1.0.0", Dict())

        assert plugin.get_prefs_config_ui_values()[0] == {"overridden": True}
        assert plugin.getPrefsConfigUiValues()[0] == {}


# MARK: activePlugin
class TestActivePlugin:
    def test_default(self, indigo: IndigoMock):
        assert isinstance(indigo.activePlugin, PluginBase)

    def test_reset_restores_default(self, indigo: IndigoMock, plugin: PluginBase):
        indigo.activePlugin = plugin
        indigo.reset()

        assert isinstance(indigo.activePlugin, PluginBase)
        assert indigo.activePlugin is not plugin


# MARK: Callbacks
PLUGIN_ID = "com.example.pytest"


def device(
    pluginId: str = PLUGIN_ID,
    deviceTypeId: str = "relay",
    configured: bool = True,
    enabled: bool = True,
    pluginProps: dict | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        pluginId=pluginId,
        deviceTypeId=deviceTypeId,
        configured=configured,
        enabled=enabled,
        pluginProps=pluginProps or {},
    )


class FakeTrigger(PluginEventTrigger):
    """A plugin trigger whose properties are plain values, since the mock's raise NotImplementedException."""

    pluginId = pluginTypeId = configured = enabled = pluginProps = None  # type: ignore[assignment]

    def __init__(
        self,
        pluginId: str = PLUGIN_ID,
        pluginTypeId: str = "event",
        configured: bool = True,
        enabled: bool = True,
        pluginProps: dict | None = None,
    ):
        self.pluginId = pluginId
        self.pluginTypeId = pluginTypeId
        self.configured = configured
        self.enabled = enabled
        self.pluginProps = pluginProps or {}


class Recorder(PluginBase):
    """Records the calls Indigo's callbacks dispatch to."""

    def __init__(self):
        super().__init__(PLUGIN_ID, "Pytest", "1.0.0", Dict())
        self.calls: list[tuple] = []

    def deviceStartComm(self, device):
        self.calls.append(("start", device))

    def deviceStopComm(self, device):
        self.calls.append(("stop", device))

    def triggerStartProcessing(self, trigger):
        self.calls.append(("start", trigger))

    def triggerStopProcessing(self, trigger):
        self.calls.append(("stop", trigger))


@pytest.fixture()
def recorder(indigo: IndigoMock) -> Recorder:
    return Recorder()


class TestConcurrentThread:
    def test_stop_concurrent_thread(self, plugin: PluginBase, caplog):
        with caplog.at_level(logging.DEBUG, logger="Plugin"):
            plugin.stop_concurrent_thread()

        assert plugin.stop_thread is plugin.stopThread is True
        assert "stop_concurrent_thread called" in caplog.messages

    def test_sleep(self, plugin: PluginBase):
        start = time.monotonic()
        plugin.sleep(0.05)

        assert time.monotonic() - start >= 0.05

    @pytest.mark.parametrize("seconds", [0, -1])
    def test_sleep_without_time_returns(self, plugin: PluginBase, seconds):
        assert plugin.sleep(seconds) is None

    @pytest.mark.parametrize("seconds", [0, 1])
    def test_sleep_after_stop_raises(self, plugin: PluginBase, seconds):
        plugin.stop_concurrent_thread()

        with pytest.raises(PluginBase.StopThread):
            plugin.sleep(seconds)

    def test_stop_wakes_sleep(self, plugin: PluginBase):
        timer = threading.Timer(0.05, plugin.stopConcurrentThread)
        timer.start()
        start = time.monotonic()

        with pytest.raises(PluginBase.StopThread):
            plugin.sleep(10)

        assert time.monotonic() - start < 5
        timer.join()


class TestDevices:
    def test_type_dicts(self, plugin: PluginBase):
        for snake_case, camel_case in [
            ("devices_type_dict", "devicesTypeDict"),
            ("events_type_dict", "eventsTypeDict"),
            ("actions_type_dict", "actionsTypeDict"),
        ]:
            assert getattr(plugin, snake_case) == {}
            assert getattr(plugin, camel_case) is getattr(plugin, snake_case)

    def test_created_starts_comm(self, recorder: Recorder):
        dev = device()
        recorder.device_created(dev)

        assert recorder.calls == [("start", dev)]

    @pytest.mark.parametrize(
        "dev",
        [
            device(pluginId="com.example.other"),
            device(configured=False),
            device(enabled=False),
        ],
    )
    def test_created_ignores(self, recorder: Recorder, dev):
        recorder.device_created(dev)
        recorder.device_deleted(dev)

        assert recorder.calls == []

    def test_deleted_stops_comm(self, recorder: Recorder):
        dev = device()
        recorder.device_deleted(dev)

        assert recorder.calls == [("stop", dev)]

    @pytest.mark.parametrize(
        "new",
        [
            device(deviceTypeId="dimmer"),
            device(pluginProps={"address": "2"}),
        ],
    )
    def test_updated_restarts_comm(self, recorder: Recorder, new):
        orig = device(pluginProps={"address": "1"} if new.pluginProps else {})
        recorder.device_updated(orig, new)

        assert recorder.calls == [("stop", orig), ("start", new)]

    def test_updated_without_comm_change(self, recorder: Recorder):
        recorder.device_updated(device(), device())

        assert recorder.calls == []

    def test_updated_unconfigured_device(self, recorder: Recorder):
        recorder.device_updated(
            device(configured=False, enabled=False), device(configured=False)
        )

        assert recorder.calls == []

    def test_updated_disabled(self, recorder: Recorder):
        orig, new = device(), device(enabled=False)
        recorder.device_updated(orig, new)

        assert recorder.calls == [("stop", orig)]

    def test_updated_moved_from_another_plugin(self, recorder: Recorder):
        orig, new = device(pluginId="com.example.other"), device()
        recorder.device_updated(orig, new)

        assert recorder.calls == [("start", new)]

    def test_updated_other_plugin(self, recorder: Recorder):
        other = "com.example.other"
        recorder.device_updated(
            device(pluginId=other), device(pluginId=other, deviceTypeId="dimmer")
        )

        assert recorder.calls == []

    def test_did_device_comm_property_change(self, plugin: PluginBase):
        assert plugin.did_device_comm_property_change(
            device(pluginProps={"a": 1}), device(pluginProps={"a": 2})
        )
        assert not plugin.didDeviceCommPropertyChange(device(), device())

    def test_config_ui(self, plugin: PluginBase):
        props = Dict({"address": "1"})

        values, errors = plugin.get_device_config_ui_values(props, "relay", 1)
        assert values is props
        assert isinstance(errors, Dict)
        assert errors == {}
        assert plugin.validate_device_config_ui(props, "relay", 1) == (True, props)
        assert plugin.closed_device_config_ui(props, False, "relay", 1) is None

    def test_state_list_and_display_state(self, plugin: PluginBase):
        states = [Dict({"Key": "onOffState"})]
        plugin.devices_type_dict["relay"] = Dict(
            {"States": states, "DisplayStateId": "onOffState"}
        )

        assert plugin.get_device_state_list(device()) == states
        assert plugin.get_device_display_state_id(device()) == "onOffState"

    def test_state_list_and_display_state_of_unknown_type(self, plugin: PluginBase):
        assert plugin.get_device_state_list(device()) is None
        assert plugin.get_device_display_state_id(device()) is None


class TestDispatch:
    def test_snake_case_override(self, indigo: IndigoMock):
        class Plugin(PluginBase):
            def device_start_comm(self, device):
                self.started = device

        plugin = Plugin(PLUGIN_ID, "Pytest", "1.0.0", Dict())
        dev = device()
        plugin.device_created(dev)

        assert plugin.started is dev

    def test_camel_case_override(self, recorder: Recorder):
        dev = device()
        recorder.deviceCreated(dev)

        assert recorder.calls == [("start", dev)]

    def test_no_override(self, plugin: PluginBase):
        assert plugin.device_created(device(pluginId=PLUGIN_ID)) is None


class TestActions:
    def test_config_ui(self, plugin: PluginBase):
        props = Dict({"level": 50})

        values, errors = plugin.get_action_config_ui_values(props, "dim", 1)
        assert values is props
        assert isinstance(errors, Dict)
        assert errors == {}
        assert plugin.validate_action_config_ui(props, "dim", 1) == (True, props)
        assert plugin.closed_action_config_ui(props, True, "dim", 1) is None

    def test_menu_action_config_ui_values(self, plugin: PluginBase):
        values, errors = plugin.get_menu_action_config_ui_values("menu")

        assert isinstance(values, Dict)
        assert isinstance(errors, Dict)
        assert values == errors == {}


class TestTriggers:
    def test_created_starts_processing(self, recorder: Recorder):
        trigger = FakeTrigger()
        recorder.trigger_created(trigger)

        assert recorder.calls == [("start", trigger)]

    @pytest.mark.parametrize(
        "trigger",
        [
            FakeTrigger(pluginId="com.example.other"),
            FakeTrigger(configured=False),
            FakeTrigger(enabled=False),
            SimpleNamespace(configured=True, enabled=True),
        ],
    )
    def test_created_ignores(self, recorder: Recorder, trigger):
        recorder.trigger_created(trigger)
        recorder.trigger_deleted(trigger)

        assert recorder.calls == []

    def test_deleted_stops_processing(self, recorder: Recorder):
        trigger = FakeTrigger()
        recorder.trigger_deleted(trigger)

        assert recorder.calls == [("stop", trigger)]

    @pytest.mark.parametrize(
        "new",
        [
            FakeTrigger(pluginTypeId="other"),
            FakeTrigger(pluginProps={"a": 2}),
        ],
    )
    def test_updated_restarts_processing(self, recorder: Recorder, new):
        orig = FakeTrigger(pluginProps={"a": 1} if new.pluginProps else {})
        recorder.trigger_updated(orig, new)

        assert recorder.calls == [("stop", orig), ("start", new)]

    def test_updated_without_change(self, recorder: Recorder):
        recorder.trigger_updated(FakeTrigger(), FakeTrigger())

        assert recorder.calls == []

    def test_updated_unconfigured_trigger(self, recorder: Recorder):
        recorder.trigger_updated(
            FakeTrigger(configured=False, enabled=False), FakeTrigger(configured=False)
        )

        assert recorder.calls == []

    def test_updated_disabled(self, recorder: Recorder):
        orig, new = FakeTrigger(), FakeTrigger(enabled=False)
        recorder.trigger_updated(orig, new)

        assert recorder.calls == [("stop", orig)]

    def test_updated_moved_from_another_plugin(self, recorder: Recorder):
        orig, new = FakeTrigger(pluginId="com.example.other"), FakeTrigger()
        recorder.trigger_updated(orig, new)

        assert recorder.calls == [("start", new)]

    def test_updated_other_plugin(self, recorder: Recorder):
        recorder.trigger_updated(
            FakeTrigger(pluginId="com.example.other"),
            SimpleNamespace(configured=True, enabled=True),
        )

        assert recorder.calls == []

    def test_did_trigger_processing_property_change(self, plugin: PluginBase):
        assert plugin.did_trigger_processing_property_change(
            FakeTrigger(pluginProps={"a": 1}), FakeTrigger(pluginProps={"a": 2})
        )
        assert not plugin.didTriggerProcessingPropertyChange(
            FakeTrigger(), FakeTrigger()
        )


CALLBACKS = [
    ("stopConcurrentThread", "stop_concurrent_thread"),
    ("deviceStartComm", "device_start_comm"),
    ("deviceStopComm", "device_stop_comm"),
    ("didDeviceCommPropertyChange", "did_device_comm_property_change"),
    ("deviceCreated", "device_created"),
    ("deviceDeleted", "device_deleted"),
    ("deviceUpdated", "device_updated"),
    ("getDeviceConfigUiValues", "get_device_config_ui_values"),
    ("validateDeviceConfigUi", "validate_device_config_ui"),
    ("closedDeviceConfigUi", "closed_device_config_ui"),
    ("getDeviceStateList", "get_device_state_list"),
    ("getDeviceDisplayStateId", "get_device_display_state_id"),
    ("getActionConfigUiValues", "get_action_config_ui_values"),
    ("validateActionConfigUi", "validate_action_config_ui"),
    ("closedActionConfigUi", "closed_action_config_ui"),
    ("triggerCreated", "trigger_created"),
    ("triggerDeleted", "trigger_deleted"),
    ("triggerUpdated", "trigger_updated"),
    ("triggerStartProcessing", "trigger_start_processing"),
    ("triggerStopProcessing", "trigger_stop_processing"),
    ("didTriggerProcessingPropertyChange", "did_trigger_processing_property_change"),
    ("actionGroupCreated", "action_group_created"),
    ("actionGroupDeleted", "action_group_deleted"),
    ("actionGroupUpdated", "action_group_updated"),
    ("controlPageCreated", "control_page_created"),
    ("controlPageDeleted", "control_page_deleted"),
    ("controlPageUpdated", "control_page_updated"),
    ("scheduleCreated", "schedule_created"),
    ("scheduleDeleted", "schedule_deleted"),
    ("scheduleUpdated", "schedule_updated"),
    ("variableCreated", "variable_created"),
    ("variableDeleted", "variable_deleted"),
    ("variableUpdated", "variable_updated"),
    ("getMenuActionConfigUiValues", "get_menu_action_config_ui_values"),
]


class TestCallbackAliases:
    @pytest.mark.parametrize(("camel_case", "snake_case"), CALLBACKS)
    def test_camel_case_aliases(self, camel_case, snake_case):
        assert getattr(PluginBase, camel_case) is getattr(PluginBase, snake_case)

    @pytest.mark.parametrize(
        ("callback", "args"),
        [
            ("device_start_comm", 1),
            ("device_stop_comm", 1),
            ("trigger_start_processing", 1),
            ("trigger_stop_processing", 1),
            ("action_group_created", 1),
            ("action_group_deleted", 1),
            ("action_group_updated", 2),
            ("control_page_created", 1),
            ("control_page_deleted", 1),
            ("control_page_updated", 2),
            ("schedule_created", 1),
            ("schedule_deleted", 1),
            ("schedule_updated", 2),
            ("variable_created", 1),
            ("variable_deleted", 1),
            ("variable_updated", 2),
        ],
    )
    def test_does_nothing(self, plugin: PluginBase, callback, args):
        assert getattr(plugin, callback)(*[object()] * args) is None

    @pytest.mark.parametrize("name", ["startup", "shutdown", "runConcurrentThread"])
    def test_not_defined_like_indigo(self, name):
        assert not hasattr(PluginBase, name)
