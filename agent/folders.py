"""Reading a folder on the computer for a widget."""
import os

from . import host
from .errors import ActionError


def entries(path, name):
    """The folder's entries, none when it isn't there. name says which folder in the error when macOS keeps it private."""
    try:
        return list(os.scandir(path))
    except (FileNotFoundError, NotADirectoryError):
        return []
    except PermissionError:
        raise ActionError('Allow access to {folder} on the Mac: {pane}', folder=name,
                          pane=host.system.privacy_pane('Files and Folders')) from None
