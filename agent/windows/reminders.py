"""Apple Reminders only exists on a Mac."""
from ..errors import ActionError


def get_list(name=''):
    raise ActionError('Reminders from Apple Reminders need a Mac: use the checklist source instead')


def change(body):
    get_list()
