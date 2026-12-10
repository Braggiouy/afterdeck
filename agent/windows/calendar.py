"""Calendar events from classic Outlook's default calendar through its COM interface.

The new Outlook for Windows has no such interface, so it would need a Microsoft sign-in instead."""
import json

from ..errors import ActionError, CommandError
from .script import powershell

NO_OUTLOOK = 'Outlook is not installed'

# Outlook's Restrict wants dates in the user's own short format, which ToString('g') gives. The body is cut short:
# it is only searched for a meeting link.
EVENTS = '''
try { $outlook = New-Object -ComObject Outlook.Application } catch { [Console]::Error.WriteLine('%s'); exit 1 }
$folder = $outlook.Session.GetDefaultFolder(9)
$items = $folder.Items
$items.IncludeRecurrences = $true
$items.Sort('[Start]')
$from = (Get-Date).Date
$to = $from.AddDays([int]$argv[0])
$found = $items.Restrict("[Start] < '" + $to.ToString('g') + "' AND [End] > '" + $from.ToString('g') + "'")
$events = foreach ($e in $found) {
  $notes = [string]$e.Body
  if ($notes.Length -gt 4000) { $notes = $notes.Substring(0, 4000) }
  @{ title = [string]$e.Subject; start = ([DateTimeOffset]$e.Start).ToUnixTimeSeconds();
     end = ([DateTimeOffset]$e.End).ToUnixTimeSeconds(); allDay = [bool]$e.AllDayEvent; calendar = $folder.Name;
     color = $null; location = [string]$e.Location; url = ''; notes = $notes; key = [string]$e.GlobalAppointmentID }
}
ConvertTo-Json -InputObject @($events) -Compress
''' % NO_OUTLOOK


def events(days):
    """Events from the start of today for `days` days, in the same shape as on the Mac."""
    try:
        return json.loads(powershell(EVENTS, days, timeout=60) or '[]')
    except CommandError as e:
        if NO_OUTLOOK in str(e):
            raise ActionError('The calendar needs the classic Outlook app for Windows, signed in to your account')
        raise
