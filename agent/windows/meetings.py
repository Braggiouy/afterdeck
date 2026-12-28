"""Meeting controls: each app's own keyboard shortcuts, sent with WScript.Shell after bringing its window forward.

Browsers don't tell other apps which tab is open, so Google Meet can't be found here, unlike on the Mac."""
from ..errors import ActionError
from .script import powershell

# (process name, app, {kind: SendKeys keys}); ^ is Ctrl, + is Shift and % is Alt. New Teams runs as ms-teams.
# Zoom and Webex ask to confirm leaving, so they have no leave key.
TEAMS_KEYS = {'mic': '^+m', 'camera': '^+o', 'leave': '^+h'}
MEETING_APPS = [
    ('ms-teams', 'Teams', TEAMS_KEYS),
    ('Teams', 'Teams', TEAMS_KEYS),
    ('Zoom', 'Zoom', {'mic': '%a', 'camera': '%v'}),
    ('CiscoCollabHost', 'Webex', {'mic': '^m', 'camera': '^+v'}),
]

# Prints the first of the given processes that has a window, or nothing.
FIND = '''
foreach ($name in $argv) {
  $p = Get-Process -Name $name -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
  if ($p) { $name; exit }
}
'''

PRESS = '''
$p = Get-Process -Name $argv[0] | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
$shell = New-Object -ComObject WScript.Shell
if (-not $shell.AppActivate($p.Id)) { [Console]::Error.WriteLine('Could not bring ' + $argv[0] + ' forward'); exit 1 }
Start-Sleep -Milliseconds 300
$shell.SendKeys($argv[1])
'''


def press(kind):
    """Press the 'mic', 'camera' or 'leave' shortcut of the open meeting app and return its name."""
    running = powershell(FIND, *[process for process, _, _ in MEETING_APPS])
    for process, name, keys in MEETING_APPS:
        if process == running:
            if kind not in keys:
                raise ActionError('Leave the meeting in {app} itself: it asks to confirm', app=name)
            powershell(PRESS, process, keys[kind])
            return name
    raise ActionError('No Teams, Zoom or Webex meeting is open')
