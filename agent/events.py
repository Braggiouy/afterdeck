"""Calendar events from the Mac's Calendar accounts (iCloud, Google, Exchange...) via EventKit."""
import json
import time
from datetime import datetime

from .actions import ActionError
from .macos import CommandError, run

# EventKit expands recurring events, which Calendar.app's AppleScript dictionary does not.
EVENTS_SCRIPT = '''
ObjC.import('EventKit');
ObjC.import('AppKit');
function hex(c) {
  c = c && c.colorUsingColorSpace($.NSColorSpace.sRGBColorSpace);
  if (!c) { return null; }
  return '#' + [c.redComponent, c.greenComponent, c.blueComponent].map(function (v) {
    return ('0' + Math.round(v * 255).toString(16)).slice(-2);
  }).join('');
}
function run(argv) {
  if (Number($.EKEventStore.authorizationStatusForEntityType($.EKEntityTypeEvent)) !== 3) { return 'denied'; }
  var store = $.EKEventStore.alloc.init;
  var start = $.NSCalendar.currentCalendar.startOfDayForDate($.NSDate.date);
  var end = start.dateByAddingTimeInterval(Number(argv[0]) * 86400);
  var events = store.eventsMatchingPredicate(store.predicateForEventsWithStartDateEndDateCalendars(start, end, $()));
  var out = [];
  for (var i = 0; i < events.count; i++) {
    var e = events.objectAtIndex(i);
    out.push({ title: ObjC.unwrap(e.title) || '', start: e.startDate.timeIntervalSince1970, end: e.endDate.timeIntervalSince1970,
      allDay: e.allDay, calendar: ObjC.unwrap(e.calendar.title) || '', color: hex(e.calendar.color),
      location: ObjC.unwrap(e.location) || '' });
  }
  return JSON.stringify(out);
}
'''

# Asks macOS for access once; the dialog appears on the Mac.
REQUEST_SCRIPT = '''
ObjC.import('EventKit');
ObjC.import('AppKit');
function run() {
  var store = $.EKEventStore.alloc.init;
  var done = false;
  store.requestFullAccessToEventsWithCompletion(function () { done = true; });
  var until = $.NSDate.dateWithTimeIntervalSinceNow(60);
  while (!done && $.NSDate.date.compare(until) < 0) {
    $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.2));
  }
}
'''

CACHE_SECONDS = 60
_cache = {}


def get_events(days=1):
    days = max(1, min(14, int(days)))
    hit = _cache.get(days)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    out = run(['osascript', '-l', 'JavaScript', '-e', EVENTS_SCRIPT, str(days)]).strip()
    if out == 'denied':
        try:
            run(['osascript', '-l', 'JavaScript', '-e', REQUEST_SCRIPT], timeout=70)
        except CommandError:
            pass
        raise ActionError('Allow calendar access on the Mac: System Settings > Privacy & Security > Calendars')
    now = time.time()
    events = []
    for e in sorted(json.loads(out), key=lambda e: (e['start'], not e['allDay'])):
        if e['end'] <= now:
            continue
        # Local wall-clock times from the Mac: the iPad's own clock and zone may be off.
        e['day'] = datetime.fromtimestamp(max(e['start'], now) if e['allDay'] else e['start']).strftime('%Y-%m-%d')
        e['from'] = datetime.fromtimestamp(e['start']).strftime('%H:%M')
        e['to'] = datetime.fromtimestamp(e['end']).strftime('%H:%M')
        events.append(e)
    data = {'events': events, 'today': datetime.now().strftime('%Y-%m-%d')}
    _cache[days] = (time.time(), data)
    return data
