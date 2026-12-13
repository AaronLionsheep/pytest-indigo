from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.base.element import BaseElem


class ActionGroup(BaseElem):
    """
    An Indigo action group.

    Exposed in Python as ``indigo.ActionGroup``.
    Properties defined in CActionGroup_pyglue.cpp.
    """

    @property
    @not_implemented
    def folderId(self) -> int:
        """ID of the folder containing this action group (0 = root)."""

    @not_implemented
    def refreshFromServer(self, waitUntilServerIdle: bool = False) -> None:
        """Refresh all action group properties from the server."""

    @not_implemented
    def replaceOnServer(self) -> None:
        """Push local changes of the action group to the server."""

    @not_implemented
    def replacePluginPropsOnServer(self, newProps: dict) -> None:
        """Replace the entire pluginProps dict on the server."""

    @min_api_version("2.3")
    @not_implemented
    def replaceSharedPropsOnServer(self, newProps: dict) -> None:
        """Replace the shared props dict on the server."""

    @not_implemented
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yields (key, value) pairs so dict(action_group) works. Patched in by utils.py."""
