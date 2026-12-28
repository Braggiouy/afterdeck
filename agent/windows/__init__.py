"""Windows: ctypes calls into Windows itself, and PowerShell for what has no simple C API."""
from ..errors import ActionError

# Permissions for features that only exist on a Mac, or have no Windows version yet, so the iPad shows their widgets greyed out.
UNSUPPORTED = ('reminders', 'shortcuts', 'appearance', 'commands', 'speedtest', 'bluetooth', 'backup', 'screen',
               'downloads', 'drives', 'mail', 'photos', 'trackpad')


def mac_only(*args, **kwargs):
    """Stands in for a feature with no Windows version yet, should it be called anyway."""
    raise ActionError('This only works on macOS for now')
