"""Today's and the coming days' events, with their meeting links, in the computer's local time."""
import re
import time
from datetime import datetime

from . import host
from .errors import ActionError

# Video-call links, searched in the event's URL, location and notes.
MEETING_LINK = re.compile(r'https://(?:[\w-]+\.)*(?:zoom\.us|teams\.microsoft\.com|teams\.live\.com|meet\.google\.com|webex\.com)/[^\s<>"\'\])]+')

CACHE_SECONDS = 60
_cache = {}


def get_events(days=1):
    days = max(1, min(14, int(days)))
    hit = _cache.get(days)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return dict(hit[1], now=time.time())  # lets the iPad count down with the Mac's clock
    found = host.calendar.events(days)
    now = time.time()
    events = []
    for e in sorted(found, key=lambda e: (e['start'], not e['allDay'])):
        if e['end'] <= now:
            continue
        # Local wall-clock times from the Mac: the iPad's own clock and zone may be off. An event that is already
        # running (an all-day one, or a meeting that began before midnight) belongs to today, so it can be joined.
        e['day'] = datetime.fromtimestamp(max(e['start'], now)).strftime('%Y-%m-%d')
        e['from'] = datetime.fromtimestamp(e['start']).strftime('%H:%M')
        e['to'] = datetime.fromtimestamp(e['end']).strftime('%H:%M')
        # Recurring events share an identifier, so the start time tells them apart.
        e['id'] = '%s@%d' % (e.pop('key'), e['start'])
        link = MEETING_LINK.search(' '.join((e.pop('url'), e['location'], e.pop('notes'))))
        e['link'] = link.group(0) if link else None
        events.append(e)
    data = {'events': events, 'today': datetime.now().strftime('%Y-%m-%d')}
    _cache[days] = (time.time(), data)
    return dict(data, now=time.time())


def join(event_id):
    """Open an event's meeting link on the Mac. Only links found in the calendar can be opened."""
    for e in get_events(2)['events']:
        if e['id'] == event_id:
            if not e['link']:
                raise ActionError('This event has no meeting link')
            return e
    raise ActionError('Event not found')
