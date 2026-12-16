"""Calendar events from the Mac's Calendar accounts (iCloud, Google, Exchange...) via EventKit."""
import json
import platform

from ..errors import ActionError, CommandError
from .script import jxa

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
      location: ObjC.unwrap(e.location) || '', url: e.URL.isNil() ? '' : ObjC.unwrap(e.URL.absoluteString),
      notes: ObjC.unwrap(e.notes) || '', key: ObjC.unwrap(e.eventIdentifier) || '' });
  }
  return JSON.stringify(out);
}
'''

# Asks macOS for access once; the dialog appears on the Mac. macOS 14 renamed the request, and macOS 12 and 13
# only have the old one, so without it they never show the dialog.
REQUEST_SCRIPT = '''
ObjC.import('EventKit');
ObjC.import('AppKit');
function run() {
  var store = $.EKEventStore.alloc.init;
  var done = false;
  var finished = function () { done = true; };
  if (store.respondsToSelector('requestFullAccessToEventsWithCompletion:')) {
    store.requestFullAccessToEventsWithCompletion(finished);
  } else {
    store.requestAccessToEntityTypeCompletion($.EKEntityTypeEvent, finished);
  }
  var until = $.NSDate.dateWithTimeIntervalSinceNow(60);
  while (!done && $.NSDate.date.compare(until) < 0) {
    $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.2));
  }
}
'''


def privacy_pane():
    """Where to allow calendar access: macOS 13 renamed System Preferences, and its privacy section with it."""
    try:
        major = int(platform.mac_ver()[0].split('.')[0])
    except ValueError:
        major = 0
    if major and major < 13:
        return 'System Preferences > Security & Privacy > Privacy > Calendars'
    return 'System Settings > Privacy & Security > Calendars'


def events(days):
    """Events from the start of today for `days` days: title, start, end (Unix times), allDay, calendar, color,
    location, url, notes and key (the same for every occurrence of a recurring event)."""
    out = jxa(EVENTS_SCRIPT, days)
    if out == 'denied':
        try:
            jxa(REQUEST_SCRIPT, timeout=70)
        except CommandError:
            pass
        raise ActionError('Allow calendar access on the Mac: {pane}', pane=privacy_pane())
    return json.loads(out)
