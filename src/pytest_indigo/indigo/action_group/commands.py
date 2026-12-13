from __future__ import annotations

from typing import Any

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.action_group.models import ActionGroup
from pytest_indigo.indigo.base import ElemKey
from pytest_indigo.indigo.collections import Dict, List


class ActionGroupCmds:
    """
    Command interface for action group operations (``indigo.actionGroup``).
    Defined in CActionGroup_pyglue.cpp.
    """

    @not_implemented
    def create(
        self, name: str = "", description: str = "", folder: ElemKey | None = None
    ) -> ActionGroup:
        """Add a new action group to the Indigo Server."""

    @not_implemented
    def duplicate(self, elem: ElemKey, duplicateName: str = "") -> ActionGroup:
        """Duplicate an existing action group."""

    @not_implemented
    def delete(self, elem: ElemKey) -> None:
        """Delete an action group from the Indigo Server."""

    @not_implemented
    def getDependencies(self, elem: ElemKey | List | tuple) -> Any:
        """Return all element dependencies for the given action group(s)."""

    @not_implemented
    def moveToFolder(self, elem: ElemKey, value: ElemKey) -> None:
        """Move an action group to a different folder."""

    @not_implemented
    def displayInRemoteUI(self, elem: ElemKey, value: bool) -> None:
        """Change an action group's remote UI display visibility."""

    @min_api_version("3.7", params=["event_data"])
    @not_implemented
    def execute(self, elem: ElemKey, event_data: Dict | dict | None = None) -> None:
        """
        Execute all actions in an action group.
        event_data is an optional dict passed through the pipeline.
        """
