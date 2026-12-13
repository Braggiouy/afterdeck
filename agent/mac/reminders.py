"""Apple Reminders through AppleScript. User text always travels as arguments, never inside the script source."""
import re

from ..errors import ActionError
from .script import osascript

LIST_SCRIPT = '''
on run argv
  tell application "Reminders"
    if (item 1 of argv) is "" then
      set l to default list
    else
      set l to list (item 1 of argv)
    end if
    -- Ids and names come from two queries, so a reminder added, ticked or deleted in between would pair them
    -- wrongly: read the ids again, and start over while they differ.
    repeat 3 times
      set ids to id of (reminders of l whose completed is false)
      set names to name of (reminders of l whose completed is false)
      if (id of (reminders of l whose completed is false)) is ids and (count of names) is (count of ids) then exit repeat
      set ids to missing value
    end repeat
    if ids is missing value then error "The reminders list kept changing while it was read"
    set out to name of l
    repeat with i from 1 to count of ids
      set out to out & (character id 30) & (item i of ids) & (character id 31) & (item i of names)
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


# The list comes back with the ASCII record and unit separators between reminders and their fields, because a
# reminder's name can hold a line break or a tab, which split one reminder into a broken second one.
RECORD, UNIT = '\x1e', '\x1f'


def parse_list(out):
    records = out.split(RECORD)
    items = []
    for record in records[1:]:
        rid, _, title = record.partition(UNIT)
        if rid:
            items.append({'id': rid, 'text': title})
    return {'list': records[0], 'items': items}


def get_list(name=''):
    return parse_list(osascript(LIST_SCRIPT, name, timeout=20))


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
        osascript(ADD_SCRIPT, body.get('list') or '', text[:500], timeout=20)
    elif action == 'complete':
        osascript(COMPLETE_SCRIPT, _checked_id(body.get('id')), timeout=20)
    elif action == 'delete':
        osascript(DELETE_SCRIPT, _checked_id(body.get('id')), timeout=20)
    else:
        raise ActionError('Unknown reminders action')
    return get_list(body.get('list') or '')
