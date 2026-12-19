"""Windows: ctypes calls into Windows itself, and PowerShell for what has no simple C API."""

# Permissions for features that only exist on a Mac, or have no Windows version yet, so the iPad shows their widgets greyed out.
UNSUPPORTED = ('reminders', 'shortcuts', 'appearance', 'commands', 'speedtest', 'bluetooth', 'backup', 'screen')
