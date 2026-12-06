import inspect

import pytest

from pytest_indigo import IndigoMock
from pytest_indigo.indigo import enums

ENUM_NAMES = [enum.__name__ for enum in enums.ENUMS]


def test_every_enum_has_members():
    """A new enumeration class must be added to ENUMS to get members"""
    declared = [
        cls
        for _, cls in inspect.getmembers(enums, inspect.isclass)
        if issubclass(cls, int) and cls.__module__ == enums.__name__
    ]

    assert sorted(cls.__name__ for cls in declared) == sorted(ENUM_NAMES)


# MARK: indigo module
@pytest.mark.parametrize("name", ENUM_NAMES)
def test_on_indigo_mock(indigo: IndigoMock, name):
    assert getattr(indigo, name) is getattr(enums, name)


def test_import_from_indigo():
    """Plugins use enums at import time (ex: in module-level constants)"""
    import indigo  # pyright: ignore[reportMissingImports]

    assert indigo.kHvacMode.Cool is enums.kHvacMode.Cool


def test_kept_after_reset(indigo: IndigoMock):
    indigo.reset()

    assert indigo.kHvacMode is enums.kHvacMode


# MARK: Members
@pytest.mark.parametrize("enum", enums.ENUMS, ids=ENUM_NAMES)
def test_members_are_instances(enum):
    for name in enum.__annotations__:
        assert isinstance(getattr(enum, name), enum)


@pytest.mark.parametrize("enum", enums.ENUMS, ids=ENUM_NAMES)
def test_members_are_distinct(enum):
    members = [getattr(enum, name) for name in enum.__annotations__]

    assert len(set(members)) == len(members)


def test_values_follow_declaration_order():
    assert [
        enums.kProtocol.Insteon,
        enums.kProtocol.X10,
        enums.kProtocol.ZWave,
        enums.kProtocol.Plugin,
    ] == [0, 1, 2, 3]


def test_comparison():
    assert enums.kHvacMode.Cool == enums.kHvacMode.Cool
    assert enums.kHvacMode.Cool != enums.kHvacMode.Heat
    assert {enums.kHvacMode.Cool: "cool"}[enums.kHvacMode.Cool] == "cool"


def test_repr():
    assert repr(enums.kHvacMode.Cool) == "indigo.kHvacMode.Cool"


def test_repr_unknown_value():
    assert repr(enums.kHvacMode(99)) == "indigo.kHvacMode(99)"


def test_str():
    assert str(enums.kHvacMode.Cool) == "Cool"
    assert f"{enums.kFanMode.AlwaysOn}" == "AlwaysOn"


def test_str_unknown_value():
    assert str(enums.kHvacMode(99)) == "99"


def test_state_image_none_alias():
    """None is a keyword, so it can only be reached with getattr"""
    assert getattr(enums.kStateImageSel, "None") is enums.kStateImageSel.NoImage
