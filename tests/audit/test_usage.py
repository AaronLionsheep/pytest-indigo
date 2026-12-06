import ast
import textwrap
from collections import Counter
from pathlib import Path

import pytest

from pytest_indigo.audit.resolve import (
    AuditResult,
    ClassResult,
    MemberResult,
    ModuleResult,
    Status,
)
from pytest_indigo.audit.stubs import Kind, StubModule, read_stubs
from pytest_indigo.audit.usage import (
    DEFAULT_EXCLUDES,
    Api,
    ApiUse,
    Source,
    UsageResult,
    _defined_names,
    python_files,
    scan,
)

from .conftest import WriteStubs

STUBS = """
class BaseElem:
    id: int
    def refresh(self): ...

class Device(BaseElem):
    name: str
    def describe(self): ...
    def updateStateOnServer(self, key): ...

class RelayDevice(Device):
    def describe(self): ...
    def turnOn(self): ...

class FolderCmds:
    def create(self, name): ...

class DeviceList:
    folders: FolderCmds
    def iter(self): ...

class PluginBase:
    logger: str
    def sleep(self): ...
    class StopThread:
        def stop(self): ...

class BaseAction:
    deviceAction: int

class SensorAction(BaseAction):
    sensorValue: int

class Trigger:
    def enable(self): ...

class Variable:
    def updateValue(self): ...

class Odd(dict): ...

devices: DeviceList
activePlugin: PluginBase
version: str
kPlain = 1
def debugger(): ...
"""


def audit_of(modules: list[StubModule], implemented=(), omit=()) -> AuditResult:
    """An audit where every stub member is missing, except the ``implemented`` ones, and ``omit`` isn't listed."""

    def members(scope, stub_members):
        return [
            MemberResult(
                m.name,
                m.kind,
                Status.IMPLEMENTED
                if f"{scope}.{m.name}" in implemented
                else Status.MISSING,
            )
            for m in stub_members.values()
            if f"{scope}.{m.name}" not in omit
        ]

    return AuditResult(
        [ModuleResult(m.name, True, members(m.name, m.members)) for m in modules],
        [
            ClassResult(c.name, None, None, members(c.name, c.members))
            for m in modules
            for c in m.classes.values()
        ],
    )


@pytest.fixture()
def stub_modules(write_stubs: WriteStubs) -> list[StubModule]:
    return read_stubs(write_stubs(STUBS))


@pytest.fixture()
def plugin(tmp_path: Path, stub_modules):
    """``plugin(source_or_files, name="plugin", implemented=(), omit=(), excludes=...)`` scans a tiny plugin folder."""

    def _scan(
        files: str | dict[str, str],
        name: str = "plugin",
        implemented=(),
        omit=(),
        excludes=DEFAULT_EXCLUDES,
    ) -> UsageResult:
        folder = tmp_path / "plugins" / name
        write(folder, {"plugin.py": files} if isinstance(files, str) else files)
        return scan(
            [folder],
            stub_modules,
            audit_of(stub_modules, implemented, omit),
            excludes,
        )

    return _scan


def write(folder: Path, files: dict[str, str | bytes]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            file.write_bytes(content)
        else:
            file.write_text(textwrap.dedent(content))


def used(result: UsageResult) -> dict[tuple[str, str], int]:
    """Every API used, as ``{(scope, name): total uses}``."""
    return {
        (api.scope, api.name): sum(use.uses.values())
        for api, use in result.apis.items()
    }


def written(result: UsageResult) -> dict[tuple[str, str], list[str]]:
    return {
        (api.scope, api.name): sorted(use.shown_as.elements())
        for api, use in result.apis.items()
    }


def not_in_stubs(result: UsageResult) -> dict[str, int]:
    return {name: sum(uses.values()) for name, uses in result.not_in_stubs.items()}


def probably(result: UsageResult) -> dict[str, int]:
    return {
        name: sum(uses.values()) for name, uses in result.probably_not_in_stubs.items()
    }


# MARK: python_files()
class TestPythonFiles:
    def names(self, root: Path, *args) -> list[str]:
        return [f.relative_to(root).as_posix() for f in python_files(root, *args)]

    def test_sorted_and_recursive(self, tmp_path):
        write(tmp_path, {"b.py": "", "a.py": "", "sub/c.py": "", "notes.txt": ""})

        assert self.names(tmp_path) == ["a.py", "b.py", "sub/c.py"]

    @pytest.mark.parametrize(
        "excluded",
        [
            "__pycache__/a.py",
            "sub/__pycache__/a.py",
            ".venv/lib/a.py",
            "sub/.venv/a.py",
            "site-packages/a.py",
            "x/site-packages/y/a.py",
            ".claude/worktrees/copy/a.py",
            "deep/.claude/worktrees/copy/a.py",
        ],
    )
    def test_default_excludes(self, tmp_path, excluded):
        write(tmp_path, {"keep.py": "", excluded: ""})

        assert self.names(tmp_path) == ["keep.py"]

    def test_similar_names_are_not_excluded(self, tmp_path):
        write(
            tmp_path, {"venv/a.py": "", "my.venv/a.py": "", "claude/worktrees/a.py": ""}
        )

        assert len(self.names(tmp_path)) == 3

    def test_excludes_are_relative_to_the_scanned_folder(self, tmp_path):
        root = tmp_path / ".venv" / "plugin"
        write(root, {"a.py": ""})

        assert self.names(root) == ["a.py"]

    def test_custom_excludes_replace_the_defaults(self, tmp_path):
        write(tmp_path, {"a.py": "", "tests/t.py": "", ".venv/v.py": ""})

        assert self.names(tmp_path, ("*/tests/*",)) == [".venv/v.py", "a.py"]

    def test_no_excludes(self, tmp_path):
        write(tmp_path, {"a.py": "", "__pycache__/a.py": ""})

        assert self.names(tmp_path, ()) == ["__pycache__/a.py", "a.py"]


# MARK: indigo.* chains
class TestChains:
    def test_module_member(self, plugin):
        result = plugin("import indigo\nindigo.debugger()")

        assert used(result) == {("indigo", "debugger"): 1}
        use = result.apis[Api("indigo", "debugger")]
        assert use.sources == {Source.CHAIN}
        assert use.kind is Kind.METHOD
        assert use.shown_as == Counter({"indigo.debugger": 1})
        assert use.uses == Counter({"plugin": 1})

    def test_module_attribute_and_plain_assignment(self, plugin):
        result = plugin("indigo.version\nindigo.kPlain")

        assert used(result) == {("indigo", "version"): 1, ("indigo", "kPlain"): 1}

    def test_class_export(self, plugin):
        result = plugin("indigo.Device.updateStateOnServer")

        assert written(result) == {
            ("indigo", "Device"): ["indigo.Device"],
            ("indigo.Device", "updateStateOnServer"): [
                "indigo.Device.updateStateOnServer"
            ],
        }
        assert result.apis[Api("indigo", "Device")].kind is Kind.CLASS

    def test_class_member_through_stub_bases(self, plugin):
        result = plugin("indigo.RelayDevice.refresh")

        assert used(result) == {
            ("indigo", "RelayDevice"): 1,
            ("indigo.BaseElem", "refresh"): 1,
        }

    def test_attributes_several_levels_deep(self, plugin):
        result = plugin("indigo.devices.folders.create('x')")

        assert written(result) == {
            ("indigo", "devices"): ["indigo.devices"],
            ("indigo.DeviceList", "folders"): ["indigo.devices.folders"],
            ("indigo.FolderCmds", "create"): ["indigo.devices.folders.create"],
        }
        assert result.not_in_stubs == {}

    def test_nested_class(self, plugin):
        result = plugin("indigo.PluginBase.StopThread.stop")

        assert used(result) == {
            ("indigo", "PluginBase"): 1,
            ("indigo.PluginBase", "StopThread"): 1,
            ("indigo.PluginBase.StopThread", "stop"): 1,
        }

    def test_unknown_module_member(self, plugin):
        result = plugin("indigo.kDeviceAction.TurnOn")

        assert result.apis == {}
        assert not_in_stubs(result) == {"indigo.kDeviceAction": 1}

    def test_unknown_member_after_a_resolved_one(self, plugin):
        result = plugin("indigo.devices.nope")

        assert used(result) == {("indigo", "devices"): 1}
        assert not_in_stubs(result) == {"indigo.devices.nope": 1}

    def test_unknown_member_at_the_third_level(self, plugin):
        result = plugin("indigo.devices.folders.nope.deeper")

        assert used(result) == {
            ("indigo", "devices"): 1,
            ("indigo.DeviceList", "folders"): 1,
        }
        assert not_in_stubs(result) == {"indigo.devices.folders.nope": 1}

    def test_chain_stops_at_a_member_without_a_class(self, plugin):
        result = plugin(
            "indigo.debugger.anything.more\n"
            "indigo.version.upper\n"
            "indigo.kPlain.x\n"
            "indigo.devices.iter.x.y"
        )

        assert used(result) == {
            ("indigo", "debugger"): 1,
            ("indigo", "version"): 1,
            ("indigo", "kPlain"): 1,
            ("indigo", "devices"): 1,
            ("indigo.DeviceList", "iter"): 1,
        }
        assert result.not_in_stubs == {}

    def test_class_with_an_unknown_base(self, plugin):
        result = plugin("indigo.Odd.nothing")

        assert used(result) == {("indigo", "Odd"): 1}
        assert not_in_stubs(result) == {"indigo.Odd.nothing": 1}

    def test_the_inner_attributes_of_a_chain_are_not_counted_again(self, plugin):
        result = plugin("indigo.devices.folders.create")

        assert set(used(result).values()) == {1}

    def test_chain_through_a_call(self, plugin):
        result = plugin("indigo.devices.iter().something")

        assert used(result) == {
            ("indigo", "devices"): 1,
            ("indigo.DeviceList", "iter"): 1,
        }

    def test_the_bare_module_is_not_a_use(self, plugin):
        result = plugin("import indigo\nx = indigo\nindigo()")

        assert result.apis == {}
        assert result.not_in_stubs == {}

    def test_other_modules_are_ignored(self, plugin):
        result = plugin("import os\nos.path.join('a')\nlogging.getLogger")

        assert result.apis == {}
        assert result.not_in_stubs == {}

    def test_counts_every_use_and_spelling(self, plugin):
        result = plugin("indigo.devices.iter\nindigo.devices.iter\nindigo.devices")

        assert used(result)[("indigo", "devices")] == 3
        assert used(result)[("indigo.DeviceList", "iter")] == 2


# MARK: indigo.activePlugin
class TestActivePlugin:
    def test_stub_member(self, plugin):
        result = plugin("indigo.activePlugin.sleep(1)")

        assert written(result) == {
            ("indigo", "activePlugin"): ["indigo.activePlugin"],
            ("indigo.PluginBase", "sleep"): ["indigo.activePlugin.sleep"],
        }
        assert result.apis[Api("indigo.PluginBase", "sleep")].sources == {Source.PLUGIN}
        assert result.apis[Api("indigo", "activePlugin")].sources == {Source.CHAIN}

    def test_plugin_defined_name_is_skipped(self, plugin):
        result = plugin(
            """
            class Plugin(PluginBase):
                def helper(self): ...

            indigo.activePlugin.helper()
            """
        )

        assert used(result) == {("indigo", "activePlugin"): 1}
        assert result.not_in_stubs == {}

    def test_name_defined_in_another_file_of_the_plugin_is_skipped(self, plugin):
        result = plugin(
            {"a.py": "def helper(): ...", "b.py": "indigo.activePlugin.helper"}
        )

        assert result.not_in_stubs == {}

    def test_unknown_name(self, plugin):
        result = plugin("indigo.activePlugin.mystery")

        assert not_in_stubs(result) == {"indigo.activePlugin.mystery": 1}
        assert used(result) == {("indigo", "activePlugin"): 1}

    def test_only_the_first_member_is_looked_up(self, plugin):
        result = plugin("indigo.activePlugin.sleep.deeper.still")

        assert used(result) == {
            ("indigo", "activePlugin"): 1,
            ("indigo.PluginBase", "sleep"): 1,
        }

    def test_bare_active_plugin_is_a_module_member(self, plugin):
        result = plugin("indigo.activePlugin")

        assert written(result) == {("indigo", "activePlugin"): ["indigo.activePlugin"]}
        assert result.apis[Api("indigo", "activePlugin")].sources == {Source.CHAIN}


# MARK: self.X
class TestSelf:
    def test_in_a_plugin_class(self, plugin):
        result = plugin(
            """
            class Plugin(PluginBase):
                def go(self):
                    self.sleep(1)
                    self.logger
            """
        )

        assert written(result) == {
            ("indigo.PluginBase", "sleep"): ["self.sleep"],
            ("indigo.PluginBase", "logger"): ["self.logger"],
        }
        assert result.apis[Api("indigo.PluginBase", "sleep")].sources == {Source.PLUGIN}

    def test_subclassing_plugin_base_is_not_a_use(self, plugin):
        result = plugin("class Plugin(indigo.PluginBase):\n    pass")

        assert used(result) == {}

    def test_decorators_and_keywords_of_a_class_are_scanned(self, plugin):
        result = plugin(
            "@indigo.PluginBase\nclass Plugin(metaclass=indigo.PluginBase):\n    pass"
        )

        assert used(result) == {("indigo", "PluginBase"): 2}

    def test_base_written_as_a_bare_name(self, plugin):
        result = plugin(
            "class Plugin(PluginBase):\n    def go(self):\n        self.sleep"
        )

        assert used(result) == {("indigo.PluginBase", "sleep"): 1}

    def test_unknown_name(self, plugin):
        result = plugin(
            "class Plugin(PluginBase):\n    def go(self):\n        self.mystery"
        )

        assert not_in_stubs(result) == {"self.mystery": 1}

    def test_names_the_plugin_defines_are_skipped(self, plugin):
        result = plugin(
            """
            class Plugin(PluginBase):
                attribute = 1
                annotated: int = 2
                def method(self): ...
                def go(self):
                    self.assigned = 3
                    self.attribute
                    self.annotated
                    self.method()
                    self.assigned
            """
        )

        assert result.not_in_stubs == {}
        assert result.apis == {}

    def test_outside_a_plugin_class(self, plugin):
        result = plugin(
            """
            class Helper:
                def go(self):
                    self.sleep()
                    self.mystery

            def function(self):
                self.sleep()
            """
        )

        assert result.apis == {}
        assert result.not_in_stubs == {}

    def test_subclass_of_a_plugin_base_name_suffix(self, plugin):
        result = plugin(
            "class Plugin(my.module.PluginBase):\n    def go(self):\n        self.sleep"
        )

        assert used(result) == {("indigo.PluginBase", "sleep"): 1}

    def test_nested_class_restores_the_flag(self, plugin):
        result = plugin(
            """
            class Plugin(PluginBase):
                class Inner:
                    def go(self):
                        self.sleep()

                def go(self):
                    self.sleep()
            """
        )

        # Only the use after the nested class counts
        assert used(result) == {("indigo.PluginBase", "sleep"): 1}

    def test_plugin_class_nested_in_another_class(self, plugin):
        result = plugin(
            """
            class Outer:
                class Plugin(PluginBase):
                    def go(self):
                        self.sleep()

                def go(self):
                    self.sleep()
            """
        )

        assert used(result) == {("indigo.PluginBase", "sleep"): 1}

    def test_flag_is_restored_after_a_plugin_class(self, plugin):
        result = plugin(
            """
            class Plugin(PluginBase):
                pass

            class Other:
                def go(self):
                    self.sleep()
            """
        )

        assert result.apis == {}


# MARK: variable names
class TestCallbacks:
    def test_the_action_parameter_is_typed_whatever_its_name(self, plugin):
        result = plugin(
            """
            class Plugin(indigo.PluginBase):
                def actionControlSensor(self, act, dev):
                    act.sensorValue
                    act.deviceAction
            """
        )

        assert used(result) == {
            ("indigo.SensorAction", "sensorValue"): 1,
            ("indigo.BaseAction", "deviceAction"): 1,
        }
        assert written(result)[("indigo.SensorAction", "sensorValue")] == [
            "act.sensorValue"
        ]
        assert result.apis[Api("indigo.SensorAction", "sensorValue")].sources == {
            Source.CALLBACK
        }

    def test_an_undeclared_attribute_is_not_in_the_stubs(self, plugin):
        result = plugin(
            """
            class Plugin(indigo.PluginBase):
                def actionControlDevice(self, action, dev):
                    action.actionValue
            """
        )

        assert not_in_stubs(result) == {"indigo.DeviceAction.actionValue": 1}
        assert probably(result) == {}

    def test_async_callbacks(self, plugin):
        result = plugin(
            """
            class Plugin(indigo.PluginBase):
                async def actionControlSensor(self, act, dev):
                    act.sensorValue
            """
        )

        assert used(result) == {("indigo.SensorAction", "sensorValue"): 1}

    def test_nested_functions_see_the_action(self, plugin):
        result = plugin(
            """
            class Plugin(indigo.PluginBase):
                def actionControlSensor(self, act, dev):
                    def later():
                        act.sensorValue
            """
        )

        assert used(result) == {("indigo.SensorAction", "sensorValue"): 1}

    def test_a_parameter_of_the_same_name_hides_the_action(self, plugin):
        result = plugin(
            """
            class Plugin(indigo.PluginBase):
                def actionControlSensor(self, act, dev):
                    def later(*, act):
                        act.sensorValue
                    act.deviceAction
            """
        )

        assert used(result) == {("indigo.BaseAction", "deviceAction"): 1}

    def test_the_action_is_only_known_inside_the_callback(self, plugin):
        result = plugin(
            """
            class Plugin(indigo.PluginBase):
                def actionControlSensor(self, act, dev):
                    pass
                def other(self, act):
                    act.sensorValue
            """
        )

        assert used(result) == {}

    def test_only_in_a_plugin_base_subclass(self, plugin):
        result = plugin(
            """
            class Helper:
                def actionControlSensor(self, act, dev):
                    act.sensorValue
            def actionControlSensor(act):
                act.sensorValue
            """
        )

        assert used(result) == {}

    def test_a_callback_without_an_action_parameter(self, plugin):
        result = plugin(
            """
            class Plugin(indigo.PluginBase):
                def actionControlSensor(self):
                    act.sensorValue
            """
        )

        assert used(result) == {}


class TestVariableNames:
    @pytest.mark.parametrize(
        "receiver",
        ["device", "dev", "my_device", "x_dev", "Device", "DEV", "_device"],
    )
    def test_device_names(self, plugin, receiver):
        result = plugin(f"{receiver}.updateStateOnServer('x')")

        assert written(result) == {
            ("indigo.Device", "updateStateOnServer"): [
                f"{receiver}.updateStateOnServer"
            ]
        }
        assert result.apis[Api("indigo.Device", "updateStateOnServer")].sources == {
            Source.NAME
        }

    @pytest.mark.parametrize(
        "receiver", ["action", "deviceAction", "my_action", "pluginAction", "ACTION"]
    )
    def test_action_names(self, plugin, receiver):
        result = plugin(f"{receiver}.deviceAction")

        assert used(result) == {("indigo.BaseAction", "deviceAction"): 1}

    @pytest.mark.parametrize("receiver", ["trigger", "my_trigger", "Trigger"])
    def test_trigger_names(self, plugin, receiver):
        result = plugin(f"{receiver}.enable()")

        assert used(result) == {("indigo.Trigger", "enable"): 1}

    @pytest.mark.parametrize("receiver", ["var", "variable", "my_var", "my_variable"])
    def test_variable_names(self, plugin, receiver):
        result = plugin(f"{receiver}.updateValue('x')")

        assert used(result) == {("indigo.Variable", "updateValue"): 1}

    @pytest.mark.parametrize(
        "receiver", ["devices", "mydevice", "thing", "device_list", "variables", "vars"]
    )
    def test_other_names_are_ignored(self, plugin, receiver):
        result = plugin(f"{receiver}.updateStateOnServer\n{receiver}.updateValue")

        assert result.apis == {}
        assert result.probably_not_in_stubs == {}

    def test_receiver_that_is_an_attribute_uses_its_last_name(self, plugin):
        result = plugin("self.shelly.device.refresh()\nobj.other.var.updateValue()")

        assert written(result) == {
            ("indigo.BaseElem", "refresh"): ["device.refresh"],
            ("indigo.Variable", "updateValue"): ["var.updateValue"],
        }

    @pytest.mark.parametrize(
        "receiver", ["devices[0]", "get_device()", "(a or b)", "'text'", "1"]
    )
    def test_receivers_that_are_not_names_are_ignored(self, plugin, receiver):
        result = plugin(f"{receiver}.refresh")

        assert result.apis == {}

    def test_subclass_member_found_before_the_base(self, plugin):
        result = plugin("device.describe()")

        assert used(result) == {("indigo.RelayDevice", "describe"): 1}

    def test_member_of_a_subclass_only(self, plugin):
        result = plugin("device.turnOn()")

        assert used(result) == {("indigo.RelayDevice", "turnOn"): 1}

    def test_member_inherited_from_the_base(self, plugin):
        result = plugin("device.refresh()\ndevice.id")

        assert used(result) == {
            ("indigo.BaseElem", "refresh"): 1,
            ("indigo.BaseElem", "id"): 1,
        }

    def test_action_family_searches_subclasses_first(self, plugin):
        result = plugin("action.sensorValue\naction.deviceAction")

        assert used(result) == {
            ("indigo.SensorAction", "sensorValue"): 1,
            ("indigo.BaseAction", "deviceAction"): 1,
        }

    def test_unresolved_action_attribute_is_probably_not_in_stubs(self, plugin):
        result = plugin("action.mystery\nmy_action.mystery\naction.other")

        assert result.apis == {}
        assert result.not_in_stubs == {}
        assert probably(result) == {"action.mystery": 2, "action.other": 1}
        assert result.probably_not_in_stubs["action.mystery"] == Counter({"plugin": 2})

    @pytest.mark.parametrize("receiver", ["device", "trigger", "var"])
    def test_unresolved_attribute_of_other_objects_is_ignored(self, plugin, receiver):
        result = plugin(f"{receiver}.mystery")

        assert result.apis == {}
        assert result.not_in_stubs == {}
        assert result.probably_not_in_stubs == {}

    def test_self_in_a_plugin_class_is_not_a_variable_name(self, plugin):
        result = plugin(
            "class Plugin(PluginBase):\n    def go(self):\n        self.sleep"
        )

        assert set(used(result)) == {("indigo.PluginBase", "sleep")}

    def test_self_outside_a_plugin_class_is_not_a_variable_name(self, plugin):
        result = plugin("class Helper:\n    def go(self):\n        self.refresh")

        assert result.apis == {}


# MARK: fakes
class TestFakes:
    def test_stub_member(self, plugin):
        result = plugin("MagicMock(deviceAction=1, sensorValue=2)")

        assert written(result) == {
            ("indigo.BaseAction", "deviceAction"): ["indigo.BaseAction.deviceAction"],
            ("indigo.SensorAction", "sensorValue"): ["indigo.SensorAction.sensorValue"],
        }
        assert result.apis[Api("indigo.BaseAction", "deviceAction")].sources == {
            Source.FAKE
        }

    def test_first_stub_class_with_the_member_wins(self, plugin):
        result = plugin("Mock(describe=1)")

        assert used(result) == {("indigo.Device", "describe"): 1}

    @pytest.mark.parametrize(
        "call",
        [
            "Mock",
            "MagicMock",
            "NonCallableMagicMock",
            "NonCallableMock",
            "SimpleNamespace",
            "create_autospec",
            "mock.MagicMock",
            "unittest.mock.Mock",
        ],
    )
    def test_fake_calls(self, plugin, call):
        result = plugin(f"{call}(deviceAction=1)")

        assert used(result) == {("indigo.BaseAction", "deviceAction"): 1}

    def test_other_calls_are_not_fakes(self, plugin):
        result = plugin(
            "dict(deviceAction=1)\nfunction(deviceAction=1)\nf()(deviceAction=1)"
        )

        assert result.apis == {}

    def test_mock_arguments_are_skipped(self, plugin):
        result = plugin(
            """
            MagicMock(
                spec=Device, spec_set=Device, name="x", side_effect=None, return_value=1,
                wraps=None, autospec=True, unsafe=True, instance=True,
            )
            """
        )

        assert result.apis == {}
        assert result.probably_not_in_stubs == {}

    def test_mock_argument_is_skipped_even_when_a_stub_has_the_name(self, plugin):
        # Device declares `name`
        result = plugin("MagicMock(name='x')")

        assert result.apis == {}

    def test_double_star_keyword_is_skipped(self, plugin):
        result = plugin("MagicMock(**{'deviceAction': 1}, **options)")

        assert result.apis == {}

    def test_class_member_is_not_an_attribute_of_a_fake(self, plugin):
        result = plugin("MagicMock(StopThread=1)")

        assert result.apis == {}
        assert result.probably_not_in_stubs == {}

    def test_unresolved_keyword_with_an_indigo_value(self, plugin):
        result = plugin(
            "MagicMock(mystery=indigo.kPlain)\n"
            "MagicMock(other=[1, indigo.kPlain])\n"
            "MagicMock(mystery=f(indigo))"
        )

        assert probably(result) == {
            "MagicMock(mystery=...)": 2,
            "MagicMock(other=...)": 1,
        }
        assert result.not_in_stubs == {}

    def test_unresolved_keyword_without_indigo_in_its_value(self, plugin):
        result = plugin("MagicMock(mystery=1, other=other_indigo.x, third=None)")

        assert result.probably_not_in_stubs == {}
        assert result.apis == {}

    def test_arguments_of_fakes_are_scanned_too(self, plugin):
        result = plugin("MagicMock(mystery=indigo.devices.iter)")

        assert used(result) == {
            ("indigo", "devices"): 1,
            ("indigo.DeviceList", "iter"): 1,
        }

    def test_nested_fakes(self, plugin):
        result = plugin("Mock(deviceAction=Mock(sensorValue=1))")

        assert used(result) == {
            ("indigo.BaseAction", "deviceAction"): 1,
            ("indigo.SensorAction", "sensorValue"): 1,
        }


# MARK: scan()
class TestScan:
    def test_default_excludes(self, plugin):
        result = plugin(
            {
                "plugin.py": "indigo.debugger",
                ".venv/lib/a.py": "indigo.debugger",
                "x/__pycache__/b.py": "indigo.debugger",
                "x/site-packages/c.py": "indigo.debugger",
                ".claude/worktrees/w/d.py": "indigo.debugger",
            }
        )

        assert result.plugins == {"plugin": 1}
        assert used(result) == {("indigo", "debugger"): 1}

    def test_custom_excludes(self, plugin):
        result = plugin(
            {"plugin.py": "indigo.debugger", "tests/t.py": "indigo.devices"},
            excludes=("*/tests/*",),
        )

        assert result.plugins == {"plugin": 1}
        assert used(result) == {("indigo", "debugger"): 1}

    def test_unreadable_files_are_recorded_and_skipped(self, plugin, tmp_path):
        result = plugin(
            {
                "good.py": "indigo.debugger",
                "syntax.py": "def (:\n",
                "binary.py": b"\xff\xfe\x00bad",
            }
        )

        folder = tmp_path / "plugins" / "plugin"
        assert sorted(result.unreadable) == [
            str(folder / "binary.py"),
            str(folder / "syntax.py"),
        ]
        assert result.plugins == {"plugin": 1}
        assert used(result) == {("indigo", "debugger"): 1}

    def test_no_unreadable_files(self, plugin):
        assert plugin("x = 1").unreadable == []

    def test_plugin_is_named_after_its_folder(self, plugin):
        assert list(plugin("x = 1", name="Shelly.indigoPlugin").plugins) == [
            "Shelly.indigoPlugin"
        ]

    def test_relative_path(self, tmp_path, stub_modules, monkeypatch):
        folder = tmp_path / "myplugin"
        write(folder, {"a.py": "indigo.debugger"})
        monkeypatch.chdir(folder)

        result = scan([Path(".")], stub_modules, audit_of(stub_modules))

        assert result.plugins == {"myplugin": 1}

    def test_folder_without_python_files(self, plugin):
        result = plugin({"readme.txt": "hi"})

        assert result.plugins == {"plugin": 0}
        assert result.apis == {}

    def test_counts_per_plugin(self, tmp_path, stub_modules):
        one, two = tmp_path / "one", tmp_path / "two"
        write(
            one, {"a.py": "indigo.debugger\nindigo.devices", "b.py": "indigo.debugger"}
        )
        write(two, {"a.py": "indigo.debugger"})

        result = scan([one, two], stub_modules, audit_of(stub_modules))

        assert result.plugins == {"one": 2, "two": 1}
        assert result.apis[Api("indigo", "debugger")].uses == Counter(
            {"one": 2, "two": 1}
        )
        assert result.apis[Api("indigo", "devices")].uses == Counter({"one": 1})

    def test_own_names_are_per_plugin(self, tmp_path, stub_modules):
        one, two = tmp_path / "one", tmp_path / "two"
        write(one, {"a.py": "def helper(): ..."})
        write(two, {"a.py": "indigo.activePlugin.helper"})

        result = scan([one, two], stub_modules, audit_of(stub_modules))

        assert result.not_in_stubs["indigo.activePlugin.helper"] == Counter({"two": 1})

    def test_not_in_stubs_counts_per_plugin(self, tmp_path, stub_modules):
        one, two = tmp_path / "one", tmp_path / "two"
        write(one, {"a.py": "indigo.nope\nindigo.nope"})
        write(two, {"a.py": "indigo.nope"})

        result = scan([one, two], stub_modules, audit_of(stub_modules))

        assert result.not_in_stubs == {"indigo.nope": Counter({"one": 2, "two": 1})}

    def test_statuses_come_from_the_audit(self, plugin):
        result = plugin(
            "indigo.debugger\nindigo.devices.iter\nindigo.Device.describe",
            implemented={"indigo.debugger", "indigo.DeviceList.iter"},
        )

        assert {k: (u.status, u.kind) for k, u in result.apis.items()} == {
            Api("indigo", "debugger"): (Status.IMPLEMENTED, Kind.METHOD),
            Api("indigo", "devices"): (Status.MISSING, Kind.ATTRIBUTE),
            Api("indigo.DeviceList", "iter"): (Status.IMPLEMENTED, Kind.METHOD),
            Api("indigo", "Device"): (Status.MISSING, Kind.CLASS),
            Api("indigo.Device", "describe"): (Status.MISSING, Kind.METHOD),
        }

    def test_an_api_the_audit_does_not_list_is_missing(self, plugin):
        result = plugin(
            "indigo.debugger\nindigo.devices.iter",
            implemented={"indigo.debugger", "indigo.DeviceList.iter"},
            omit={"indigo.debugger", "indigo.DeviceList.iter"},
        )

        assert result.apis[Api("indigo", "debugger")].status is Status.MISSING
        assert result.apis[Api("indigo.DeviceList", "iter")].status is Status.MISSING
        assert result.apis[Api("indigo.DeviceList", "iter")].kind is Kind.METHOD

    def test_one_api_reached_several_ways(self, plugin):
        result = plugin(
            """
            indigo.RelayDevice.turnOn
            device.turnOn()
            device.turnOn()
            MagicMock(turnOn=1)
            """
        )

        use = result.apis[Api("indigo.RelayDevice", "turnOn")]
        assert use.sources == {Source.CHAIN, Source.NAME, Source.FAKE}
        assert use.uses == Counter({"plugin": 4})
        assert use.shown_as == Counter(
            {"indigo.RelayDevice.turnOn": 2, "device.turnOn": 2}
        )
        assert use.display == "indigo.RelayDevice.turnOn"


# MARK: ApiUse
class TestApiUse:
    def test_display_is_the_most_common_spelling(self):
        use = ApiUse(Api("s", "n"), Status.MISSING, Kind.METHOD)
        use.shown_as.update(["indigo.dimmer.turnOn", "device.turnOn", "device.turnOn"])

        assert use.display == "device.turnOn"

    def test_display_ties_go_to_the_first_seen(self):
        use = ApiUse(Api("s", "n"), Status.MISSING, Kind.METHOD)
        use.shown_as.update(["b.x", "a.x"])

        assert use.display == "b.x"


# MARK: ranking
def api_use(name: str, status: Status, uses: dict[str, int]) -> ApiUse:
    use = ApiUse(Api("scope", name), status, Kind.METHOD)
    use.uses.update(uses)
    use.shown_as[name] += 1
    return use


class TestRanking:
    def result(self, *uses: ApiUse, **names) -> UsageResult:
        return UsageResult(
            plugins={},
            apis={use.api: use for use in uses},
            not_in_stubs=names.get("not_in_stubs", {}),
            probably_not_in_stubs=names.get("probably", {}),
        )

    def test_implemented_apis_are_left_out(self):
        result = self.result(
            api_use("done", Status.IMPLEMENTED, {"a": 5}),
            api_use("todo", Status.NOT_IMPLEMENTED, {"a": 1}),
            api_use("partial", Status.PARTIAL, {"a": 1}),
            api_use("empty", Status.EMPTY, {"a": 1}),
            api_use("missing", Status.MISSING, {"a": 1}),
        )

        assert [u.display for u in result.ranked()] == [
            "empty",
            "missing",
            "partial",
            "todo",
        ]

    def test_most_plugins_then_most_uses_then_name(self):
        result = self.result(
            api_use("one_plugin_many_uses", Status.MISSING, {"a": 50}),
            api_use("two_plugins", Status.MISSING, {"a": 1, "b": 1}),
            api_use("b_tie", Status.MISSING, {"a": 2}),
            api_use("a_tie", Status.MISSING, {"a": 2}),
            api_use("two_plugins_more_uses", Status.MISSING, {"a": 3, "b": 1}),
            api_use("three_plugins", Status.MISSING, {"a": 1, "b": 1, "c": 1}),
        )

        assert [u.display for u in result.ranked()] == [
            "three_plugins",
            "two_plugins_more_uses",
            "two_plugins",
            "one_plugin_many_uses",
            "a_tie",
            "b_tie",
        ]

    def test_not_in_stubs_ranking(self):
        result = self.result(
            not_in_stubs={
                "z.one": Counter({"a": 9}),
                "b.two": Counter({"a": 1, "b": 1}),
                "a.two": Counter({"a": 1, "b": 1}),
                "c.two_more": Counter({"a": 5, "b": 1}),
                "y.one": Counter({"a": 9}),
            }
        )

        assert [name for name, _ in result.ranked_not_in_stubs()] == [
            "c.two_more",
            "a.two",
            "b.two",
            "y.one",
            "z.one",
        ]

    def test_probably_not_in_stubs_ranking(self):
        result = self.result(
            probably={
                "b": Counter({"a": 1}),
                "a": Counter({"a": 1}),
                "c": Counter({"a": 1, "b": 1}),
            }
        )

        assert [name for name, _ in result.ranked_probably_not_in_stubs()] == [
            "c",
            "a",
            "b",
        ]

    def test_empty(self):
        result = self.result()

        assert result.ranked() == []
        assert result.ranked_not_in_stubs() == []
        assert result.ranked_probably_not_in_stubs() == []


# MARK: _defined_names()
class TestDefinedNames:
    @staticmethod
    def names(source: str) -> set[str]:
        return _defined_names(ast.parse(textwrap.dedent(source)))

    def test_functions_and_classes(self):
        assert self.names(
            """
            def f(): ...
            async def g(): ...
            class C:
                def method(self): ...
                class Inner: ...
            """
        ) == {"f", "g", "C", "method", "Inner"}

    def test_attribute_assignments(self):
        assert self.names(
            """
            class C:
                def __init__(self):
                    self.a = 1
                    self.b: int = 2
                    obj.c = 3
                    print(self.read)
            """
        ) == {"C", "__init__", "a", "b", "c"}

    def test_class_attributes(self):
        assert self.names(
            """
            class C:
                x = 1
                y = z = 2
                w: int = 3
                v: int
                a, b = 1, 2
                obj.q = 1
                pass
                "docstring"
            """
        ) == {"C", "x", "y", "z", "w", "v", "q"}

    def test_module_level_variables_are_not_defined_names(self):
        assert self.names("x = 1\ny: int = 2") == set()

    def test_empty(self):
        assert self.names("") == set()
