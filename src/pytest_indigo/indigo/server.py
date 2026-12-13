from __future__ import annotations

import datetime
import logging
from typing import Any, Tuple  # noqa: UP035

from pytest_indigo.decorators import (
    does_nothing,
    min_api_version,
    not_implemented,
    partially_implemented,
)
from pytest_indigo.indigo.collections import Dict
from pytest_indigo.indigo.enums import kLicenseStatus
from pytest_indigo.indigo.plugin import PluginInfo


class ServerInfo:
    """
    Server properties and commands (``indigo.server``).
    Documented in server_commands.txt (wiki).
    """

    def __init__(self, api_version: str):
        self._api_version = api_version

    # ---- Properties (read-only) ----
    @property
    @not_implemented
    def address(self) -> str:
        """IP address of the currently connected Indigo Server."""

    @property
    @min_api_version("1.7")
    def apiVersion(self) -> str:
        """Currently connected Indigo Server plugin API version string (e.g. "3.8")."""
        return self._api_version

    @property
    @not_implemented
    def connectionGood(self) -> bool:
        """True if the connection to the Indigo Server is currently good."""

    @property
    @min_api_version("2.5")
    @not_implemented
    def licenseStatus(self) -> kLicenseStatus:
        """License status (one of indigo.kLicenseStatus.*)."""

    @property
    @not_implemented
    def portNum(self) -> int:
        """Port number of the currently connected Indigo Server."""

    @property
    @not_implemented
    def version(self) -> str:
        """Version string of the currently connected Indigo Server."""

    # ---- Commands ----
    @not_implemented
    def broadcastToSubscribers(
        self, messageName: str, props: Dict | dict | None = None
    ) -> None:
        """Broadcast a message to all plugins subscribed to messageName."""

    @staticmethod
    def _getWSS() -> Dict:
        """Internal: return the web server settings dict. Only callable from the Web Server plugin."""

    @not_implemented
    def calculateSunrise(self, date: datetime.date | None = None) -> datetime.datetime:
        """
        Return a datetime representing sunrise for the given date,
        or the next sunrise if no date is provided.
        """

    @not_implemented
    def calculateSunset(self, date: datetime.date | None = None) -> datetime.datetime:
        """
        Return a datetime representing sunset for the given date,
        or the next sunset if no date is provided.
        """

    @not_implemented
    def getEventLogList(
        self,
        returnAsList: bool = False,
        lineCount: int = 1500,
        showTimeStamp: bool = True,
    ) -> str | list[Dict]:
        """
        Return the latest event log entries.
        If returnAsList is True, returns a list of dicts; otherwise a newline-delimited string.
        """

    @not_implemented
    def getDbName(self) -> str:
        """Return the current database name (without file extension)."""

    @not_implemented
    def getDbFilePath(self) -> str:
        """Return the POSIX path to the current database file (including extension)."""

    @not_implemented
    def getDeprecatedElems(self, includeWarnings: bool = False) -> Any:
        """Return the server's list of deprecated elements."""

    @min_api_version("1.10")
    @not_implemented
    def getInstallFolderPath(self) -> str:
        """Return the POSIX path to the current Indigo installation folder."""

    @not_implemented
    def getLogsFolderPath(self, pluginId: str | None = None) -> str:
        """Return the POSIX path to the server or plugin logs folder.
        Pass a pluginId to get that plugin's logs folder, or omit for the server logs folder.
        """

    @not_implemented
    def getLatitudeAndLongitude(self) -> Tuple[float, float]:  # noqa: UP006
        """Return (latitude, longitude) as a tuple of floats."""

    def getPlugin(self, pluginId: str) -> PluginInfo:
        """Return a PluginInfo object for the given plugin ID."""
        # Like Indigo, this works for any ID, even of a plugin that isn't installed
        return PluginInfo(pluginId)

    @min_api_version("2.4")
    @partially_implemented("An empty list is always returned.")
    def getPluginList(self) -> list[PluginInfo]:
        """Return a list of all enabled plugin instances."""
        return []

    @min_api_version("2.5")
    @not_implemented
    def getReflectorURL(self) -> str | None:
        """
        Return the active reflector URL string, or None if no reflector
        is configured or remote access is disabled.
        """

    @not_implemented
    def getSerialPorts(self, filter: str = "") -> dict:
        """
        Return a dict of serial ports where key = POSIX path, value = display name.
        Pass filter="indigo.ignoreBluetooth" to exclude Bluetooth ports.
        """

    @not_implemented
    def getTime(self) -> datetime.datetime:
        """Return a datetime representing the server's current time."""

    @min_api_version("2.6")
    @not_implemented
    def getWebServerURL(self) -> str:
        """
        Return the best URL string for the active Indigo Web Server.
        Order: reflector URL > Bonjour name > localhost. No trailing slash.
        """

    # pytest-indigo has no event log yet, so the entry is dropped. The plugin's logger calls this for every message, so
    # it must never raise.
    @min_api_version("2.4", params=["level"])
    @does_nothing
    def log(
        self,
        message: str,
        type: str = "",
        level: int = logging.INFO,
        isError: bool = False,
    ) -> None:
        """
        Write a log entry to the Indigo event log.
        Use level=logging.WARNING for orange text, level=logging.ERROR or isError=True for red.
        """

    @not_implemented
    def removeAllDelayedActions(self) -> None:
        """Remove all currently scheduled delayed actions."""

    @not_implemented
    def restartPlugin(self, message: str, isError: bool = False) -> None:
        """
        Tell the server to restart this plugin process.
        Can only be called from within a plugin.
        """

    @not_implemented
    def savePluginPrefs(self) -> None:
        """Immediately save plugin preferences to disk."""

    @not_implemented
    def sendEmailTo(
        self,
        addresses: str,
        subject: str = "",
        body: str = "",
    ) -> None:
        """
        Send an email using the SMTP settings configured in Indigo preferences.
        addresses is a semicolon-separated string of email addresses.
        """

    @not_implemented
    def speak(self, text: str, waitUntilDone: bool = True) -> None:
        """Speak a text string using the built-in speech synthesizer."""

    @not_implemented
    def stopPlugin(self, message: str, isError: bool = False) -> None:
        """
        Tell the server to shut down this plugin process (leaves plugin enabled
        but stopped). Can only be called from within a plugin.
        """

    @not_implemented
    def subscribeToLogBroadcasts(self) -> None:
        """
        Subscribe to all server event log broadcasts. Plugin's logBroadcast()
        method will be called for each log entry.
        """

    @min_api_version("1.12")
    @not_implemented
    def waitUntilIdle(self) -> None:
        """Block until the server has completed event processing and command sending."""


class HostInfo:
    """
    Internal host interface (``indigo.host``). Used by the plugin host process.
    Not intended for use in plugin code.
    """

    @property
    @not_implemented
    def debugMode(self) -> int:
        """Current plugin debug mode (class-level static property). Compare to kPluginDebugMode_* constants."""

    @property
    @not_implemented
    def version(self) -> str:
        """Plugin host version string."""

    @property
    @not_implemented
    def resourcesFolderPath(self) -> str:
        """Path to the plugin host resources folder."""

    @not_implemented
    def browserOpen(self, url: str) -> None:
        """Open *url* in the system default browser."""
