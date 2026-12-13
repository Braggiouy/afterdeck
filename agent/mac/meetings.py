"""Meeting controls: each app's own keyboard shortcuts, and Google Meet tabs in Chromium browsers."""
import re

from ..errors import ActionError
from .script import osascript

# Meeting apps have no shared API, so we press each one's own shortcuts. Apps are matched by bundle id: the new Teams
# runs as "MSTeams". Shortcuts are (key, with shift), always with ⌘. Zoom and Webex ask to confirm leaving, and Return
# could end the meeting for everyone, so they have no leave key.
TEAMS_KEYS = {'mic': ('m', True), 'camera': ('o', True), 'leave': ('h', True)}
MEETING_APPS = [
    ('com.microsoft.teams2', 'Teams', TEAMS_KEYS),
    ('com.microsoft.teams', 'Teams', TEAMS_KEYS),
    ('us.zoom.xos', 'Zoom', {'mic': ('a', True), 'camera': ('v', True)}),
    ('Cisco-Systems.Spark', 'Webex', {'mic': ('m', True), 'camera': ('v', True)}),
]

APP_KEY = '''
on run argv
  tell application id (item 1 of argv) to activate
  delay 0.3
  if (item 3 of argv) is "shift" then
    tell application "System Events" to keystroke (item 2 of argv) using {command down, shift down}
  else
    tell application "System Events" to keystroke (item 2 of argv) using {command down}
  end if
end run
'''

# Google Meet in a Chromium browser (they share Chrome's AppleScript dictionary). Leaving closes the Meet tab.
MEET_BROWSERS = [('com.google.Chrome', 'Google Chrome'), ('com.brave.Browser', 'Brave Browser'),
                 ('com.microsoft.edgemac', 'Microsoft Edge')]
MEET_URL = re.compile(r'https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}')
MEET_KEYS = {'mic': 'd', 'camera': 'e', 'leave': 'w'}

# The browser name comes from MEET_BROWSERS, never from the iPad. Inside the browser's tell block "tab" means a
# browser tab, so the separator is made outside it.
MEET_TABS = '''
set sep to ASCII character 9
tell application "%s"
  set out to ""
  repeat with w from 1 to count of windows
    repeat with t from 1 to count of tabs of window w
      set out to out & w & sep & t & sep & (URL of tab t of window w) & linefeed
    end repeat
  end repeat
  return out
end tell
'''

MEET_KEY = '''
on run argv
  tell application "%s"
    set w to window ((item 1 of argv) as integer)
    set active tab index of w to ((item 2 of argv) as integer)
    set index of w to 1
    activate
  end tell
  delay 0.3
  tell application "System Events" to keystroke (item 3 of argv) using {command down}
end run
'''


def press(kind):
    """Press the 'mic', 'camera' or 'leave' shortcut of the open meeting and return its app's name.

    A Google Meet tab wins over the apps, because Teams often runs all day without a meeting."""
    running = osascript('tell application "System Events" to get bundle identifier of every process whose background only is false')
    running = set(b.strip() for b in running.split(','))
    for bundle, browser in MEET_BROWSERS:
        if bundle in running:
            for line in osascript(MEET_TABS % browser).splitlines():
                parts = line.split('\t', 2)
                if len(parts) == 3 and MEET_URL.match(parts[2]):
                    osascript(MEET_KEY % browser, parts[0], parts[1], MEET_KEYS[kind])
                    return 'Google Meet'
    for bundle, name, keys in MEETING_APPS:
        if bundle in running:
            if kind not in keys:
                raise ActionError('Leave the meeting in {app} itself: it asks to confirm', app=name)
            key, shift = keys[kind]
            osascript(APP_KEY, bundle, key, 'shift' if shift else '')
            return name
    raise ActionError('No Teams, Zoom, Webex or Google Meet meeting is open')
