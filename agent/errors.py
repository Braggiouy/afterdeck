"""Errors every part of the agent reports: the server turns them into HTTP 400 and 502 answers."""


class ActionError(Exception):
    """The request was invalid (reported to the client as HTTP 400)."""


class CommandError(Exception):
    """A system command failed or could not run (reported as HTTP 502)."""
