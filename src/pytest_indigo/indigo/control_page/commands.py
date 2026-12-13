from __future__ import annotations

from typing import Any

from pytest_indigo.decorators import not_implemented
from pytest_indigo.indigo.base import ElemKey
from pytest_indigo.indigo.collections import List
from pytest_indigo.indigo.control_page.models import ControlPage


class ControlPageCmds:
    """
    Command interface for control page operations (``indigo.controlPage``).
    Defined in CControlPage_pyglue.cpp.
    """

    @not_implemented
    def create(
        self, name: str = "", description: str = "", folder: ElemKey | None = None
    ) -> ControlPage:
        """Add a new control page to the Indigo Server."""

    @not_implemented
    def duplicate(self, elem: ElemKey, duplicateName: str = "") -> ControlPage:
        """Duplicate an existing control page."""

    @not_implemented
    def delete(self, elem: ElemKey) -> None:
        """Delete a control page from the Indigo Server."""

    @not_implemented
    def getDependencies(self, elem: ElemKey | List | tuple) -> Any:
        """Return all element dependencies for the given control page(s)."""

    @not_implemented
    def moveToFolder(self, elem: ElemKey, value: ElemKey) -> None:
        """Move a control page to a different folder."""

    @not_implemented
    def displayInRemoteUI(self, elem: ElemKey, value: bool) -> None:
        """Change a control page's remote UI display visibility."""
