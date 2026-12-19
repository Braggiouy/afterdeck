"""Time Machine: when the last backup ran, the one running now, and starting one."""
import time

from . import clock, host
from .errors import ActionError


def status():
    """Time Machine's state, with the last backup's day and time on the Mac's clock."""
    state = host.system.backup_status()
    last = state['last']
    state['last'] = {'day': clock.day(last), 'time': clock.hhmm(last), 'days': int((time.time() - last) // 86400)} if last else None
    state['today'] = clock.day()
    return state


def start():
    if not host.system.backup_status()['configured']:
        raise ActionError("Time Machine isn't set up on this Mac")
    host.system.start_backup()
    return status()
