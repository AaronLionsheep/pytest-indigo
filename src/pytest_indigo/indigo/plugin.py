from __future__ import annotations

from typing import Any

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.collections import Dict


class PluginInfo:
    """
    Metadata about an installed Indigo plugin.
    Returned by indigo.server.getPlugin() and indigo.server.getPluginList().
    Defined in CPlugin_pyglue.cpp.
    """

    def __init__(self, pluginId: str = "") -> None:
        self._plugin_id = pluginId

    @property
    def pluginId(self) -> str:
        """Unique plugin ID string."""
        return self._plugin_id

    @property
    @not_implemented
    def pluginDisplayName(self) -> str:
        """Human-readable plugin name."""

    @property
    @not_implemented
    def pluginFolderPath(self) -> str:
        """POSIX path to the plugin bundle."""

    @property
    @not_implemented
    def pluginVersion(self) -> str:
        """Plugin version string."""

    @property
    @not_implemented
    def pluginBundleId(self) -> str:
        """Bundle ID string of the plugin."""

    @property
    @not_implemented
    def serverApiVersion(self) -> str:
        """Minimum required server API version string."""

    @property
    @not_implemented
    def apiVersion(self) -> str:
        """Plugin API version string."""

    @property
    @not_implemented
    def priority(self) -> int:
        """Plugin load priority."""

    @property
    @not_implemented
    def debuggingEnabled(self) -> bool:
        """True if debugging is enabled for the plugin."""

    @property
    @not_implemented
    def isLoaded(self) -> bool:
        """True if the plugin process is loaded."""

    @property
    @not_implemented
    def storeDescription(self) -> str:
        """Plugin Store description."""

    @property
    @not_implemented
    def storeReleaseNotesURL(self) -> str:
        """URL to plugin release notes."""

    @property
    @not_implemented
    def storeDownloadURL(self) -> str:
        """URL to download the plugin."""

    @property
    @not_implemented
    def storeChangelogURL(self) -> str:
        """URL to the plugin changelog."""

    @property
    @not_implemented
    def updateAvailable(self) -> bool:
        """True if a plugin update is available in the Plugin Store."""

    @property
    @not_implemented
    def latestVersion(self) -> str:
        """Latest version string available in the Plugin Store."""

    @min_api_version("2.4")
    @not_implemented
    def isInstalled(self) -> bool:
        """Return True if the plugin is installed."""

    @not_implemented
    def isEnabled(self) -> bool:
        """Return True if the plugin is enabled."""

    @not_implemented
    def isRunning(self) -> bool:
        """Return True if the plugin process is currently running."""

    @not_implemented
    def restart(self, waitUntilDone: bool = True) -> None:
        """Restart the plugin process."""

    @not_implemented
    def restartAndDebug(self, waitUntilDone: bool = True) -> None:
        """Restart the plugin process in debug mode."""

    @not_implemented
    def executeAction(
        self,
        actionTypeId: str,
        deviceId: int = 0,
        props: Dict | dict | None = None,
        waitUntilDone: bool = True,
    ) -> Dict | str | None:
        """
        Execute a plugin-defined action by type ID.
        Returns a dict or str of results, or None if waitUntilDone is False.
        """


class CallbackCompleteHandler:
    """
    Passed to plugin callback methods that use the broadcastToSubscribers /
    returnResult pattern. Defined in CHandlerCompleteData_pyglue.cpp.
    """

    @property
    @not_implemented
    def messageName(self) -> str:
        """Name of the broadcast message."""

    @property
    @not_implemented
    def replyTarget(self) -> str:
        """Identifier of the reply target."""

    @not_implemented
    def returnResult(self, result: Any) -> None:
        """Return a result to the broadcast subscriber."""

    @not_implemented
    def returnException(self, exception: Exception) -> None:
        """Return an exception to the broadcast subscriber."""
