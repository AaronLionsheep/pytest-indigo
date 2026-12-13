from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.base.element import BaseElem


class Event(BaseElem):
    """
    Base class for all Indigo event elements (triggers and schedules).

    Exposed in Python as ``indigo.Event``.
    Properties defined in CEventBase_pyglue.cpp.
    """

    @property
    @not_implemented
    def folderId(self) -> int:
        """ID of the folder containing this event (0 = root)."""

    @property
    @not_implemented
    def configured(self) -> bool:
        """True if the event has been fully configured."""

    @configured.setter
    @not_implemented
    def configured(self, value: bool) -> None:
        """Owning plugin only: set the configured state directly on the local object,
        then call replaceOnServer() to persist."""

    @property
    @not_implemented
    def enabled(self) -> bool:
        """True if the event is enabled for Indigo processing. Set locally then call replaceOnServer(); also use indigo.trigger.enable() / indigo.schedule.enable()."""

    @enabled.setter
    @not_implemented
    def enabled(self, value: bool) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def upload(self) -> bool:
        """True if the event is uploaded to remote UI. Set locally then call replaceOnServer(). Always False for plugin triggers."""

    @upload.setter
    @not_implemented
    def upload(self, value: bool) -> None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def suppressLogging(self) -> bool:
        """True if event execution logging is suppressed. Set locally then call replaceOnServer()."""

    @suppressLogging.setter
    @not_implemented
    def suppressLogging(self, value: bool) -> None:
        """Not implemented by pytest-indigo."""

    @min_api_version("3.6")
    @not_implemented
    def __iter__(self) -> Iterator[tuple[str, Any]]:
        """Yields (key, value) pairs so dict(trigger/schedule) works. Patched in by utils.py."""
