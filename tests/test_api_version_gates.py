"""Every gate the version map lists, refused one version below and allowed from its version on."""

import warnings
from dataclasses import dataclass
from typing import Any

import pytest

from pytest_indigo import IndigoMock
from pytest_indigo.audit import run
from pytest_indigo.audit.resolve import Status, lookup
from pytest_indigo.exceptions import ApiVersionException, NotImplementedException
from pytest_indigo.mock import IndigoMock as FreshMock


@dataclass(frozen=True)
class Gated:
    key: str
    added: str
    value: Any
    """What the class or module holds: a function, a property, a staticmethod or a class."""
    in_class: bool
    param: str | None
    status: Status


def gated_members() -> list[Gated]:
    result = run()
    mock = FreshMock()
    owners = [
        (owner.name, owner.runtime, True) for owner in result.classes if owner.runtime
    ] + [
        (
            module.name,
            mock
            if module.name == "indigo"
            else lookup(mock, module.name.removeprefix("indigo.")),
            False,
        )
        for module in result.modules
    ]
    members = {
        owner.name: owner.members for owner in [*result.classes, *result.modules]
    }

    found = []
    for name, target, in_class in owners:
        for member in members[name]:
            for gate in member.gates:
                if gate.added and gate.enforced:
                    key = f"{name}.{member.name}" + (
                        f".{gate.param}" if gate.param else ""
                    )
                    found.append(
                        Gated(
                            key,
                            gate.added,
                            lookup(target, member.name),
                            in_class,
                            gate.param,
                            member.status,
                        )
                    )
    return found


GATED = gated_members()


def version_before(version: str) -> str:
    major, _, minor = version.partition(".")
    if int(minor or 0) > 0:
        return f"{major}.{int(minor) - 1}"
    return f"{int(major) - 1}.99"


def use(gated: Gated) -> None:
    """Use the member the way a plugin would, passing the gated parameter if there is one."""
    value = gated.value
    if isinstance(value, property):
        value.fget(None)
    elif isinstance(value, type):
        value()
    else:
        function = value.__func__ if isinstance(value, staticmethod) else value
        args = (None,) if gated.in_class and value is function else ()
        kwargs = {gated.param: None} if gated.param else {}
        function(*args, **kwargs)


def use_past_the_gate(gated: Gated) -> None:
    """Use the member, ignoring what its body does with made-up arguments: the gate only has to let it through."""
    try:
        use(gated)
    except ApiVersionException:  # pragma: no cover
        raise
    except Exception:  # noqa: BLE001
        return


def set_version(indigo: IndigoMock, version: str) -> None:
    indigo.server._api_version = version


def test_the_map_has_gates_to_test():
    assert len(GATED) > 20


@pytest.mark.parametrize("gated", GATED, ids=lambda gated: gated.key)
class TestGates:
    def test_refused_one_version_below(self, indigo: IndigoMock, gated: Gated):
        set_version(indigo, version_before(gated.added))

        with pytest.raises(ApiVersionException, match=gated.added):
            use(gated)

    def test_allowed_from_its_version(self, indigo: IndigoMock, gated: Gated):
        set_version(indigo, gated.added)

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if gated.status is Status.NOT_IMPLEMENTED:
                with pytest.raises(NotImplementedException):
                    use(gated)
            else:
                use_past_the_gate(gated)

    def test_allowed_on_a_newer_version(self, indigo: IndigoMock, gated: Gated):
        set_version(indigo, "99")

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            use_past_the_gate(gated)


class TestVersionBefore:
    @pytest.mark.parametrize(
        ("version", "before"),
        [("3.7", "3.6"), ("1.20", "1.19"), ("3.0", "2.99"), ("2", "1.99")],
    )
    def test_before(self, version, before):
        assert version_before(version) == before
