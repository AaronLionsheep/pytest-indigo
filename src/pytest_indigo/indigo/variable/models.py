from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.base.element import BaseElem


class Variable(BaseElem):
    """
    An Indigo variable.

    Exposed in Python as ``indigo.Variable``.
    Properties defined in CVariableElem_pyglue.cpp.
    """

    @property
    @not_implemented
    def value(self) -> str:
        """The current string value of the variable."""

    @value.setter
    @not_implemented
    def value(self, v: str) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def readOnly(self) -> bool:
        """True if the variable is read-only (set at creation via indigo.variable.create())."""

    @property
    @not_implemented
    def folderId(self) -> int:
        """ID of the folder containing this variable (0 = root)."""

    @not_implemented
    def refreshFromServer(self, waitUntilServerIdle: bool = False) -> None:
        """Refresh all variable properties from the server."""

    @not_implemented
    def replaceOnServer(self) -> None:
        """Push local changes of the variable to the server."""

    @not_implemented
    def replacePluginPropsOnServer(self, newProps: dict) -> None:
        """Replace the entire pluginProps dict on the server."""

    @min_api_version("2.3")
    @not_implemented
    def replaceSharedPropsOnServer(self, newProps: dict) -> None:
        """Replace the shared props dict on the server."""

    @not_implemented
    def getValue(self, typeFunc: type) -> Any:
        """Return the variable value converted using the specified type function (e.g. int, float)."""

    @not_implemented
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yields (key, value) pairs so dict(var) works. Patched in by utils.py."""
