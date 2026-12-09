"""Apple Reminders through AppleScript. User text always travels as arguments, never inside the script source."""
import re

from .actions import ActionError
from .macos import run

LIST_SCRIPT = '''
on run argv
  tell application "Reminders"
    if (item 1 of argv) is "" then
      set l to default list
    else
      set l to list (item 1 of argv)
    end if
    set ids to id of (reminders of l whose completed is false)
    set names to name of (reminders of l whose completed is false)
    set out to name of l
    repeat with i from 1 to count of ids
      set out to out & linefeed & (item i of ids) & tab & (item i of names)
    end repeat
    return out
  end tell
end run
'''

ADD_SCRIPT = '''
on run argv
  tell application "Reminders"
    if (item 1 of argv) is "" then
      set l to default list
    else
      set l to list (item 1 of argv)
    end if
    make new reminder at end of l with properties {name:(item 2 of argv)}
  end tell
end run
'''

COMPLETE_SCRIPT = 'on run argv\n  tell application "Reminders" to set completed of reminder id (item 1 of argv) to true\nend run'
DELETE_SCRIPT = 'on run argv\n  tell application "Reminders" to delete reminder id (item 1 of argv)\nend run'

REMINDER_ID = re.compile(r'^x-apple-reminder://[\w-]+$')


def _osascript(script, *args):
    return run(['osascript', '-e', script] + [str(a) for a in args], timeout=20).strip()


def get_list(name=''):
    lines = _osascript(LIST_SCRIPT, name).split('\n')
    items = []
    for line in lines[1:]:
        rid, _, title = line.partition('\t')
        if rid:
            items.append({'id': rid, 'text': title})
    return {'list': lines[0], 'items': items}


def _checked_id(rid):
    if not isinstance(rid, str) or not REMINDER_ID.match(rid):
        raise ActionError('Invalid reminder id')
    return rid


def change(body):
    action = body.get('action')
    if action == 'add':
        text = str(body.get('text') or '').strip()
        if not text:
            raise ActionError('Empty reminder')
        _osascript(ADD_SCRIPT, body.get('list') or '', text[:500])
    elif action == 'complete':
        _osascript(COMPLETE_SCRIPT, _checked_id(body.get('id')))
    elif action == 'delete':
        _osascript(DELETE_SCRIPT, _checked_id(body.get('id')))
    else:
        raise ActionError('Unknown reminders action')
    return get_list(body.get('list') or '')
