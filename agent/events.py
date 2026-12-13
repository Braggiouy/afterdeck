"""Today's and the coming days' events, with their meeting links, in the computer's local time."""
import re
import time

from . import clock, host
from .cache import Cache
from .errors import ActionError

# Video-call links, searched in the event's URL, location and notes.
MEETING_LINK = re.compile(r'https://(?:[\w-]+\.)*(?:zoom\.us|teams\.microsoft\.com|teams\.live\.com|meet\.google\.com|webex\.com)/[^\s<>"\'\])]+')

CACHE_SECONDS = 60
_cache = Cache(CACHE_SECONDS)


def get_events(days=1):
    days = max(1, min(14, int(days)))
    data = _cache.get(days, lambda: _events(days))
    return dict(data, now=time.time())  # lets the iPad count down with the Mac's clock


def _events(days):
    found = host.calendar.events(days)
    now = time.time()
    events = []
    for e in sorted(found, key=lambda e: (e['start'], not e['allDay'])):
        if e['end'] <= now:
            continue
        # Local wall-clock times from the Mac: the iPad's own clock and zone may be off. An event that is already
        # running (an all-day one, or a meeting that began before midnight) belongs to today, so it can be joined.
        e['day'] = clock.day(max(e['start'], now))
        e['from'] = clock.hhmm(e['start'])
        e['to'] = clock.hhmm(e['end'])
        # Recurring events share an identifier, so the start time tells them apart.
        e['id'] = '%s@%d' % (e.pop('key'), e['start'])
        link = MEETING_LINK.search(' '.join((e.pop('url'), e['location'], e.pop('notes'))))
        e['link'] = link.group(0) if link else None
        events.append(e)
    return {'events': events, 'today': clock.day()}


def join(event_id):
    """Open an event's meeting link on the Mac. Only links found in the calendar can be opened."""
    for e in get_events(2)['events']:
        if e['id'] == event_id:
            if not e['link']:
                raise ActionError('This event has no meeting link')
            return e
    raise ActionError('Event not found')
