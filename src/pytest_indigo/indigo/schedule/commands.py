from __future__ import annotations

from typing import Any

from pytest_indigo.decorators import not_implemented
from pytest_indigo.indigo.base import ElemKey
from pytest_indigo.indigo.collections import Dict, List
from pytest_indigo.indigo.schedule.models import Schedule


class EventScheduleCmds:
    """
    Command interface for schedule operations (``indigo.schedule``).
    Defined in CEventSchedule_pyglue.cpp.
    """

    @not_implemented
    def create(
        self, name: str = "", description: str = "", folder: ElemKey | None = None
    ) -> Schedule:
        """Add a new schedule to the Indigo Server."""

    @not_implemented
    def duplicate(self, elem: ElemKey, duplicateName: str = "") -> Schedule:
        """Duplicate an existing schedule."""

    @not_implemented
    def delete(self, elem: ElemKey) -> None:
        """Delete a schedule from the Indigo Server."""

    @not_implemented
    def getDependencies(self, elem: ElemKey | List | tuple) -> Any:
        """Return all element dependencies for the given schedule(s)."""

    @not_implemented
    def moveToFolder(self, elem: ElemKey, value: ElemKey) -> None:
        """Move a schedule to a different folder."""

    @not_implemented
    def displayInRemoteUI(self, elem: ElemKey, value: bool) -> None:
        """Change a schedule's remote UI display visibility."""

    @not_implemented
    def enable(
        self, elem: ElemKey, value: bool, delay: int = 0, duration: int = 0
    ) -> None:
        """Enable or disable a schedule with optional delay and duration (in seconds)."""

    @not_implemented
    def execute(self, elem: ElemKey, schedule_data: Dict | dict | None = None) -> None:
        """
        Execute all actions in a schedule.
        schedule_data is an optional dict passed through the pipeline.
        """

    @not_implemented
    def removeDelayedActions(self, elem: ElemKey) -> None:
        """Remove all pending delayed actions started by this schedule."""
