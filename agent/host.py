"""The computer the agent runs on. Everything that talks to its operating system lives in one package per
platform, with the same modules and functions, and the rest of the agent reaches it only through here."""
from .mac import apps, audio, calendar, mail, meetings, music, pointer, reminders, shortcuts, stats, system  # noqa: F401
