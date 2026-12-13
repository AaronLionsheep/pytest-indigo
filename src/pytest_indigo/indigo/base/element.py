from collections.abc import Callable
from copy import deepcopy
from typing import Any, Self

from pytest_indigo.decorators import min_api_version

from ..collections import Dict


class BaseElem:
    """
    Base class for all Indigo database elements (devices, variables, triggers,
    schedules, action groups, control pages, folders).

    Exposed in Python as ``indigo.BaseElem``.
    Properties defined in CListElem_pyglue.cpp.
    """

    __id: int
    __name: str
    __description: str
    __remote_display: bool
    __global_props: Dict
    __shared_props: Dict
    __server_ref: Self | None
    __active_plugin_id: Callable[[], str] | None

    def __init__(self, *args, **kwargs):
        raise RuntimeError("This class cannot be instantiated from Python")

    @classmethod
    def __create__(cls, id: int, name: str, server_ref: Self | None = None):
        instance = super().__new__(cls)

        # Fake our __init__ and initialize the instance
        instance.__id = id
        instance.__name = name
        instance.__description = ""
        instance.__remote_display = True
        instance.__global_props = Dict()
        instance.__shared_props = Dict()
        instance.__server_ref = server_ref
        instance.__active_plugin_id = None

        return instance

    def _copy_from_server(self) -> Self:
        """Returns a copy of this object with a reference to the server object."""
        copy = deepcopy(self)
        copy.__server_ref = self.__server_ref or self

        return copy

    def _server_object(self) -> Self:
        """The server object: the one this copy refers back to, or this object if it is the server's."""
        return self.__server_ref or self

    def _targets(self) -> list[Self]:
        """The objects a ``...OnServer`` change applies to: the server object and the object it was called on."""
        server = self._server_object()
        return [server] if server is self else [server, self]

    def _bind_active_plugin(self, active_plugin_id: Callable[[], str]) -> None:
        """Tell the element how to find the id of the active plugin, which scopes ``pluginProps``."""
        self.__active_plugin_id = active_plugin_id

    def _active_plugin(self) -> str:
        return self.__active_plugin_id() if self.__active_plugin_id else ""

    def _owned_by_active_plugin(self) -> bool:
        """
        Whether the active plugin owns this element, so it may change what only the owner can.

        An element that isn't in a collection yet has no active plugin to compare with, and one without an owner
        (a device a test creates without a plugin id) has nothing to compare, so both count as owned.
        """
        if self.__active_plugin_id is None or not self._owner_plugin():
            return True

        return self._active_plugin() == self._owner_plugin()

    def _owner_plugin(self) -> str:
        """The id of the plugin that owns this element. Only devices have an owner."""
        return ""

    def _plugin_props(self, plugin_id: str) -> Dict:
        return Dict(deepcopy(self.__global_props.get(plugin_id, {})))

    def _set_plugin_props(self, plugin_id: str, props: Any) -> None:
        self.__global_props[plugin_id] = Dict(deepcopy(props))

    def _set_shared_props(self, props: Any) -> None:
        self.__shared_props = Dict(deepcopy(props))

    @property
    def id(self) -> int:
        """Unique integer ID of the element."""
        return self.__id

    @property
    def name(self) -> str:
        """Display name of the element."""
        return self.__name

    @name.setter
    def name(self, value: str) -> None:
        self.__name = value

    @property
    def description(self) -> str:
        """Description string of the element."""
        return self.__description

    @description.setter
    def description(self, value: str) -> None:
        self.__description = value

    @property
    def remoteDisplay(self) -> bool:
        """Whether the element is displayed in remote UIs (Indigo Touch, web server)."""
        return self.__remote_display

    @remoteDisplay.setter
    def remoteDisplay(self, value: bool) -> None:
        self.__remote_display = value

    @property
    def globalProps(self) -> Dict:
        """Dict of all plugin-specific props (keyed by pluginId)."""
        return self.__global_props

    @property
    @min_api_version("1.20")
    def ownerProps(self) -> Dict:
        """
        Dict of props owned by the plugin that owns this element
        (same as pluginProps for plugins, but accessible by all).
        """
        return self._plugin_props(self._owner_plugin())

    @property
    def pluginProps(self) -> Dict:
        """
        Dict of props for the calling plugin (the plugin's own namespace
        within globalProps). Read-only; use replacePluginPropsOnServer()
        to persist changes.
        """
        return self._plugin_props(self._active_plugin())

    @property
    @min_api_version("2.3")
    def sharedProps(self) -> Dict:
        """
        Dict of shared props visible to all plugins. Read-only; use
        replaceSharedPropsOnServer() to persist changes.
        """
        return Dict(deepcopy(self.__shared_props))
