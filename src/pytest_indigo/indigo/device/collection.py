from collections.abc import Callable, Iterator
from typing import Any

from pytest_indigo.exceptions import NotImplementedException
from pytest_indigo.indigo.ids import IndigoIds

from ..base import ElemKey
from ..base.collection import _ElemCollection
from .models import (
    Device,
    DimmerDevice,
    MultiIODevice,
    RelayDevice,
    SensorDevice,
    SpeedControlDevice,
    SprinklerDevice,
    ThermostatDevice,
)

_CLASS_FILTERS: dict[str, type[Device]] = {
    "indigo.relay": RelayDevice,
    "indigo.dimmer": DimmerDevice,
    "indigo.sensor": SensorDevice,
    "indigo.speedcontrol": SpeedControlDevice,
    "indigo.thermostat": ThermostatDevice,
    "indigo.sprinkler": SprinklerDevice,
    "indigo.iodevice": MultiIODevice,
}
"""Device class filters. Each matches devices of exactly that class, so ``indigo.relay`` excludes dimmers."""


class DeviceList(_ElemCollection):
    """
    Collection of all Indigo devices (``indigo.devices``).

    The filter accepted by iter(), itervalues(), iterkeys(), keys() and len()
    is one of:

    - ``""``: every device
    - ``"self"``: devices owned by the active plugin
    - ``"self.<deviceTypeId>"``: devices of that type owned by the active plugin
      (``enabled`` is not a keyword, it is a device type ID like any other)
    - ``"<pluginId>"``: devices owned by that plugin
    - ``"<pluginId>.<deviceTypeId>"``: devices of that type owned by that plugin
    - ``"indigo.relay"``, ``"indigo.dimmer"``, ``"indigo.sensor"``,
      ``"indigo.speedcontrol"``, ``"indigo.thermostat"``, ``"indigo.sprinkler"``
      or ``"indigo.iodevice"``: devices of that class (``indigo.relay`` does not
      include dimmers)

    Any other filter raises NotImplementedException. The class filters and the
    ``<pluginId>`` filter were checked on a real Indigo server: ``indigo.relay``
    and ``indigo.dimmer`` don't overlap, and ``<pluginId>.enabled`` matches
    nothing unless a device type is called ``enabled``.
    """

    _element_type = Device

    def __init__(self, ids: IndigoIds, active_plugin_id: Callable[[], str]):
        super().__init__(ids)
        self._active_plugin_id = active_plugin_id

    def _add(self, elem: Device) -> None:
        super()._add(elem)
        elem._bind_active_plugin(self._active_plugin_id)

    def _check_filter(self, filter: str) -> None:
        if filter not in _CLASS_FILTERS and (
            filter.startswith("indigo.") or "," in filter
        ):
            raise NotImplementedException(
                f"The device filter {filter!r} has not been implemented by pytest-indigo!"
            )

    def _matches(self, elem: Device, filter: str) -> bool:
        if filter == "":
            return True

        if filter in _CLASS_FILTERS:
            return type(elem) is _CLASS_FILTERS[filter]

        if filter == "self":
            return elem.pluginId == self._active_plugin_id()

        if filter.startswith("self."):
            filter = f"{self._active_plugin_id()}.{filter.removeprefix('self.')}"

        return filter in (elem.pluginId, f"{elem.pluginId}.{elem.deviceTypeId}")

    def __getitem__(self, key: ElemKey) -> Device:
        return super().__getitem__(key)

    def __iter__(self) -> Iterator[Device]:
        return super().__iter__()

    def get(self, key: ElemKey, default: Any = None) -> Device | None:
        return super().get(key, default)

    def iter(self, filter: str = "") -> Iterator[Device]:
        return super().iter(filter)

    def itervalues(self, filter: str = "") -> Iterator[Device]:
        return super().itervalues(filter)
