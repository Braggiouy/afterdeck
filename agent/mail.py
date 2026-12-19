"""Unread mail in Apple Mail's inboxes, and opening a message there."""
import re

from . import clock, host
from .cache import Cache
from .errors import NotFound

LIMIT = 8
_cache = Cache(30, max_items=1)
_listed = set()  # ids of the messages last sent to the iPad: the only ones it can open


def sender_name(sender):
    """'Ana Pérez <ana@example.com>' as 'Ana Pérez'; an address alone stays as it is."""
    match = re.match(r'\s*"?([^"<]*?)"?\s*<([^>]*)>', sender or '')
    if not match:
        return (sender or '').strip()
    return match.group(1) or match.group(2)


def unread():
    data = _cache.get('unread', lambda: host.mail.unread(LIMIT))
    if not data['running']:
        return {'running': False}
    _listed.clear()
    _listed.update(m['id'] for m in data['latest'])
    latest = [{'id': m['id'], 'sender': sender_name(m['sender']), 'subject': m['subject'], 'account': m['account'],
               'day': clock.day(m['at']), 'time': clock.hhmm(m['at'])} for m in data['latest']]
    return {'running': True, 'total': sum(a['unread'] for a in data['accounts']), 'accounts': data['accounts'],
            'latest': latest, 'today': clock.day()}


def open_message(message_id):
    if message_id not in _listed:
        raise NotFound('That message is no longer unread')
    host.mail.open_message(message_id)
    _cache.clear()  # it is read now
    return {'ok': True}
