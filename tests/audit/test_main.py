import json
import runpy
import sys
from pathlib import Path

import pytest

from pytest_indigo.audit.__main__ import main

from .conftest import WriteStubs

STUBS = """
class Device:
    name: str
    def missing_method(self): ...
"""


@pytest.fixture()
def stubs(write_stubs: WriteStubs) -> Path:
    return write_stubs(STUBS)


# MARK: main()
class TestMain:
    def test_writes_markdown_to_stdout(self, stubs, capsys):
        assert main(["--stubs", str(stubs)]) == 0

        out = capsys.readouterr().out
        assert out.startswith("# Indigo API coverage\n")
        assert "from the stubs in `indigo-stubs/`" in out
        assert "## `indigo.Device`" in out
        assert "| `missing_method` | method | 🔴 Missing |" in out

    def test_json(self, stubs, capsys):
        assert main(["--stubs", str(stubs), "--json"]) == 0

        data = json.loads(capsys.readouterr().out)
        assert data["stubs"] == "indigo-stubs/"
        assert [c["name"] for c in data["classes"]] == ["indigo.Device"]
        assert data["classes"][0]["runtime"].endswith(".Device")

    @pytest.mark.parametrize("flag", ["-o", "--output"])
    def test_output_file(self, stubs, tmp_path, capsys, flag):
        output = tmp_path / "COVERAGE.md"

        assert main(["--stubs", str(stubs), flag, str(output)]) == 0

        assert output.read_text().startswith("# Indigo API coverage\n")
        assert capsys.readouterr().out == ""

    def test_json_output_file(self, stubs, tmp_path):
        output = tmp_path / "coverage.json"

        main(["--stubs", str(stubs), "--json", "-o", str(output)])

        assert json.loads(output.read_text())["classes"]

    def test_default_stubs(self, capsys):
        assert main([]) == 0

        assert "from the stubs in `indigo-stubs/`" in capsys.readouterr().out

    def test_argv_defaults_to_sys_argv(self, stubs, capsys, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["audit", "--stubs", str(stubs)])

        assert main() == 0

        assert "## `indigo.Device`" in capsys.readouterr().out

    def test_stubs_directory_missing(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exit_info:
            main(["--stubs", str(tmp_path / "nope-stubs")])

        assert exit_info.value.code == 2
        err = capsys.readouterr().err
        assert "no Indigo stubs found at" in err
        assert "nope-stubs" in err
        assert "pass --stubs" in err

    def test_stubs_directory_without_init(self, tmp_path):
        (tmp_path / "indigo-stubs").mkdir()

        with pytest.raises(SystemExit) as exit_info:
            main(["--stubs", str(tmp_path / "indigo-stubs")])

        assert exit_info.value.code == 2

    def test_does_not_write_output_on_error(self, tmp_path):
        output = tmp_path / "out.md"

        with pytest.raises(SystemExit):
            main(["--stubs", str(tmp_path), "-o", str(output)])

        assert not output.exists()


# MARK: python -m pytest_indigo.audit
class TestModuleEntryPoint:
    @pytest.fixture()
    def plain_import(self, monkeypatch):
        """
        runpy needs a loader with ``get_code``, which pytest's assertion-rewriting hook doesn't have. Hide the hook
        and the already imported ``__main__`` so runpy finds the regular source loader.
        """
        monkeypatch.setattr(
            sys,
            "meta_path",
            [f for f in sys.meta_path if type(f).__name__ != "AssertionRewritingHook"],
        )
        monkeypatch.delitem(sys.modules, "pytest_indigo.audit.__main__", raising=False)

    @pytest.mark.usefixtures("plain_import")
    def test_runs_main_and_exits_with_its_code(self, stubs, capsys, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["pytest_indigo.audit", "--stubs", str(stubs)])

        with pytest.raises(SystemExit) as exit_info:
            runpy.run_module("pytest_indigo.audit", run_name="__main__")

        assert exit_info.value.code == 0
        assert "## `indigo.Device`" in capsys.readouterr().out
