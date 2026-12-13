from pytest_indigo.indigo.base import ElemKey
from pytest_indigo.indigo.base.lookup import _ElemLookup

from .models import Folder


class FolderCmds(_ElemLookup):
    """
    Command interface for folder operations, also behaves as a collection.
    Do not instantiate directly; use the pre-created instances
    (e.g. ``indigo.devices.folders``).
    """

    _element_type = Folder

    # --- command interface ---
    def create(self, name: str = "") -> Folder:
        """Add a new folder to the Indigo Server."""
        # Create a folder with a default name
        if name == "":
            try:
                return self.create("new folder")
            except ValueError:
                pass

            i = 1
            while True:
                try:
                    return self.create(f"new folder {i}")
                except ValueError:
                    i += 1

        # Ensure the desired name is unique
        for folder in self._elements.values():
            if folder.name == name:
                raise ValueError("NameNotUniqueError")

        id = next(self._ids)
        folder = Folder.__create__(id=id, name=name)

        self._elements[id] = folder

        return folder._copy_from_server()

    def duplicate(self, elem: ElemKey, duplicateName: str = "") -> Folder:
        """Duplicate an existing folder on the Indigo Server."""
        return self.create(duplicateName)

    def delete(self, elem: ElemKey, deleteAllChildren: bool = False) -> None:
        """Delete an existing folder from the Indigo Server."""
        folder = self.get(elem)
        if folder is None:
            if isinstance(elem, int):
                raise ValueError(
                    f"ElementNotFoundError -- could not find device with element ID {elem}"
                )
            elif isinstance(elem, str):
                raise ValueError(
                    f'ElementNotFoundError -- could not find device "{elem}"'
                )
            else:
                raise ValueError(
                    f"ElementNotFoundError -- could not find device with element ID {elem.id}"
                )

        if deleteAllChildren:
            # TODO: Delete children?
            raise NotImplementedError()

        del self._elements[folder.id]

    def displayInRemoteUI(self, elem: ElemKey, value: bool) -> None:
        """Change a folder's remote UI display visibility."""
        folder = self.get(elem)
        if folder is None:
            if isinstance(elem, int):
                raise ValueError(
                    f"ElementNotFoundError -- could not find device with element ID {elem}"
                )
            elif isinstance(elem, str):
                raise ValueError(
                    f'ElementNotFoundError -- could not find device "{elem}"'
                )
            else:
                raise ValueError(
                    f"ElementNotFoundError -- could not find device with element ID {elem.id}"
                )

        self._elements[folder.id].remoteDisplay = value
