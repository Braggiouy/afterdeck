"""Apple Reminders only exists on a Mac."""
from ..errors import ActionError


def get_list(name=''):
    raise ActionError('Apple Reminders only work on macOS: use the checklist source instead')


def change(body):
    get_list()
