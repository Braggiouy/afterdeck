"""Errors every part of the agent reports: the server turns them into HTTP 400 and 502 answers."""
from .i18n import fill


class ActionError(Exception):
    """The request was invalid (reported to the client as HTTP 400).

    text is English with {name} placeholders filled from values; the iPad shows it in its own language."""

    def __init__(self, text, **values):
        super().__init__(fill(text, values))
        self.text = text
        self.values = {k: str(v) for k, v in values.items()}


class NotFound(ActionError, LookupError):
    """Nothing matched what was asked for (also HTTP 400)."""


class CommandError(Exception):
    """A system command failed or could not run (reported as HTTP 502)."""


def described(e):
    """An exception as the JSON the iPad reads: the English text, and the template and values to word it with."""
    out = {'error': str(e)}
    if isinstance(e, ActionError):
        out['i18n'] = [e.text, e.values]
    return out
