"""Windows: ctypes calls into Windows itself, and PowerShell for what has no simple C API."""

# Permissions for features that only exist on a Mac, so the iPad shows their widgets greyed out.
UNSUPPORTED = ('reminders', 'shortcuts')
