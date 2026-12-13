from pytest_indigo.indigo.folder.commands import FolderCmds
from pytest_indigo.indigo.ids import IndigoIds

from .lookup import _ElemLookup


class _ElemCollection(_ElemLookup):
    """
    Base class for all Indigo element collection objects
    (indigo.devices, indigo.variables, etc.).

    Supports dict-like access by element ID (int), name (str) or element.
    Iteration yields element values (not keys).

    The optional *filter* argument accepted by iter(), itervalues(),
    iterkeys(), keys(), and len() selects which elements are included. It is
    not a Python expression: each collection supports a fixed set of filter
    strings (``indigo.devices`` documents its own), and the empty string
    includes everything. A filter pytest-indigo does not support raises
    NotImplementedException rather than silently matching nothing.
    """

    folders: "FolderCmds"

    def __init__(self, ids: IndigoIds):
        super().__init__(ids)
        self.folders = FolderCmds(ids=ids)
        self._subscribed_to_changes = False

    def subscribeToChanges(self) -> None:
        """
        Subscribe the calling plugin to change notifications for this collection.

        The subscription is recorded, but changes are not delivered yet.
        """
        self._subscribed_to_changes = True
