"""The Shortcuts app: listing and running Shortcuts, and the two that turn Focus (Do Not Disturb) on and off."""
import os
import plistlib
import re

from ..errors import ActionError, CommandError
from ..process import run

SHORTCUT_LINE = re.compile(r'^(.*) \(([0-9A-F-]{36})\)$', re.I)


def list_folder(folder):
    """The Shortcuts in a folder, as {'name', 'id'}."""
    found = []
    for line in run(['shortcuts', 'list', '--folder-name', folder, '--show-identifiers']).splitlines():
        match = SHORTCUT_LINE.match(line.strip())
        if match:
            found.append({'name': match.group(1), 'id': match.group(2)})
    return found


def run_shortcut(shortcut_id):
    run(['shortcuts', 'run', shortcut_id], timeout=60)


FOCUS_SHORTCUTS = {True: 'Afterdeck Focus On', False: 'Afterdeck Focus Off'}


def focus_shortcut(on):
    """A one-action Shortcut that turns Do Not Disturb on or off (macOS has no command for it)."""
    return {
        'WFWorkflowClientVersion': '1146.14',
        'WFWorkflowMinimumClientVersion': 900,
        'WFWorkflowIcon': {'WFWorkflowIconStartColor': 4282601983, 'WFWorkflowIconGlyphNumber': 59511},
        'WFWorkflowImportQuestions': [],
        'WFWorkflowInputContentItemClasses': [],
        'WFWorkflowTypes': [],
        'WFWorkflowActions': [{
            'WFWorkflowActionIdentifier': 'is.workflow.actions.dnd.set',
            'WFWorkflowActionParameters': {
                'Enabled': 1 if on else 0,
                'FocusModes': {'Identifier': 'com.apple.donotdisturb.mode.default', 'DisplayString': 'Do Not Disturb'},
            },
        }],
    }


def set_focus(on):
    try:
        run(['shortcuts', 'run', FOCUS_SHORTCUTS[bool(on)]], timeout=20)
    except CommandError:
        raise ActionError('Create a Shortcut named "{name}" with a Set Focus action', name=FOCUS_SHORTCUTS[bool(on)])


def focus_ready():
    """True once both Focus Shortcuts exist."""
    try:
        names = run(['shortcuts', 'list'], timeout=20).splitlines()
    except CommandError:
        return False
    return all(n in names for n in FOCUS_SHORTCUTS.values())


def setup_focus(base_dir):
    """Sign both Focus Shortcuts and open them: macOS asks on the Mac to add each one."""
    folder = os.path.join(base_dir, 'shortcuts')
    os.makedirs(folder, exist_ok=True)
    for on, name in FOCUS_SHORTCUTS.items():
        raw = os.path.join(folder, 'unsigned.shortcut')
        signed = os.path.join(folder, name + '.shortcut')  # the file name becomes the Shortcut's name
        with open(raw, 'wb') as f:
            plistlib.dump(focus_shortcut(on), f, fmt=plistlib.FMT_BINARY)
        run(['shortcuts', 'sign', '--mode', 'anyone', '--input', raw, '--output', signed], timeout=60)
        run(['open', signed])
