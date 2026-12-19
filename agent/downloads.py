"""The newest files in the Downloads folder, opened or shown on the computer by name."""
import os

from . import clock, host
from .errors import ActionError, NotFound

FOLDER = os.path.expanduser('~/Downloads')
LIMIT = 30
PARTIAL = ('.crdownload', '.download', '.part')  # still downloading
# Apps, installers and scripts are only shown in the folder: opening one runs it.
RUNNABLE = ('.app', '.command', '.mpkg', '.pkg', '.sh', '.terminal', '.tool', '.workflow')


def _added(entry):
    stat = entry.stat()
    return getattr(stat, 'st_birthtime', stat.st_ctime)  # when it arrived; a download can keep an old modified date


def _entries():
    try:
        return [e for e in os.scandir(FOLDER) if not e.name.startswith('.') and not e.name.endswith(PARTIAL)]
    except FileNotFoundError:
        return []


def recent():
    files = []
    for entry in sorted(_entries(), key=_added, reverse=True)[:LIMIT]:
        added = _added(entry)
        runnable = entry.name.lower().endswith(RUNNABLE)
        folder = entry.is_dir() and not runnable  # an app is a folder too
        files.append({'name': entry.name, 'folder': folder, 'size': None if folder else entry.stat().st_size,
                      'day': clock.day(added), 'time': clock.hhmm(added), 'runnable': runnable})
    return {'files': files, 'today': clock.day()}


def _path(name):
    """Only a name that is in the folder now: never a path the iPad makes up."""
    if not isinstance(name, str) or name not in {e.name for e in _entries()}:
        raise NotFound('{name} is no longer in Downloads', name=name)
    return os.path.join(FOLDER, name)


def open_file(name):
    path = _path(name)
    if name.lower().endswith(RUNNABLE):
        raise ActionError('Open {name} on the Mac itself: it would run', name=name)
    host.system.open_file(path)
    return {'ok': True}


def reveal(name):
    host.system.reveal(_path(name))
    return {'ok': True}
