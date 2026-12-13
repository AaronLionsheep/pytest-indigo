from importlib import resources

import pytest

from pytest_indigo.api_versions import ApiVersion, load, parse

VALID = """
["indigo.ServerInfo.waitUntilIdle"]
added = "1.12"
source = "https://www.indigodomo.com/indigo/api_release_notes/1.12"

["indigo.ActionGroupCmds.execute.event_data"]
added = "3.7"
source = "checked against Indigo 2025.1"
changed = "3.8"
note = "A note."
"""


class TestParse:
    def test_reads_entries(self):
        assert parse(VALID) == {
            "indigo.ServerInfo.waitUntilIdle": ApiVersion(
                "indigo.ServerInfo.waitUntilIdle",
                "1.12",
                "https://www.indigodomo.com/indigo/api_release_notes/1.12",
            ),
            "indigo.ActionGroupCmds.execute.event_data": ApiVersion(
                "indigo.ActionGroupCmds.execute.event_data",
                "3.7",
                "checked against Indigo 2025.1",
                changed="3.8",
                note="A note.",
            ),
        }

    def test_empty(self):
        assert parse("") == {}

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            ('["a.b"]\nadded = "1.0"', r"'a.b' is missing: source"),
            ('["a.b"]\nsource = "x"', r"'a.b' is missing: added"),
            ('["a.b"]', r"'a.b' is missing: added, source"),
            (
                '["a.b"]\nadded = "1.0"\nsource = "x"\nsince = "2"\nzed = 1',
                r"'a.b' has unknown fields: since, zed",
            ),
            (
                '["a.b"]\nadded = 1\nsource = "x"',
                r"'a.b' field 'added' must be a non-empty string",
            ),
            (
                '["a.b"]\nadded = "1.0"\nsource = ""',
                r"'a.b' field 'source' must be a non-empty string",
            ),
            (
                '["a.b"]\nadded = "one"\nsource = "x"',
                r"'a.b' field 'added' is not a version: 'one'",
            ),
            (
                '["a.b"]\nadded = "1.0"\nsource = "x"\nchanged = "1.x"',
                r"'a.b' field 'changed' is not a version: '1.x'",
            ),
            ('"a.b" = "1.0"', r"'a.b' must be a table with added and source"),
        ],
    )
    def test_invalid(self, text, message):
        with pytest.raises(ValueError, match=message):
            parse(text)

    @pytest.mark.parametrize("version", ["1", "1.20", "3.7", "3.0.1"])
    def test_versions_with_optional_minor_and_patch(self, version):
        entry = parse(f'["a.b"]\nadded = "{version}"\nsource = "x"')["a.b"]

        assert entry.added == version


class TestShippedMap:
    def test_loads_from_the_package(self):
        text = resources.files("pytest_indigo").joinpath("api_versions.toml")

        assert text.is_file()
        assert load() == parse(text.read_text())

    def test_is_not_empty(self):
        assert len(load()) > 20

    def test_keys_are_audit_member_names(self):
        for key in load():
            assert key.startswith("indigo."), key
            assert " " not in key

    def test_every_entry_cites_a_source(self):
        for entry in load().values():
            assert (
                entry.source.startswith(
                    "https://www.indigodomo.com/indigo/api_release_notes/"
                )
                or "checked" in entry.source
            ), entry.key

    def test_release_note_sources_match_the_version(self):
        for entry in load().values():
            if entry.source.startswith("https://"):
                assert entry.source.endswith(f"/{entry.added}"), entry.key

    def test_is_shipped_as_package_data(self):
        import tomllib
        from pathlib import Path

        pyproject = tomllib.loads(
            (Path(__file__).parents[1] / "pyproject.toml").read_text()
        )

        package_data = pyproject["tool"]["setuptools"]["package-data"]
        assert "api_versions.toml" in package_data["pytest_indigo"]
