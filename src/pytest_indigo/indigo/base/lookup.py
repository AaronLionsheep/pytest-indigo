from collections.abc import Iterator
from typing import Any, ClassVar

from pytest_indigo.exceptions import NotImplementedException
from pytest_indigo.indigo.ids import IndigoIds

from . import ElemKey
from .element import BaseElem


class _ElemLookup:
    """
    Lookup logic shared by the element collections (``indigo.devices``, etc.)
    and the folder collections (``indigo.devices.folders``, etc.).

    Elements are stored by ID. Lookups return copies that refer back to the
    server object, as Indigo does.
    """

    _element_type: ClassVar[type[BaseElem]] = BaseElem
    """The type of element held by the collection. Used to validate keys."""

    def __init__(self, ids: IndigoIds):
        self._ids = ids
        self._elements: dict[int, Any] = {}

    def _add(self, elem: BaseElem) -> None:
        """Add *elem* to the collection (the "server" copy)."""
        self._elements[elem.id] = elem

    def _check_filter(self, filter: str) -> None:
        """
        Raise NotImplementedException if *filter* isn't supported. Only the
        empty filter is supported by default; collections that support more
        override this and _matches().
        """
        if filter != "":
            raise NotImplementedException(
                f"The filter {filter!r} has not been implemented by pytest-indigo "
                f"for {type(self).__name__}!"
            )

    def _matches(self, elem: Any, filter: str) -> bool:
        """Whether *elem* passes the (already checked) *filter*."""
        return True

    def _filtered(self, filter: str) -> list[Any]:
        # Checked up front so an unsupported filter raises even if the collection is empty
        self._check_filter(filter)
        return [e for e in self._elements.values() if self._matches(e, filter)]

    # --- collection interface ---
    def __getitem__(self, key: ElemKey) -> Any:
        if isinstance(key, int) and not isinstance(key, bool):
            try:
                return self._elements[key]._copy_from_server()
            except KeyError:
                raise KeyError(f"'key id {key} not found in database'")
        elif isinstance(key, str):
            for elem in self._elements.values():
                if elem.name == key:
                    return elem._copy_from_server()

            raise KeyError(f"'key name {key} not found in database'")
        elif isinstance(key, self._element_type):
            try:
                return self._elements[key.id]._copy_from_server()
            except KeyError:
                raise KeyError(f"'key id {key.id} not found in database'")
        elif key is None:
            raise KeyError("required elem or key type was None")
        else:
            raise TypeError(
                "elem or key type must be either an elem integer ID, elem string name, or elem instance"
            )

    def __contains__(self, key: object) -> bool:
        if key is None:
            return False

        if isinstance(key, bool) or not isinstance(key, (int, str, self._element_type)):
            raise TypeError(
                "elem or key type must be either an elem integer ID, elem string name, or elem instance"
            )

        for elem in self._elements.values():
            if (
                isinstance(key, int)
                and elem.id == key
                or isinstance(key, str)
                and elem.name == key
                or isinstance(key, self._element_type)
                and elem.name == key.name
            ):
                return True

        return False

    def __iter__(self) -> Iterator[Any]:
        return self.iter()

    def __len__(self) -> int:
        return len(self._elements)

    def get(self, key: ElemKey, default: Any = None) -> Any:
        """Return element by key, or *default* if not found."""
        try:
            return self[key]
        except KeyError:
            return default

    def keys(self, filter: str = "") -> list[int]:
        """Return a list of element IDs, optionally filtered."""
        return [elem.id for elem in self._filtered(filter)]

    def has_key(self, key: ElemKey) -> bool:
        """Return True if *key* exists in the collection."""
        return key in self

    def iter(self, filter: str = "") -> Iterator[Any]:
        """Iterate element copies with an optional filter."""
        return iter([elem._copy_from_server() for elem in self._filtered(filter)])

    def itervalues(self, filter: str = "") -> Iterator[Any]:
        """Alias for iter()."""
        return self.iter(filter)

    def iterkeys(self, filter: str = "") -> Iterator[int]:
        """Iterate element IDs with an optional filter."""
        return iter(self.keys(filter))

    def len(self, filter: str = "") -> int:
        """Return the number of elements, optionally filtered."""
        return len(self._filtered(filter))

    def getName(self, key: int) -> str:
        """Return the name for element *key* (ID), or '' if not found."""
        if elem := self.get(key):
            return elem.name

        return ""

    def getId(self, name: str) -> int:
        """Return the ID for element *name*, or 0 if not found."""
        if elem := self.get(name):
            return elem.id

        return 0
