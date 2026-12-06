"""Run the audit against the repository's real stubs and the real ``IndigoMock``."""

import pytest

from pytest_indigo.audit import DEFAULT_STUBS, ClassResult, Status, run
from pytest_indigo.indigo.base.element import BaseElem
from pytest_indigo.indigo.device.models import Device
from pytest_indigo.indigo.folder import Folder, FolderCmds
from pytest_indigo.indigo.server import ServerInfo


@pytest.fixture(scope="module")
def classes() -> dict[str, ClassResult]:
    return {klass.name: klass for klass in run().classes}


# MARK: run()
class TestRun:
    def test_default_stubs_exist(self):
        assert (DEFAULT_STUBS / "__init__.pyi").is_file()

    def test_package_module_is_present(self):
        result = run(DEFAULT_STUBS)

        assert result.modules[0].name == "indigo"
        assert result.modules[0].present

    def test_exported_class(self, classes):
        assert classes["indigo.Device"].runtime is Device
        assert classes["indigo.Device"].via == "indigo.Device"

    def test_base_class(self, classes):
        assert classes["indigo.BaseElem"].runtime is BaseElem
        assert classes["indigo.BaseElem"].via == "base of indigo.Device"

    def test_subclass_of_an_exported_base(self, classes):
        assert classes["indigo.Folder"].runtime is Folder
        assert classes["indigo.Folder"].via == "subclass of indigo.BaseElem"

    def test_class_reached_through_an_attribute(self, classes):
        assert classes["indigo.FolderCmds"].runtime is FolderCmds
        assert classes["indigo.FolderCmds"].via == "indigo.devices.folders"

    def test_not_implemented_member(self, classes):
        server_info = classes["indigo.ServerInfo"]
        members = {m.name: m.status for m in server_info.members}

        assert server_info.runtime is ServerInfo
        assert members["getSerialPorts"] is Status.NOT_IMPLEMENTED
