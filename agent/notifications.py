"""Afterdeck's own notification centre: meeting and battery alerts, plus anything a script posts to /api/notify.

macOS keeps other apps' notifications in a database only Full Disk Access can read, so they are not mirrored.
"""
import collections
import os
import plistlib
import threading
import time
from datetime import datetime

from . import events
from .actions import ActionError
from .macos import CommandError, run

MEETING_LEAD = 5 * 60
FOCUS_SHORTCUTS = {True: 'Afterdeck Focus On', False: 'Afterdeck Focus Off'}


def focus_shortcut(on):
    """A one-action Shortcut that turns Do Not Disturb on or off (macOS has no command for it)."""
    return {
        'WFWorkflowClientVersion': '1146.14',
        'WFWorkflowMinimumClientVersion': 900,
        'WFWorkflowIcon': {'WFWorkflowIconStartColor': 4282601983, 'WFWorkflowIconGlyphNumber': 59511},
        'WFWorkflowImportQuestions': [],
        'WFWorkflowInputContentItemClasses': [],
        'WFWorkflowTypes': [],
        'WFWorkflowActions': [{
            'WFWorkflowActionIdentifier': 'is.workflow.actions.dnd.set',
            'WFWorkflowActionParameters': {
                'Enabled': 1 if on else 0,
                'FocusModes': {'Identifier': 'com.apple.donotdisturb.mode.default', 'DisplayString': 'Do Not Disturb'},
            },
        }],
    }


class Notifications:
    def __init__(self, hub, config, stats):
        self.hub = hub
        self.config = config
        self.stats = stats
        self.items = collections.deque(maxlen=50)
        self.seq = 0
        self.focus = False
        self.focus_ready = False
        self.alerted = set()  # meeting start keys and 'battery', so each alert fires once
        self.lock = threading.Lock()

    def snapshot(self):
        with self.lock:
            items = list(self.items)
        return {'items': items, 'focus': self.focus, 'focusReady': self.focus_ready}

    def _changed(self):
        snapshot = self.snapshot()
        self.hub.publish('notifications', snapshot)
        return snapshot

    def add(self, title, body='', app='Afterdeck', event=None):
        title = str(title or '').strip()[:200]
        if not title:
            raise ActionError('A notification needs a title')
        with self.lock:
            self.seq += 1
            nid = self.seq
            self.items.appendleft({'id': nid, 'title': title, 'body': str(body or '')[:1000], 'app': str(app or 'Afterdeck')[:60],
                                   'time': datetime.now().strftime('%H:%M'), 'event': event})
        self._changed()
        return {'id': nid}

    def dismiss(self, nid=None):
        with self.lock:
            kept = [n for n in self.items if nid is not None and n['id'] != nid]
            self.items.clear()
            self.items.extend(kept)
        return self._changed()

    def set_focus(self, on):
        try:
            run(['shortcuts', 'run', FOCUS_SHORTCUTS[bool(on)]], timeout=20)
        except CommandError:
            raise ActionError('Create a Shortcut named "%s" with a Set Focus action' % FOCUS_SHORTCUTS[bool(on)])
        self.focus = bool(on)
        return self._changed()

    def focus_until(self, end):
        """Turn Focus on, and off again at `end`. Leaves it alone when it is already on or not set up."""
        if not self.focus_ready or self.focus:
            return False
        try:
            self.set_focus(True)
        except ActionError:
            return False
        timer = threading.Timer(max(0, end - time.time()), self._focus_off)
        timer.daemon = True
        timer.start()
        return True

    def _focus_off(self):
        try:
            self.set_focus(False)
        except ActionError:
            pass

    def setup_focus(self, base_dir):
        """Sign both Focus Shortcuts and open them: macOS asks on the Mac to add each one."""
        folder = os.path.join(base_dir, 'shortcuts')
        os.makedirs(folder, exist_ok=True)
        for on, name in FOCUS_SHORTCUTS.items():
            raw = os.path.join(folder, 'unsigned.shortcut')
            signed = os.path.join(folder, name + '.shortcut')  # the file name becomes the Shortcut's name
            with open(raw, 'wb') as f:
                plistlib.dump(focus_shortcut(on), f, fmt=plistlib.FMT_BINARY)
            run(['shortcuts', 'sign', '--mode', 'anyone', '--input', raw, '--output', signed], timeout=60)
            run(['open', signed])
        return {'ok': True}

    def _check_focus_ready(self):
        try:
            names = run(['shortcuts', 'list'], timeout=20).splitlines()
        except CommandError:
            return
        self.focus_ready = all(n in names for n in FOCUS_SHORTCUTS.values())

    def check(self):
        """Live source: raises meeting and battery alerts while someone is listening."""
        if not self.focus_ready:
            self._check_focus_ready()
        permissions = self.config['permissions']
        if permissions.get('calendar'):
            try:
                upcoming = events.get_events(1)['events']
            except (ActionError, CommandError, ValueError):
                upcoming = []
            now = time.time()
            for e in upcoming:
                key = (e['title'], e['start'])
                if not e['allDay'] and 0 <= e['start'] - now <= MEETING_LEAD and key not in self.alerted:
                    self.alerted.add(key)
                    # A meeting link makes the notification a Join button on the iPad.
                    self.add(e['title'], 'Starts at %s%s' % (e['from'], ' · ' + e['location'] if e['location'] else ''), 'Calendar',
                             e['id'] if e['link'] else None)
        battery = self.stats.battery() if permissions.get('stats') else None
        if battery and battery['state'] == 'discharging' and battery['percent'] <= 15:
            if 'battery' not in self.alerted:
                self.alerted.add('battery')
                self.add('Mac battery low', '%d%% remaining' % battery['percent'], 'Battery')
        elif battery:
            self.alerted.discard('battery')
        return self.snapshot()
