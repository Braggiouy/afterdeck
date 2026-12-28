"""The computer the agent runs on. Everything that talks to its operating system lives in one package per
platform, with the same modules and functions, and the rest of the agent reaches it only through here."""
import sys

if sys.platform == 'win32':
    from .windows import UNSUPPORTED, apps, audio, calendar, mail, meetings, music, pointer, reminders, shortcuts, stats, system  # noqa: F401
    PLATFORM, NAME = 'windows', 'PC'
else:
    from .mac import UNSUPPORTED, apps, audio, calendar, mail, meetings, music, pointer, reminders, shortcuts, stats, system  # noqa: F401
    PLATFORM, NAME = 'mac', 'Mac'
