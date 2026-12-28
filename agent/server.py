"""HTTP server: the dashboard's static files plus the JSON API."""
import collections
import hmac
import json
import os
import queue
import re
import shutil
import socket
import sys
import threading
import time
import urllib.error
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import __version__, actions, backup, bluetooth, commands, downloads, drives, events, football, github, host, mail, news, photos, speedtest, tls, video, weather
from . import icons
from .icons import IconCache
from .awake import Awake
from .live import Hub
from .i18n import fill
from .notifications import Notifications
from .errors import ActionError, CommandError, described

MAX_BODY = 1024 * 1024
MAX_DATA_KEYS = 200  # saved widget lists, so data.json can't grow without bound
MAX_DATA_BYTES = 4 * 1024 * 1024  # all of them together: each save may be up to MAX_BODY
REQUEST_TIMEOUT = 20  # seconds a connection may sit without sending, so idle sockets cannot pile up
MAX_CONNECTIONS = 64
MAX_FOCUS = 3 * 3600  # the longest Focus a timer may ask for, in seconds
PING_SECONDS = 15  # the iPad reconnects when it hears nothing for a few of these
MAX_PER_CLIENT = 12  # Safari opens at most 6 per host; the rest is headroom for a second device
DATA_ID = re.compile(r'^[\w-]{1,64}$')
CONTENT_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.json': 'application/json',
}

Raw = collections.namedtuple('Raw', 'data ctype cache', defaults=('max-age=3600',))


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
        self.awake = Awake()
        self.commands = commands.Commands(config)
        self.hub = Hub()
        self.notifications = Notifications(self.hub, config, stats, store)
        self.hub.add('music', host.music.status, lambda d: 2 if d.get('state') == 'playing' else 5, 'music')
        self.hub.add('audio', host.system.get_volume, 2, 'volume')
        self.hub.add('outputs', host.audio.outputs, 3, 'volume')
        self.hub.add('stats', stats.get, 2, 'stats')
        self.hub.add('notifications', self.notifications.check, 30, 'notifications')
        self.hub.add('idle', lambda: {'minutes': host.stats.idle_minutes()}, 15, 'stats')
        self.football = football.Watcher()
        self.notifications.watchers.append(self.watch_football)

    def watch_football(self):
        """Goal alerts for the teams followed in Football widgets."""
        if not (self.config['permissions'].get('football') and self.config['permissions'].get('notifications')):
            return

        def notify(title, body):
            self.notifications.add(fill(*title), fill(*body), 'Football', None, {'title': title, 'body': body})

        self.football.check(self.store.read('layout.json'), notify)

    def layout(self):
        layout = self.store.read('layout.json')
        if layout is None:
            layout = default_layout(self.templates)
            self.store.write('layout.json', layout)
        return layout


def default_layout(templates):
    """The first layout: a page for each template, except the extras offered only under Add Page."""
    pages = []
    count = 0
    for i, template in enumerate((t for t in templates if not t.get('extra')), 1):
        widgets = []
        for w in template['widgets']:
            count += 1
            widgets.append(dict(w, id='w%d' % count, settings=dict(w.get('settings', {}))))
        # 'template' lets the iPad show the page's name in its own language until it is renamed.
        pages.append({'id': 'p%d' % i, 'name': template['name'], 'template': template['name'], 'widgets': widgets})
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
        'permissions': {name: on and name not in host.UNSUPPORTED for name, on in app.config['permissions'].items()},
        'templates': app.templates,
        'host': app.stats.host,
        'platform': host.PLATFORM,
        'version': __version__,
        'clock': tz_time(app, {}, None),
    }


def save_layout(app, query, body):
    validate_layout(body)
    app.store.write('layout.json', body)
    forget_removed_widgets(app, body)
    return {'ok': True}


def forget_removed_widgets(app, layout):
    """Drop the saved lists of widgets no longer in the layout, so data.json never fills up with them."""
    ids = {w['id'] for page in layout['pages'] for w in page['widgets']}
    with app.data_lock:
        data = app.store.read('data.json', {})
        kept = {k: v for k, v in data.items() if k in ids}
        if len(kept) < len(data):
            app.store.write('data.json', kept)


def tz_time(app, query, body):
    """Mac clock and UTC offset (local zone if tz is blank): Safari 9 has no Intl, and old iPads drift."""
    name = query.get('tz', '').strip()
    if name:
        try:
            now = datetime.now(ZoneInfo(name))
        except (ZoneInfoNotFoundError, ValueError):
            raise ActionError('Unknown time zone: {zone}', zone=name)
    else:
        now = datetime.now().astimezone()
    return {'tz': name, 'offset': int(now.utcoffset().total_seconds()), 'now': int(time.time() * 1000)}


def get_data(app, query, body):
    return {'value': app.store.read('data.json', {}).get(data_id(query))}


def set_data(app, query, body):
    wid = data_id(query)
    with app.data_lock:
        data = app.store.read('data.json', {})
        if wid not in data and len(data) >= MAX_DATA_KEYS:
            raise ActionError('Too many saved lists')
        data[wid] = body.get('value')
        if len(json.dumps(data)) > MAX_DATA_BYTES:
            raise ActionError('Saved lists are full: remove some items')
        app.store.write('data.json', data)
    return {'ok': True}


def power(app, query, body):
    handlers = {'lock': host.system.lock_screen, 'display_sleep': host.system.display_sleep, 'sleep': host.system.system_sleep}
    handler = handlers.get(body.get('action'))
    if not handler:
        raise ActionError('Unknown power action')
    handler()
    return {'ok': True}


def set_appearance(app, query, body):
    host.system.set_dark_mode(bool(body.get('dark')))
    return {'dark': host.system.dark_mode()}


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


def set_output(app, query, body):
    host.audio.set_output(body.get('uid'))
    app.hub.poke('outputs')
    return host.audio.outputs()


def trackpad(app, query, body):
    gestures = {'move': lambda: host.pointer.move(body.get('dx'), body.get('dy')),
               'scroll': lambda: host.pointer.scroll(body.get('dx'), body.get('dy')),
               'click': lambda: host.pointer.click(body.get('button', 'left'), body.get('count', 1))}
    gesture = gestures.get(body.get('action'))
    if not gesture:
        raise ActionError('Unknown trackpad action')
    gesture()
    return {'ok': True}


def keyboard(app, query, body):
    if body.get('key'):
        host.pointer.press(body['key'])
    else:
        host.pointer.type_text(body.get('text'))
    return {'ok': True}


def set_mic(app, query, body):
    """Mute the Mac's input, which silences every app, and press the meeting's own mute so it shows there too."""
    result = actions.set_mic(bool(body.get('muted')))
    app.hub.poke('audio')
    try:
        result['app'] = host.meetings.press('mic')
    except (ActionError, CommandError):
        result['app'] = None  # no meeting open: the system mute alone is enough
    return result


def notifications_change(app, query, body):
    if body.get('action') == 'focus':
        return app.notifications.set_focus(body.get('on'))
    if body.get('action') == 'focus-until':
        end = body.get('end')
        if not isinstance(end, (int, float)) or not 0 < end - time.time() <= MAX_FOCUS:
            raise ActionError('Focus can be set for up to 3 hours')
        return {'focus': app.notifications.focus_until(end)}
    if body.get('action') == 'setup-focus':
        host.shortcuts.setup_focus(app.store.base_dir)
        return {'ok': True}
    return app.notifications.dismiss(body.get('id'))


def join_meeting(app, query, body):
    """Open the meeting on the Mac, and clear the desk for it: Focus on until it ends, music paused."""
    event = events.join(body.get('id'))
    actions.open_url(event['link'])
    permissions = app.config['permissions']
    result = {'title': event['title'], 'focus': False, 'paused': False}
    if permissions.get('notifications'):
        result['focus'] = app.notifications.focus_until(event['end'])
    if permissions.get('music') and host.music.status().get('state') == 'playing':
        actions.music_command('playpause')
        app.hub.poke('music')
        result['paused'] = True
    return result


def football_logo(app, query, body):
    data = football.logo(app.store.base_dir, query.get('url'))
    return Raw(data, icons.image_type(data) or 'image/png')


def icon(app, query, body):
    name = query.get('app')
    return Raw(*app.icons.get(app=actions.app_name(name) if name else None, url=query.get('url')))


# (method, path) -> (required permission or None, handler)
ROUTES = {
    ('GET', '/api/bootstrap'): (None, bootstrap),
    ('POST', '/api/layout'): (None, save_layout),
    ('GET', '/api/time'): (None, tz_time),
    ('GET', '/api/stats'): ('stats', lambda app, q, b: app.stats.get()),
    ('GET', '/api/weather'): ('weather', lambda app, q, b: weather.get_weather(
        q.get('city') or 'London', 'f' if q.get('units') == 'f' else 'c', q.get('lat'), q.get('lon'), q.get('air') == '1')),
    ('GET', '/api/locate'): (None, lambda app, q, b: weather.locate(q.get('lat'), q.get('lon'))),
    ('GET', '/api/calendar'): ('calendar', lambda app, q, b: events.get_events(q.get('days') or 1)),
    ('GET', '/api/music'): ('music', lambda app, q, b: host.music.status()),
    ('POST', '/api/music'): ('music', music_command),
    ('GET', '/api/music/art'): ('music', lambda app, q, b: Raw(*actions.music_art(app.store.base_dir))),
    ('GET', '/api/icon'): (None, icon),
    ('GET', '/api/processes'): ('processes', lambda app, q, b: {'apps': host.apps.list_apps()}),
    ('POST', '/api/processes/quit'): ('processes.kill', lambda app, q, b: {
        'name': actions.force_quit(b.get('pid'))}),
    ('GET', '/api/volume'): ('volume', lambda app, q, b: host.system.get_volume()),
    ('POST', '/api/volume'): ('volume', set_volume),
    ('GET', '/api/sound/outputs'): ('volume', lambda app, q, b: host.audio.outputs()),
    ('POST', '/api/sound/output'): ('volume', set_output),
    ('POST', '/api/mic'): ('meeting', set_mic),
    ('POST', '/api/camera'): ('meeting', lambda app, q, b: {'app': host.meetings.press('camera')}),
    ('POST', '/api/meeting/leave'): ('meeting', lambda app, q, b: {'app': host.meetings.press('leave')}),
    ('POST', '/api/meeting/join'): ('calendar', join_meeting),
    ('GET', '/api/reminders'): ('reminders', lambda app, q, b: host.reminders.get_list(q.get('list', ''))),
    ('POST', '/api/reminders'): ('reminders', lambda app, q, b: host.reminders.change(b)),
    ('GET', '/api/notifications'): ('notifications', lambda app, q, b: app.notifications.snapshot()),
    ('POST', '/api/notifications'): ('notifications', notifications_change),
    ('POST', '/api/notify'): ('notifications', lambda app, q, b: app.notifications.add(
        b.get('title'), b.get('body'), b.get('app'))),
    ('POST', '/api/whatsapp'): ('whatsapp', lambda app, q, b: actions.open_whatsapp(b.get('phone')) or {'ok': True}),
    ('GET', '/api/github'): ('github', lambda app, q, b: github.get_pulls()),
    ('GET', '/api/news'): ('news', lambda app, q, b: news.headlines(q.get('url'))),
    ('GET', '/api/shortcuts'): ('shortcuts', lambda app, q, b: {
        'shortcuts': actions.list_shortcuts(), 'folder': actions.SHORTCUTS_FOLDER}),
    ('POST', '/api/shortcuts/run'): ('shortcuts', lambda app, q, b: {'name': actions.run_shortcut(b.get('id'))}),
    ('GET', '/api/clipboard'): ('clipboard', lambda app, q, b: actions.clipboard_text()),
    ('POST', '/api/clipboard'): ('clipboard', lambda app, q, b: actions.set_clipboard(b.get('text'))),
    ('GET', '/api/video'): ('video', None),  # streamed, so Handler._video answers it
    ('GET', '/api/video/problem'): ('video', lambda app, q, b: video.problem(q.get('url', ''))),
    ('GET', '/api/football/scores'): ('football', lambda app, q, b: football.scores(q.get('league'), q.get('team'))),
    ('GET', '/api/football/table'): ('football', lambda app, q, b: football.table(q.get('league'), q.get('team'))),
    ('GET', '/api/football/team'): ('football', lambda app, q, b: football.team(q.get('league'), q.get('team'))),
    ('GET', '/api/football/match'): ('football', lambda app, q, b: football.match_detail(q.get('league'), q.get('id'))),
    ('GET', '/api/football/logo'): ('football', football_logo),
    ('POST', '/api/power'): ('power', power),
    ('GET', '/api/commands'): ('commands', lambda app, q, b: app.commands.list()),
    ('POST', '/api/commands/run'): ('commands', lambda app, q, b: app.commands.run(b.get('name'))),
    ('GET', '/api/speedtest'): ('speedtest', lambda app, q, b: speedtest.status()),
    ('POST', '/api/speedtest/run'): ('speedtest', lambda app, q, b: speedtest.run()),
    ('GET', '/api/bluetooth'): ('bluetooth', lambda app, q, b: bluetooth.devices()),
    ('GET', '/api/backup'): ('backup', lambda app, q, b: backup.status()),
    ('POST', '/api/backup'): ('backup', lambda app, q, b: backup.start()),
    ('GET', '/api/downloads'): ('downloads', lambda app, q, b: downloads.recent()),
    ('POST', '/api/downloads/open'): ('downloads', lambda app, q, b: downloads.open_file(b.get('name'))),
    ('POST', '/api/downloads/reveal'): ('downloads', lambda app, q, b: downloads.reveal(b.get('name'))),
    ('GET', '/api/drives'): ('drives', lambda app, q, b: drives.drives()),
    ('POST', '/api/drives/eject'): ('drives', lambda app, q, b: drives.eject(b.get('name'))),
    ('GET', '/api/mail'): ('mail', lambda app, q, b: mail.unread()),
    ('POST', '/api/mail/open'): ('mail', lambda app, q, b: mail.open_message(b.get('id'))),
    ('GET', '/api/photos'): ('photos', lambda app, q, b: photos.photos(app.config)),
    ('GET', '/api/photos/photo'): ('photos', lambda app, q, b: Raw(
        photos.photo(app.config, app.store.base_dir, q.get('name')), 'image/jpeg')),
    ('GET', '/api/screen'): ('screen', lambda app, q, b: Raw(host.system.screenshot(), 'image/jpeg', 'no-store')),
    ('GET', '/api/awake'): ('power', lambda app, q, b: app.awake.status()),
    ('POST', '/api/awake'): ('power', lambda app, q, b: app.awake.set(bool(b.get('on')), b.get('minutes'))),
    ('GET', '/api/appearance'): ('appearance', lambda app, q, b: {'dark': host.system.dark_mode()}),
    ('POST', '/api/appearance'): ('appearance', set_appearance),
    ('POST', '/api/open'): ('open', open_target),
    ('POST', '/api/trackpad'): ('trackpad', trackpad),
    ('POST', '/api/keyboard'): ('trackpad', keyboard),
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
        if url.path == '/afterdeck.crt' and method == 'GET':
            return self._certificate()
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
        if handler is None:
            return self._video(app, query.get('url', ''))

        try:
            body = self._read_body() if method == 'POST' else None
            result = handler(app, query, body)
        except (ActionError, LookupError, ValueError) as e:
            return self._send_json(400, described(e))
        except (CommandError, OSError) as e:
            return self._send_json(502, {'error': str(e)})
        except Exception as e:  # answer instead of dropping the connection
            return self._send_json(500, {'error': str(e)})

        if isinstance(result, Raw):
            self._send(200, result.ctype, result.data, cache=result.cache)
        else:
            self._send_json(200, result)

    def _events(self, app, wanted):
        """Server-sent events stream: the latest state of each topic at once, then every change."""
        topics = app.hub.allowed(wanted.split(','), app.config['permissions'])
        self.close_connection = True
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        q = app.hub.subscribe(topics)
        try:
            # The version lets the iPad reload itself when the agent was updated and restarted.
            self.wfile.write(('retry: 3000\n\nevent: hello\ndata: %s\n\n' % json.dumps({'version': __version__})).encode())
            while not app.paused:
                try:
                    topic, text = q.get(timeout=PING_SECONDS)
                    message = 'event: %s\ndata: %s\n\n' % (topic, text)
                except queue.Empty:
                    # An event, not a comment: EventSource hides comments, and the iPad's watchdog needs to see it.
                    message = 'event: ping\ndata: {}\n\n'
                self.wfile.write(message.encode())
        except OSError:
            pass
        finally:
            app.hub.unsubscribe(q)

    def _video(self, app, link):
        """A video link fetched by the Mac: HLS playlists come back pointing here, anything else streams through."""
        try:
            upstream = video.open_link(link, self.headers.get('Range'))
        except urllib.error.HTTPError as e:
            e.close()
            return self._send_json(e.code, {'error': str(e)})
        except ValueError as e:
            return self._send_json(400, {'error': str(e)})
        except OSError as e:
            return self._send_json(502, {'error': str(e)})
        with upstream:
            if video.is_playlist(upstream):
                def through_mac(url):
                    return '/api/video?t=%s&url=%s' % (quote(app.config['token'], safe=''), quote(url, safe=''))
                try:
                    text = video.rewrite_playlist(video.read_playlist(upstream), upstream.geturl(), through_mac)
                except (OSError, ValueError) as e:
                    return self._send_json(502, {'error': str(e)})
                return self._send(200, 'application/vnd.apple.mpegurl', text.encode())
            self.send_response(upstream.status)
            for name in video.PASSED_HEADERS:
                if upstream.headers.get(name):
                    self.send_header(name, upstream.headers[name])
            if not upstream.headers.get('Content-Length'):
                self.close_connection = True  # the end of the body is where the connection closes
                self.send_header('Connection', 'close')
            self.end_headers()
            try:
                shutil.copyfileobj(upstream, self.wfile, 64 * 1024)
            except OSError:  # the iPad stopped reading, or the upstream stalled
                self.close_connection = True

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

    def _certificate(self):
        """The root certificate the iPad installs once (see setup.html). It is public, so it needs no token."""
        try:
            data = tls.ca_certificate(os.path.join(self.server.app.store.base_dir, 'tls'))
        except FileNotFoundError:
            return self._send(404, 'text/plain; charset=utf-8', b'HTTPS is off')
        self._send(200, 'application/x-x509-ca-cert', data)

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


class PlainRedirect(BaseHTTPRequestHandler):
    """Plain http:// on the HTTPS port (an old bookmark): send it to the setup page, never echoing its token back."""

    def do_GET(self):
        self.send_response(301)
        self.send_header('Location', 'https://%s/setup.html' % self.headers.get('Host', ''))
        self.send_header('Content-Length', '0')
        self.end_headers()

    do_POST = do_GET

    def log_message(self, fmt, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, app, tls_context=None):
        super().__init__(address, Handler)
        self.app = app
        self.tls = tls_context
        self.clients = collections.Counter()  # open connections per IP address
        self.clients_lock = threading.Lock()

    def process_request(self, request, client_address):
        ip = client_address[0]
        with self.clients_lock:
            if sum(self.clients.values()) >= MAX_CONNECTIONS or self.clients[ip] >= MAX_PER_CLIENT:
                self.shutdown_request(request)
                return
            self.clients[ip] += 1
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self.clients_lock:
                self.clients[client_address[0]] -= 1
                if self.clients[client_address[0]] <= 0:
                    del self.clients[client_address[0]]

    def finish_request(self, request, client_address):
        request.settimeout(REQUEST_TIMEOUT)
        if not self.tls:
            return Handler(request, client_address, self)
        # The TLS handshake runs here, on the connection's own thread, so a slow client cannot stall the others.
        if request.recv(1, socket.MSG_PEEK) != b'\x16':  # not a TLS handshake: plain HTTP
            return PlainRedirect(request, client_address, self)
        secure = self.tls.wrap_socket(request, server_side=True)
        try:
            Handler(secure, client_address, self)
        finally:
            secure.close()

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):  # dropped connections, timeouts and failed handshakes are routine
            super().handle_error(request, client_address)


def make_server(app, host, port, tls_context=None):
    return Server((host, port), app, tls_context)
