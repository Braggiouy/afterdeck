"""The Shortcuts app only exists on a Mac, and Windows lets no app turn Do Not Disturb on or off."""
from ..errors import ActionError


def list_folder(folder):
    return []


def run_shortcut(shortcut_id):
    raise ActionError('Shortcuts only work on macOS')


def set_focus(on):
    raise ActionError('Windows doesn\'t let apps turn Do Not Disturb on or off')


def focus_ready():
    return False


def setup_focus(base_dir):
    set_focus(True)
