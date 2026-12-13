import logging

import pytest

from pytest_indigo import IndigoMock
from pytest_indigo.audit.resolve import Status, classify_function
from pytest_indigo.exceptions import ApiVersionException, NotImplementedException
from pytest_indigo.indigo import Dict, PluginBase
from pytest_indigo.indigo.server import ServerInfo
from pytest_indigo.warnings import PartiallyImplementedWarning


# MARK: apiVersion
class TestApiVersion:
    def test_from_constructor(self):
        assert ServerInfo(api_version="3.4").apiVersion == "3.4"

    def test_mock_default(self, indigo: IndigoMock):
        assert indigo.server.apiVersion == "3"

    @pytest.mark.parametrize("indigo_api_version", ["2.4"])
    def test_from_fixture(self, indigo: IndigoMock):
        assert indigo.server.apiVersion == "2.4"

    def test_reset(self, indigo: IndigoMock):
        indigo.reset(api_version="1.8")

        assert indigo.server.apiVersion == "1.8"

    def test_reset_restores_default(self, indigo: IndigoMock):
        indigo.reset(api_version="1.8")
        indigo.reset()

        assert indigo.server.apiVersion == "3"


class TestApiVersionGate:
    @pytest.mark.parametrize("indigo_api_version", ["1.6"])
    def test_refused_before_1_7_without_recursing(self, indigo: IndigoMock):
        """The gate reads the stored version, because reading apiVersion would run the gate again."""
        with pytest.raises(
            ApiVersionException,
            match=r"using api version 1\.6, but indigo\.server\.apiVersion is only present in 1\.7",
        ):
            indigo.server.apiVersion  # noqa: B018

    @pytest.mark.parametrize("indigo_api_version", ["1.7"])
    def test_allowed_from_1_7(self, indigo: IndigoMock):
        assert indigo.server.apiVersion == "1.7"


# MARK: getPluginList()
class TestGetPluginList:
    @pytest.mark.parametrize("indigo_api_version", ["1.8", "2.3"])
    def test_min_api(self, indigo: IndigoMock):
        with pytest.raises(ApiVersionException):
            indigo.server.getPluginList()

    @pytest.mark.parametrize("indigo_api_version", ["2.4", "2.5", "3"])
    def test_supported_api(self, indigo: IndigoMock):
        with pytest.warns(PartiallyImplementedWarning):
            assert indigo.server.getPluginList() == []

    def test_warns_partially_implemented(self, indigo: IndigoMock):
        with pytest.warns(PartiallyImplementedWarning):
            assert indigo.server.getPluginList() == []


# MARK: getPlugin()
class TestGetPlugin:
    def test_returns_plugin_info(self, indigo: IndigoMock):
        plugin = indigo.server.getPlugin("com.flyingdiver.indigoplugin.mqtt")

        assert isinstance(plugin, indigo.PluginInfo)
        assert plugin.pluginId == "com.flyingdiver.indigoplugin.mqtt"

    def test_is_implemented(self):
        """Plugins call it in __init__, so raising would break every test of the plugin"""
        assert classify_function(ServerInfo.getPlugin) is Status.IMPLEMENTED

    def test_other_members_are_not_implemented(self, indigo: IndigoMock):
        with pytest.raises(NotImplementedException):
            indigo.server.getPlugin("com.example.other").isEnabled()


# MARK: log()
class TestLog:
    @pytest.mark.parametrize(
        "kwargs",
        [
            {},
            {"type": "Plugin"},
            {"level": logging.ERROR},
            {"isError": True},
        ],
    )
    def test_does_not_raise(self, indigo: IndigoMock, kwargs):
        assert indigo.server.log("message", **kwargs) is None

    def test_plugin_logger_reaches_it(self, indigo: IndigoMock):
        """The plugin's log handler calls indigo.server.log() for every message, so it can't raise."""
        plugin = PluginBase("com.example.pytest", "Pytest", "1.0.0", Dict())
        plugin.logger.error("something went wrong")

    @pytest.mark.parametrize("indigo_api_version", ["1.8", "2.3"])
    def test_plugin_logger_works_below_2_4(self, indigo: IndigoMock):
        """The handler leaves level out where Indigo's log() doesn't have it, so logging doesn't raise."""
        plugin = PluginBase("com.example.pytest", "Pytest", "1.0.0", Dict())
        calls = []
        indigo.server.log = lambda *args, **kwargs: calls.append(kwargs)

        plugin.logger.error("something went wrong")

        assert [set(call) for call in calls] == [{"message", "type"}]

    @pytest.mark.parametrize("indigo_api_version", ["2.4", "3"])
    def test_plugin_logger_passes_level_from_2_4(self, indigo: IndigoMock):
        plugin = PluginBase("com.example.pytest", "Pytest", "1.0.0", Dict())
        calls = []
        indigo.server.log = lambda *args, **kwargs: calls.append(kwargs)

        plugin.logger.error("something went wrong")

        assert [call["level"] for call in calls] == [logging.ERROR]

    @pytest.mark.parametrize("indigo_api_version", ["1.8", "2.3"])
    def test_level_is_refused_below_2_4(self, indigo: IndigoMock):
        with pytest.raises(ApiVersionException, match="level parameter"):
            indigo.server.log("message", level=logging.ERROR)

        assert indigo.server.log("message") is None

    def test_is_not_flagged_as_empty(self):
        """The audit and --scaffold treat an empty body as unimplemented, which would make log() raise again."""
        assert classify_function(ServerInfo.log) is Status.IMPLEMENTED


# MARK: Not implemented
@pytest.mark.parametrize(
    "method",
    [
        "getDbName",
        "getDbFilePath",
        "getDeprecatedElems",
        "getInstallFolderPath",
        "getLogsFolderPath",
        "getLatitudeAndLongitude",
        "getReflectorURL",
        "getSerialPorts",
        "getWebServerURL",
        "removeAllDelayedActions",
        "savePluginPrefs",
        "sendEmailTo",
        "speak",
    ],
)
def test_not_implemented(indigo: IndigoMock, method):
    with pytest.raises(
        NotImplementedException,
        match=rf"^indigo\.server\.{method} has not been implemented by pytest-indigo!$",
    ):
        getattr(indigo.server, method)()
