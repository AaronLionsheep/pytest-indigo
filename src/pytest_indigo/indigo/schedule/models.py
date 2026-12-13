from __future__ import annotations

import datetime
from collections.abc import Iterator
from typing import Any

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.base.event import Event
from pytest_indigo.indigo.enums import kDateType, kTimeType


class Schedule(Event):
    """
    An Indigo time/date schedule.

    Exposed in Python as ``indigo.Schedule``.
    Properties defined in CEventSchedule_pyglue.cpp.
    """

    @property
    @not_implemented
    def dateType(self) -> kDateType:
        """Date type (one of indigo.kDateType.*)."""

    @dateType.setter
    @not_implemented
    def dateType(self, value: kDateType) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def timeType(self) -> kTimeType:
        """Time type (one of indigo.kTimeType.*)."""

    @timeType.setter
    @not_implemented
    def timeType(self, value: kTimeType) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def sunDelta(self) -> int:
        """Minutes offset from sunrise/sunset (positive = after, negative = before)."""

    @sunDelta.setter
    @not_implemented
    def sunDelta(self, value: int) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def randomizeBy(self) -> int:
        """Maximum random offset in minutes applied to the trigger time."""

    @randomizeBy.setter
    @not_implemented
    def randomizeBy(self, value: int) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def autoDelete(self) -> bool:
        """True if the schedule is automatically deleted after it fires."""

    @autoDelete.setter
    @not_implemented
    def autoDelete(self, value: bool) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def absoluteTime(self) -> datetime.time | None:
        """Absolute time of day for the schedule (when timeType is Absolute)."""

    @absoluteTime.setter
    @not_implemented
    def absoluteTime(self, value: datetime.time) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def absoluteDate(self) -> datetime.date | None:
        """Absolute date for the schedule (when dateType is Absolute)."""

    @absoluteDate.setter
    @not_implemented
    def absoluteDate(self, value: datetime.date) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def absoluteDateTime(self) -> datetime.datetime | None:
        """Combined absolute date and time for the schedule."""

    @property
    @not_implemented
    def nextExecution(self) -> datetime.datetime | None:
        """Datetime of the next scheduled execution, or None."""

    @not_implemented
    def refreshFromServer(self, waitUntilServerIdle: bool = False) -> None:
        """Refresh all schedule properties from the server."""

    @not_implemented
    def replaceOnServer(self) -> None:
        """Push local changes of the schedule to the server."""

    @not_implemented
    def replacePluginPropsOnServer(self, newProps: dict) -> None:
        """Replace the entire pluginProps dict on the server."""

    @min_api_version("2.3")
    @not_implemented
    def replaceSharedPropsOnServer(self, newProps: dict) -> None:
        """Replace the shared props dict on the server."""

    @min_api_version("3.6")
    @not_implemented
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yields (key, value) pairs so dict(schedule) works. Patched in by utils.py."""
