"""Afterdeck's own notification centre: meeting and battery alerts, plus anything a script posts to /api/notify.

macOS keeps other apps' notifications in a database only Full Disk Access can read, so they are not mirrored.
The list and a pending "Focus off" time are saved in the store, so restarting the agent loses neither.
"""
import collections
import threading
import time
from datetime import datetime

from . import events, host
from .errors import ActionError, CommandError

MEETING_LEAD = 5 * 60
STATE_FILE = 'notifications.json'


class Notifications:
    def __init__(self, hub, config, stats, store=None):
        self.hub = hub
        self.config = config
        self.stats = stats
        self.store = store
        self.items = collections.deque(maxlen=50)
        self.seq = 0
        self.focus = False
        self.focus_ready = False
        self.focus_end = None  # when Join's Focus turns off again; saved, so a restart can't leave Focus on
        self.focus_timer = None
        self.alerted = set()  # meeting start keys and 'battery', so each alert fires once
        self.watchers = []  # more alert sources (football), each a function called on every check
        self.watching = False  # a run of the watchers is under way
        self.lock = threading.Lock()
        self._load()

    # --- Saved state ----------------------------------------------------------

    def _load(self):
        state = self.store.read(STATE_FILE, {}) if self.store else {}
        if not isinstance(state, dict):
            return
        self.items.extend(n for n in state.get('items', []) if isinstance(n, dict) and 'id' in n)
        self.seq = max([int(state.get('seq') or 0)] + [n['id'] for n in self.items])
        end = state.get('focusEnd')
        if isinstance(end, (int, float)):
            # Join turned Focus on and the agent stopped before turning it off: finish the job.
            self.focus = True
            self.focus_end = end
            self._schedule_focus_off(end)

    def _save(self):
        if not self.store:
            return
        with self.lock:
            state = {'items': list(self.items), 'seq': self.seq, 'focusEnd': self.focus_end}
        try:
            self.store.write(STATE_FILE, state)
        except OSError:
            pass  # notifications still work, they just won't outlive a restart

    def snapshot(self):
        with self.lock:
            items = list(self.items)
        return {'items': items, 'focus': self.focus, 'focusReady': self.focus_ready}

    def _changed(self):
        self._save()
        snapshot = self.snapshot()
        self.hub.publish('notifications', snapshot)
        return snapshot

    def add(self, title, body='', app='Afterdeck', event=None, i18n=None):
        """i18n: {'title': [english, vars], 'body': [...]} for the agent's own alerts, which the iPad shows in its language."""
        title = str(title or '').strip()[:200]
        if not title:
            raise ActionError('A notification needs a title')
        with self.lock:
            self.seq += 1
            nid = self.seq
            item = {'id': nid, 'title': title, 'body': str(body or '')[:1000], 'app': str(app or 'Afterdeck')[:60],
                    'time': datetime.now().strftime('%H:%M'), 'event': event}
            if i18n:
                item['i18n'] = i18n
            self.items.appendleft(item)
        self._changed()
        return {'id': nid}

    def dismiss(self, nid=None):
        with self.lock:
            kept = [n for n in self.items if nid is not None and n['id'] != nid]
            self.items.clear()
            self.items.extend(kept)
        return self._changed()

    def set_focus(self, on):
        """The Focus switch. Flipping it by hand also cancels a pending "off" from Join."""
        self._cancel_focus_off()
        return self._apply_focus(on)

    def _apply_focus(self, on):
        host.shortcuts.set_focus(on)
        self.focus = bool(on)
        return self._changed()

    def focus_until(self, end):
        """Turn Focus on, and off again at `end`. Leaves it alone when it is already on or not set up."""
        if not self.focus_ready or self.focus:
            return False
        try:
            self._apply_focus(True)
        except ActionError:
            return False
        self.focus_end = end
        self._save()
        self._schedule_focus_off(end)
        return True

    def _schedule_focus_off(self, end):
        self._cancel_focus_off(keep_end=True)
        self.focus_timer = threading.Timer(max(0, end - time.time()), self._focus_off)
        self.focus_timer.daemon = True
        self.focus_timer.start()

    def _cancel_focus_off(self, keep_end=False):
        if self.focus_timer:
            self.focus_timer.cancel()
            self.focus_timer = None
        if not keep_end and self.focus_end is not None:
            self.focus_end = None
            self._save()

    def _focus_off(self):
        self.focus_timer = None
        self.focus_end = None
        try:
            self._apply_focus(False)
        except (ActionError, CommandError):
            self._save()

    def _run_watchers(self):
        """Run the other alert sources on a thread of their own: they reach the network, and a slow answer must not hold up
        the live music, volume and stats updates that share the check's thread. One run at a time."""
        if self.watching or not self.watchers:
            return
        self.watching = True

        def run():
            try:
                for watch in self.watchers:
                    try:
                        watch()
                    except Exception:  # one failing source must not stop the others
                        pass
            finally:
                self.watching = False

        threading.Thread(target=run, name='alerts', daemon=True).start()

    def check(self):
        """Live source: raises meeting and battery alerts while someone is listening."""
        if not self.focus_ready:
            self.focus_ready = host.shortcuts.focus_ready()
        permissions = self.config['permissions']
        if permissions.get('calendar'):
            try:
                upcoming = events.get_events(1)['events']
            except (ActionError, CommandError, ValueError):
                upcoming = []
            now = time.time()
            # Forget meetings that started over a day ago, so the set doesn't grow for as long as the agent runs.
            self.alerted = {k for k in self.alerted if k == 'battery' or k[1] > now - 86400}
            for e in upcoming:
                key = (e['title'], e['start'])
                if not e['allDay'] and 0 <= e['start'] - now <= MEETING_LEAD and key not in self.alerted:
                    self.alerted.add(key)
                    # A meeting link makes the notification a Join button on the iPad.
                    if e['location']:
                        body = ['Starts at {time} \u00b7 {location}', {'time': e['from'], 'location': e['location']}]
                    else:
                        body = ['Starts at {time}', {'time': e['from']}]
                    self.add(e['title'], fill(*body), 'Calendar', e['id'] if e['link'] else None, {'body': body})
        self._run_watchers()
        battery = self.stats.battery() if permissions.get('stats') else None
        if battery and battery['state'] == 'discharging' and battery['percent'] <= 15:
            if 'battery' not in self.alerted:
                self.alerted.add('battery')
                title = ['Mac battery low', {}]
                body = ['{percent}% remaining', {'percent': battery['percent']}]
                self.add(fill(*title), fill(*body), 'Battery', None, {'title': title, 'body': body})
        elif battery:
            self.alerted.discard('battery')
        return self.snapshot()


def fill(text, values):
    """English text with its {name} placeholders filled, for scripts and older iPads that read title and body as they are."""
    for key, value in values.items():
        text = text.replace('{%s}' % key, str(value))
    return text
