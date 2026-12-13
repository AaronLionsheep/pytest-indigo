from __future__ import annotations

from typing import Any

from pytest_indigo.decorators import not_implemented
from pytest_indigo.indigo.base import ElemKey
from pytest_indigo.indigo.collections import List
from pytest_indigo.indigo.variable.models import Variable


class VariableCmds:
    """
    Command interface for variable operations (``indigo.variable``).
    Defined in CVariableElem_pyglue.cpp.
    """

    @not_implemented
    def create(
        self,
        name: str = "",
        value: str = "",
        readOnly: bool = False,
        folder: ElemKey | None = None,
    ) -> Variable:
        """Create a new variable on the Indigo Server."""

    @not_implemented
    def duplicate(self, elem: ElemKey, duplicateName: str = "") -> Variable:
        """Duplicate an existing variable."""

    @not_implemented
    def delete(self, elem: ElemKey) -> None:
        """Delete a variable from the Indigo Server."""

    @not_implemented
    def getDependencies(self, elem: ElemKey | List | tuple) -> Any:
        """Return all element dependencies for the given variable(s)."""

    @not_implemented
    def moveToFolder(self, elem: ElemKey, value: ElemKey) -> None:
        """Move a variable to a different folder."""

    @not_implemented
    def updateValue(self, elem: ElemKey, value: str) -> None:
        """Update the value of a variable on the server."""

    @not_implemented
    def displayInRemoteUI(self, elem: ElemKey, value: bool) -> None:
        """Change a variable's remote UI display visibility."""
