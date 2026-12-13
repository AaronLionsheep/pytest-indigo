from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.base.element import BaseElem


class ControlPage(BaseElem):
    """
    An Indigo control page.

    Exposed in Python as ``indigo.ControlPage``.
    Properties defined in CControlPage_pyglue.cpp.
    """

    @property
    @not_implemented
    def folderId(self) -> int:
        """ID of the folder containing this control page (0 = root)."""

    @property
    @not_implemented
    def hideTabBar(self) -> bool:
        """True if the tab bar is hidden in Indigo Touch."""

    @hideTabBar.setter
    @not_implemented
    def hideTabBar(self, value: bool) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def backgroundImage(self) -> str:
        """Background image file name."""

    @backgroundImage.setter
    @not_implemented
    def backgroundImage(self, value: str) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def backgroundColor(self) -> str:
        """Background color as a space-delimited hex string."""

    @property
    @not_implemented
    def width(self) -> int:
        """Width of the control page in pixels."""

    @property
    @not_implemented
    def height(self) -> int:
        """Height of the control page in pixels."""

    @not_implemented
    def refreshFromServer(self, waitUntilServerIdle: bool = False) -> None:
        """Refresh all control page properties from the server."""

    @not_implemented
    def replaceOnServer(self) -> None:
        """Push local changes of the control page to the server."""

    @not_implemented
    def replacePluginPropsOnServer(self, newProps: dict) -> None:
        """Replace the entire pluginProps dict on the server."""

    @min_api_version("2.3")
    @not_implemented
    def replaceSharedPropsOnServer(self, newProps: dict) -> None:
        """Replace the shared props dict on the server."""

    @not_implemented
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yields (key, value) pairs so dict(page) works. Patched in by utils.py."""
