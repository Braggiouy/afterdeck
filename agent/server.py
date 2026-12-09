"""HTTP server: the dashboard's static files plus the JSON API."""
import collections
import hmac
import json
import os
import queue
import re
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import __version__, actions, events, reminders, weather
from .icons import IconCache
from .live import Hub
from .notifications import Notifications
from .actions import ActionError
from .macos import CommandError

MAX_BODY = 1024 * 1024
DATA_ID = re.compile(r'^[\w-]{1,64}$')
CONTENT_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.json': 'application/json',
}

Raw = collections.namedtuple('Raw', 'data ctype')


class App:
    def __init__(self, config, store, stats, web_dir, templates, verbose=False):
        self.config = config
        self.store = store
        self.stats = stats
        self.web_dir = os.path.realpath(web_dir)
        self.templates = templates
        self.verbose = verbose
        self.data_lock = threading.Lock()
        self.paused = False  # set while the Mac is on an untrusted network
        self.icons = IconCache(store.base_dir)
        self.hub = Hub()
        self.notifications = Notifications(self.hub, config, stats)
        self.hub.add('music', actions.music_status, lambda d: 2 if d.get('state') == 'playing' else 5)
        self.hub.add('audio', actions.get_volume, 2)
        self.hub.add('stats', stats.get, 2)
        self.hub.add('notifications', self.notifications.check, 30)

    def layout(self):
        layout = self.store.read('layout.json')
        if layout is None:
            layout = default_layout(self.templates)
            self.store.write('layout.json', layout)
        return layout


def default_layout(templates):
    pages = []
    count = 0
    for i, template in enumerate(templates, 1):
        widgets = []
        for w in template['widgets']:
            count += 1
            widgets.append(dict(w, id='w%d' % count, settings=dict(w.get('settings', {}))))
        pages.append({'id': 'p%d' % i, 'name': template['name'], 'widgets': widgets})
    return {'version': 1, 'settings': {}, 'pages': pages}


def validate_layout(layout):
    pages = layout.get('pages')
    if not isinstance(pages, list) or not pages:
        raise ActionError('Layout needs at least one page')
    for page in pages:
        if (not isinstance(page, dict) or not isinstance(page.get('name'), str)
                or not isinstance(page.get('widgets'), list)):
            raise ActionError('Invalid page')
        for w in page['widgets']:
            if (not isinstance(w, dict) or not DATA_ID.match(str(w.get('id', '')))
                    or not isinstance(w.get('type'), str)):
                raise ActionError('Invalid widget')
            if not all(isinstance(w.get(k), int) and w[k] >= 0 for k in ('x', 'y', 'w', 'h')):
                raise ActionError('Invalid widget position')


def data_id(query):
    wid = query.get('id', '')
    if not DATA_ID.match(wid):
        raise ActionError('Invalid id')
    return wid


# --- Route handlers: (app, query, body) -> JSON-able result or Raw ----------

def bootstrap(app, query, body):
    return {
        'layout': app.layout(),
        'permissions': app.config['permissions'],
        'templates': app.templates,
        'host': app.stats.host,
        'version': __version__,
    }


def save_layout(app, query, body):
    validate_layout(body)
    app.store.write('layout.json', body)
    return {'ok': True}


def tz_time(app, query, body):
    """Mac clock and UTC offset (local zone if tz is blank): Safari 9 has no Intl, and old iPads drift."""
    name = query.get('tz', '').strip()
    if name:
        try:
            now = datetime.now(ZoneInfo(name))
        except (ZoneInfoNotFoundError, ValueError):
            raise ActionError('Unknown time zone: %s' % name)
    else:
        now = datetime.now().astimezone()
    return {'tz': name, 'offset': int(now.utcoffset().total_seconds()), 'now': int(time.time() * 1000)}


def get_data(app, query, body):
    return {'value': app.store.read('data.json', {}).get(data_id(query))}


def set_data(app, query, body):
    wid = data_id(query)
    with app.data_lock:
        data = app.store.read('data.json', {})
        data[wid] = body.get('value')
        app.store.write('data.json', data)
    return {'ok': True}


def power(app, query, body):
    handlers = {'lock': actions.lock_screen, 'display_sleep': actions.display_sleep, 'sleep': actions.system_sleep}
    handler = handlers.get(body.get('action'))
    if not handler:
        raise ActionError('Unknown power action')
    handler()
    return {'ok': True}


def open_target(app, query, body):
    if body.get('url'):
        actions.open_url(body['url'])
    else:
        actions.open_app(body.get('app'))
    return {'ok': True}


def music_command(app, query, body):
    actions.music_command(body.get('command'), body.get('value'), body.get('player'))
    app.hub.poke('music')
    return {'ok': True}


def set_volume(app, query, body):
    result = actions.set_volume(body.get('level'), body.get('muted'))
    app.hub.poke('audio')
    return result


def set_mic(app, query, body):
    result = actions.set_mic(bool(body.get('muted')))
    app.hub.poke('audio')
    return result


def notifications_change(app, query, body):
    if body.get('action') == 'focus':
        return app.notifications.set_focus(body.get('on'))
    if body.get('action') == 'setup-focus':
        return app.notifications.setup_focus(app.store.base_dir)
    return app.notifications.dismiss(body.get('id'))


def join_meeting(app, query, body):
    event = events.join(body.get('id'))
    actions.open_url(event['link'])
    return {'title': event['title']}


def icon(app, query, body):
    return Raw(*app.icons.get(app=query.get('app'), url=query.get('url')))


TOPIC_PERMISSIONS = {'music': 'music', 'audio': 'volume', 'stats': 'stats', 'notifications': 'notifications'}

# (method, path) -> (required permission or None, handler)
ROUTES = {
    ('GET', '/api/bootstrap'): (None, bootstrap),
    ('POST', '/api/layout'): (None, save_layout),
    ('GET', '/api/time'): (None, tz_time),
    ('GET', '/api/stats'): ('stats', lambda app, q, b: app.stats.get()),
    ('GET', '/api/weather'): ('weather', lambda app, q, b: weather.get_weather(
        q.get('city') or 'London', 'f' if q.get('units') == 'f' else 'c', q.get('lat'), q.get('lon'))),
    ('GET', '/api/locate'): (None, lambda app, q, b: weather.locate(q.get('lat'), q.get('lon'))),
    ('GET', '/api/calendar'): ('calendar', lambda app, q, b: events.get_events(q.get('days') or 1)),
    ('GET', '/api/music'): ('music', lambda app, q, b: actions.music_status()),
    ('POST', '/api/music'): ('music', music_command),
    ('GET', '/api/music/art'): ('music', lambda app, q, b: Raw(*actions.music_art(app.store.base_dir))),
    ('GET', '/api/icon'): (None, icon),
    ('GET', '/api/processes'): ('processes', lambda app, q, b: {'apps': actions.list_apps()}),
    ('POST', '/api/processes/quit'): ('processes.kill', lambda app, q, b: {
        'name': actions.force_quit(b.get('pid'))}),
    ('GET', '/api/volume'): ('volume', lambda app, q, b: actions.get_volume()),
    ('POST', '/api/volume'): ('volume', set_volume),
    ('POST', '/api/mic'): ('meeting', set_mic),
    ('POST', '/api/camera'): ('meeting', lambda app, q, b: {'app': actions.toggle_camera()}),
    ('POST', '/api/meeting/join'): ('calendar', join_meeting),
    ('GET', '/api/reminders'): ('reminders', lambda app, q, b: reminders.get_list(q.get('list', ''))),
    ('POST', '/api/reminders'): ('reminders', lambda app, q, b: reminders.change(b)),
    ('GET', '/api/notifications'): ('notifications', lambda app, q, b: app.notifications.snapshot()),
    ('POST', '/api/notifications'): ('notifications', notifications_change),
    ('POST', '/api/notify'): ('notifications', lambda app, q, b: app.notifications.add(
        b.get('title'), b.get('body'), b.get('app'))),
    ('POST', '/api/whatsapp'): ('whatsapp', lambda app, q, b: actions.open_whatsapp(b.get('phone')) or {'ok': True}),
    ('GET', '/api/shortcuts'): ('shortcuts', lambda app, q, b: {
        'shortcuts': actions.list_shortcuts(), 'folder': actions.SHORTCUTS_FOLDER}),
    ('POST', '/api/shortcuts/run'): ('shortcuts', lambda app, q, b: {'name': actions.run_shortcut(b.get('id'))}),
    ('POST', '/api/power'): ('power', power),
    ('POST', '/api/open'): ('open', open_target),
    ('GET', '/api/macros'): ('macros', lambda app, q, b: {
        'macros': [{'id': m.get('id'), 'name': m.get('name', m.get('id'))} for m in app.config['macros']]}),
    ('POST', '/api/macros/run'): ('macros', lambda app, q, b: {
        'name': actions.run_macro(app.config['macros'], b.get('id'))}),
    ('GET', '/api/data'): ('notes', get_data),
    ('POST', '/api/data'): ('notes', set_data),
}


class Handler(BaseHTTPRequestHandler):
    server_version = 'Afterdeck/' + __version__
    protocol_version = 'HTTP/1.1'

    def log_message(self, fmt, *args):
        if self.server.app.verbose:
            super().log_message(fmt, *args)

    def do_GET(self):
        self._handle('GET')

    def do_POST(self):
        self._handle('POST')

    def _handle(self, method):
        if self.server.app.paused:
            self.close_connection = True  # an open keep-alive connection must not outlive the pause
            return
        url = urlparse(self.path)
        if not url.path.startswith('/api/'):
            if method != 'GET':
                return self._send_json(405, {'error': 'Method not allowed'})
            return self._static(url.path)

        app = self.server.app
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        token = self.headers.get('X-Token') or query.get('t', '')
        if not hmac.compare_digest(token.encode(), app.config['token'].encode()):
            return self._send_json(401, {'error': 'Missing or wrong token'})

        if method == 'GET' and url.path == '/api/events':
            return self._events(app, query.get('topics', ''))

        route = ROUTES.get((method, url.path))
        if not route:
            return self._send_json(404, {'error': 'Not found'})
        permission, handler = route
        if permission and not app.config['permissions'].get(permission):
            return self._send_json(403, {'error': 'Permission "%s" is off in config.json' % permission})

        try:
            body = self._read_body() if method == 'POST' else None
            result = handler(app, query, body)
        except (ActionError, LookupError, ValueError) as e:
            return self._send_json(400, {'error': str(e)})
        except (CommandError, OSError) as e:
            return self._send_json(502, {'error': str(e)})

        if isinstance(result, Raw):
            self._send(200, result.ctype, result.data, cache='max-age=3600')
        else:
            self._send_json(200, result)

    def _events(self, app, wanted):
        """Server-sent events stream: the latest state of each topic at once, then every change."""
        topics = [t for t in wanted.split(',') if t in app.hub.sources and app.config['permissions'].get(TOPIC_PERMISSIONS[t])]
        self.close_connection = True
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        q = app.hub.subscribe(topics)
        try:
            self.wfile.write(b'retry: 3000\n\n')
            while not app.paused:
                try:
                    topic, text = q.get(timeout=15)
                    message = 'event: %s\ndata: %s\n\n' % (topic, text)
                except queue.Empty:
                    message = ': ping\n\n'  # finds dead connections, and keeps idle ones open
                self.wfile.write(message.encode())
        except OSError:
            pass
        finally:
            app.hub.unsubscribe(q)

    def _read_body(self):
        length = int(self.headers.get('Content-Length') or 0)
        if length < 0 or length > MAX_BODY:
            raise ValueError('Request body too large')
        body = json.loads(self.rfile.read(length) or b'null')
        if not isinstance(body, dict):
            raise ValueError('Expected a JSON object')
        return body

    def _static(self, path):
        if path == '/':
            path = '/index.html'
        web_dir = self.server.app.web_dir
        full = os.path.realpath(os.path.join(web_dir, path.lstrip('/')))
        if not full.startswith(web_dir + os.sep) or not os.path.isfile(full):
            return self._send(404, 'text/plain; charset=utf-8', b'Not found')
        ctype = CONTENT_TYPES.get(os.path.splitext(full)[1], 'application/octet-stream')
        with open(full, 'rb') as f:
            self._send(200, ctype, f.read(), cache='no-cache')

    def _send_json(self, status, payload):
        self._send(status, 'application/json; charset=utf-8', json.dumps(payload).encode())

    def _send(self, status, ctype, data, cache='no-store'):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(data)


def make_server(app, host, port):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.app = app
    return server
