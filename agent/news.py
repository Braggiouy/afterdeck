"""Headlines from an RSS or Atom feed."""
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

from . import clock, fetch
from .cache import Cache
from .errors import ActionError

CACHE_SECONDS = 900
MAX_FEED = 2 * 1024 * 1024
LIMIT = 30

_cache = Cache(CACHE_SECONDS, max_items=16)


def _name(el):
    return el.tag.rsplit('}', 1)[-1]  # without its namespace: Atom's and RSS 1.0's tags have one


def _text(el, name):
    child = next((c for c in el if _name(c) == name), None)
    return ''.join(child.itertext()).strip() if child is not None else ''


def _link(entry):
    """RSS keeps the link as text, Atom in href (an entry can also list links to other things, by rel)."""
    for c in entry:
        if _name(c) != 'link':
            continue
        if c.get('href') and c.get('rel', 'alternate') == 'alternate':
            return c.get('href')
        if (c.text or '').strip():
            return c.text.strip()
    return ''


def _when(text):
    """A timestamp for an RSS date ('Mon, 28 Dec 2026 14:00:00 GMT') or an Atom one ('2026-12-28T14:00:00Z')."""
    if not text:
        return None
    try:
        return parsedate_to_datetime(text).timestamp()
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None


def parse(data):
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise ActionError('That address is not a news feed') from None
    if _name(root) not in ('rss', 'feed', 'RDF'):
        raise ActionError('That address is not a news feed')
    channel = next((c for c in root if _name(c) == 'channel'), root)  # RSS 2.0 has one; Atom keeps all at the top
    items = []
    for entry in (e for e in root.iter() if _name(e) in ('item', 'entry')):
        title = _text(entry, 'title')
        if not title:
            continue
        when = _when(_text(entry, 'pubDate') or _text(entry, 'published') or _text(entry, 'updated') or _text(entry, 'date'))
        items.append({'title': title, 'link': _link(entry),
                      'day': clock.day(when) if when else None, 'time': clock.hhmm(when) if when else None})
        if len(items) == LIMIT:
            break
    return {'title': _text(channel, 'title'), 'items': items}


def headlines(url):
    url = (url or '').strip()
    if not url:
        raise ActionError('Add a feed address in the widget settings')
    feed = _cache.get(url, lambda: parse(fetch.get_bytes(url, MAX_FEED, via=fetch.PUBLIC)), keep_stale=True)
    return dict(feed, today=clock.day())
