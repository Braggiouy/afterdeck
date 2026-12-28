import json
import os
import socket
import ssl
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from agent import __main__ as main, __version__, actions, events, host, network, server, tls
from agent.config import Store, load_config
from agent.server import App, make_server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeStats:
    host = 'Test Mac'

    def get(self):
        return {'cpu': 12.5}

    def battery(self):
        return None


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(self.tmp.name)
        self.config = load_config(self.store)
        with open(os.path.join(ROOT, 'agent', 'templates.json')) as f:
            templates = json.load(f)
        app = App(self.config, self.store, FakeStats(), os.path.join(ROOT, 'web'), templates)
        self.server = make_server(app, '127.0.0.1', 0)
        self.base = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, body=None, token=True):
        headers = {'X-Token': self.config['token']} if token else {}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers['Content-Type'] = 'application/json'
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def test_config_is_private_to_the_owner(self):
        self.assertEqual(os.stat(self.tmp.name).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(self.tmp.name, 'config.json')).st_mode & 0o777, 0o600)

    def test_negative_content_length_is_refused(self):
        import http.client
        conn = http.client.HTTPConnection(*self.server.server_address[:2], timeout=5)
        conn.putrequest('POST', '/api/notify')
        conn.putheader('X-Token', self.config['token'])
        conn.putheader('Content-Length', '-1')
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 400)
        conn.close()

    def test_token_is_generated_and_persisted(self):
        self.assertEqual(len(self.config['token']), 10)
        self.assertEqual(load_config(self.store)['token'], self.config['token'])

    def test_api_requires_token(self):
        status, _ = self.request('GET', '/api/stats', token=False)
        self.assertEqual(status, 401)
        status, body = self.request('GET', '/api/stats')
        self.assertEqual((status, json.loads(body)), (200, {'cpu': 12.5}))

    def test_token_in_query_string(self):
        status, _ = self.request('GET', '/api/stats?t=' + self.config['token'], token=False)
        self.assertEqual(status, 200)

    def test_static_files_and_traversal(self):
        status, body = self.request('GET', '/', token=False)
        self.assertEqual(status, 200)
        self.assertIn(b'apple-mobile-web-app-capable', body)
        status, _ = self.request('GET', '/../agent/config.py', token=False)
        self.assertEqual(status, 404)

    def test_bootstrap_creates_default_layout_from_templates(self):
        status, body = self.request('GET', '/api/bootstrap')
        data = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual([p['name'] for p in data['layout']['pages']], ['Desk', 'Work', 'Control', 'Football'])
        self.assertEqual([p['template'] for p in data['layout']['pages']], ['Desk', 'Work', 'Control', 'Football'])
        # Extra templates are offered under Add Page, not created at first.
        self.assertEqual([t['name'] for t in data['templates'] if t.get('extra')], ['Dev', 'Media'])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, 'layout.json')))
        # The Mac's clock, for night dimming: the iPad's own clock may be wrong.
        self.assertAlmostEqual(data['clock']['now'] / 1000, time.time(), delta=5)
        self.assertIn('offset', data['clock'])

    def test_bootstrap_turns_off_what_the_platform_cannot_do(self):
        with mock.patch.object(host, 'PLATFORM', 'windows'), mock.patch.object(host, 'UNSUPPORTED', ('shortcuts',)):
            data = json.loads(self.request('GET', '/api/bootstrap')[1])
        self.assertEqual(data['platform'], 'windows')
        self.assertFalse(data['permissions']['shortcuts'])
        self.assertTrue(data['permissions']['music'])

    def test_quick_settings_routes_follow_their_permissions(self):
        with mock.patch.object(host.system, 'dark_mode', return_value=True), \
                mock.patch.object(host.system, 'set_dark_mode') as set_dark:
            self.assertEqual(json.loads(self.request('GET', '/api/appearance')[1]), {'dark': True})
            self.request('POST', '/api/appearance', {'dark': False})
            set_dark.assert_called_once_with(False)
            self.config['permissions']['appearance'] = False
            self.assertEqual(self.request('POST', '/api/appearance', {'dark': True})[0], 403)
        self.assertEqual(json.loads(self.request('GET', '/api/awake')[1]), {'on': False, 'until': None})
        self.config['permissions']['power'] = False
        self.assertEqual(self.request('POST', '/api/awake', {'on': True})[0], 403)

    def test_commands_come_from_config_json_only(self):
        self.config['commands'] = [{'name': 'Disk', 'run': 'df -h /'}]
        with mock.patch.object(host.system, 'run_command', return_value=(0, 'ok')) as run:
            status, body = self.request('POST', '/api/commands/run', {'name': 'Disk'})
            self.assertEqual((status, json.loads(body)['output']), (200, 'ok'))
            self.assertEqual(self.request('POST', '/api/commands/run', {'name': 'whoami'})[0], 400)
        run.assert_called_once_with('df -h /', mock.ANY)
        self.assertEqual(json.loads(self.request('GET', '/api/commands')[1])['commands'][0]['name'], 'Disk')
        self.config['permissions']['commands'] = False
        self.assertEqual(self.request('GET', '/api/commands')[0], 403)

    def test_bluetooth_batteries_follow_their_permission(self):
        from agent import bluetooth
        bluetooth._cache.clear()
        with mock.patch.object(host.stats, 'bluetooth_devices', return_value=[{'name': 'AirPods', 'levels': {'left': 50}}]):
            self.assertEqual(json.loads(self.request('GET', '/api/bluetooth')[1])['devices'][0]['name'], 'AirPods')
        bluetooth._cache.clear()
        self.config['permissions']['bluetooth'] = False
        self.assertEqual(self.request('GET', '/api/bluetooth')[0], 403)

    def test_sound_output_switches_by_uid_and_follows_the_volume_permission(self):
        outputs = {'outputs': [{'name': 'Speakers', 'uid': 'BuiltIn', 'kind': 'speaker', 'current': True}]}
        with mock.patch.object(host.audio, 'outputs', return_value=outputs), \
                mock.patch.object(host.audio, 'set_output') as set_output:
            self.assertEqual(json.loads(self.request('GET', '/api/sound/outputs')[1]), outputs)
            self.assertEqual(json.loads(self.request('POST', '/api/sound/output', {'uid': 'BuiltIn'})[1]), outputs)
            set_output.assert_called_once_with('BuiltIn')
            self.config['permissions']['volume'] = False
            self.assertEqual(self.request('POST', '/api/sound/output', {'uid': 'BuiltIn'})[0], 403)

    def test_trackpad_and_keyboard_reach_the_pointer_and_follow_their_permission(self):
        with mock.patch.object(host.pointer, 'move') as move, mock.patch.object(host.pointer, 'click') as click, \
                mock.patch.object(host.pointer, 'type_text') as type_text, mock.patch.object(host.pointer, 'press') as press:
            self.assertEqual(self.request('POST', '/api/trackpad', {'action': 'move', 'dx': 5, 'dy': -3})[0], 200)
            self.assertEqual(self.request('POST', '/api/trackpad', {'action': 'click', 'button': 'right'})[0], 200)
            self.assertEqual(self.request('POST', '/api/trackpad', {'action': 'drag'})[0], 400)
            self.assertEqual(self.request('POST', '/api/keyboard', {'text': 'hola'})[0], 200)
            self.assertEqual(self.request('POST', '/api/keyboard', {'key': 'return'})[0], 200)
            move.assert_called_once_with(5, -3)
            click.assert_called_once_with('right', 1)
            type_text.assert_called_once_with('hola')
            press.assert_called_once_with('return')
            self.config['permissions']['trackpad'] = False
            self.assertEqual(self.request('POST', '/api/trackpad', {'action': 'move', 'dx': 1, 'dy': 1})[0], 403)
            self.assertEqual(self.request('POST', '/api/keyboard', {'text': 'x'})[0], 403)

    def test_time_machine_follows_its_permission(self):
        state = {'configured': True, 'running': True, 'percent': 10, 'last': None}
        with mock.patch.object(host.system, 'backup_status', return_value=state):
            self.assertEqual(json.loads(self.request('GET', '/api/backup')[1])['percent'], 10)
        self.config['permissions']['backup'] = False
        self.assertEqual(self.request('POST', '/api/backup', {})[0], 403)

    def test_the_screen_is_never_cached_and_follows_its_permission(self):
        with mock.patch.object(host.system, 'screenshot', return_value=b'\xff\xd8\xffjpeg'):
            req = urllib.request.Request(self.base + '/api/screen?t=' + self.config['token'])
            with urllib.request.urlopen(req) as resp:
                self.assertEqual((resp.headers['Content-Type'], resp.headers['Cache-Control']), ('image/jpeg', 'no-store'))
                self.assertEqual(resp.read(), b'\xff\xd8\xffjpeg')
        self.config['permissions']['screen'] = False
        self.assertEqual(self.request('GET', '/api/screen')[0], 403)

    def test_downloads_follow_their_permission(self):
        with mock.patch('agent.downloads.recent', return_value={'files': [], 'today': '2026-12-19'}):
            self.assertEqual(json.loads(self.request('GET', '/api/downloads')[1])['files'], [])
        self.config['permissions']['downloads'] = False
        self.assertEqual(self.request('POST', '/api/downloads/open', {'name': 'a.pdf'})[0], 403)

    def test_photos_follow_their_permission(self):
        with mock.patch('agent.photos.photo', return_value=b'\xff\xd8\xffjpeg') as photo:
            req = urllib.request.Request(self.base + '/api/photos/photo?t=' + self.config['token'] + '&name=beach.jpg')
            with urllib.request.urlopen(req) as resp:
                self.assertEqual((resp.headers['Content-Type'], resp.read()), ('image/jpeg', b'\xff\xd8\xffjpeg'))
            self.assertEqual(photo.call_args[0][2], 'beach.jpg')
        self.config['permissions']['photos'] = False
        self.assertEqual(self.request('GET', '/api/photos')[0], 403)

    def test_drives_follow_their_permission(self):
        with mock.patch.object(host.stats, 'volumes', return_value=[]):
            self.assertEqual(json.loads(self.request('GET', '/api/drives')[1]), {'drives': []})
        self.config['permissions']['drives'] = False
        self.assertEqual(self.request('POST', '/api/drives/eject', {'name': 'Backup'})[0], 403)

    def test_the_clipboard_goes_both_ways_with_its_permission(self):
        with mock.patch.object(host.system, 'set_clipboard_text') as set_text:
            self.assertEqual(self.request('POST', '/api/clipboard', {'text': 'hello'})[0], 200)
        set_text.assert_called_once_with('hello')
        self.config['permissions']['clipboard'] = False
        self.assertEqual(self.request('POST', '/api/clipboard', {'text': 'hello'})[0], 403)

    def test_mail_follows_its_permission(self):
        with mock.patch.object(host.mail, 'unread', return_value={'running': False}):
            from agent import mail
            mail._cache.clear()
            self.assertEqual(json.loads(self.request('GET', '/api/mail')[1]), {'running': False})
            mail._cache.clear()
        self.config['permissions']['mail'] = False
        self.assertEqual(self.request('GET', '/api/mail')[0], 403)

    def test_templates_fit_the_grid_and_use_known_widgets(self):
        with open(os.path.join(ROOT, 'agent', 'templates.json')) as f:
            templates = json.load(f)
        known = {os.path.splitext(n)[0] for n in os.listdir(os.path.join(ROOT, 'web', 'js', 'widgets'))}
        for t in templates:
            cells = set()
            for w in t['widgets']:
                self.assertIn(w['type'], known, t['name'])
                self.assertTrue(w['x'] + w['w'] <= 6 and w['y'] + w['h'] <= 4, '%s: %s is off the grid' % (t['name'], w['type']))
                mine = {(x, y) for x in range(w['x'], w['x'] + w['w']) for y in range(w['y'], w['y'] + w['h'])}
                self.assertFalse(cells & mine, '%s: %s overlaps another widget' % (t['name'], w['type']))
                cells |= mine

    def test_layout_round_trip_and_validation(self):
        layout = {'version': 1, 'settings': {}, 'pages': [
            {'id': 'p1', 'name': 'Main', 'widgets': [
                {'id': 'w1', 'type': 'clock', 'x': 0, 'y': 0, 'w': 2, 'h': 2, 'settings': {}}]}]}
        self.assertEqual(self.request('POST', '/api/layout', layout)[0], 200)
        _, body = self.request('GET', '/api/bootstrap')
        self.assertEqual(json.loads(body)['layout'], layout)
        self.assertEqual(self.request('POST', '/api/layout', {'pages': []})[0], 400)
        bad = {'pages': [{'name': 'x', 'widgets': [{'id': '../x', 'type': 'clock', 'x': 0, 'y': 0, 'w': 1, 'h': 1}]}]}
        self.assertEqual(self.request('POST', '/api/layout', bad)[0], 400)

    def test_widget_data_round_trip(self):
        self.assertEqual(self.request('POST', '/api/data?id=w9', {'value': ['a', 'b']})[0], 200)
        _, body = self.request('GET', '/api/data?id=w9')
        self.assertEqual(json.loads(body), {'value': ['a', 'b']})
        self.assertEqual(self.request('GET', '/api/data?id=../../etc')[0], 400)

    def test_removed_widgets_lose_their_saved_lists(self):
        for wid in ('kept', 'gone'):
            self.request('POST', '/api/data?id=' + wid, {'value': [wid]})
        widget = {'id': 'kept', 'type': 'checklist', 'x': 0, 'y': 0, 'w': 1, 'h': 1}
        self.assertEqual(self.request('POST', '/api/layout', {'pages': [{'name': 'p', 'widgets': [widget]}]})[0], 200)
        self.assertEqual(json.loads(self.request('GET', '/api/data?id=kept')[1])['value'], ['kept'])
        self.assertIsNone(json.loads(self.request('GET', '/api/data?id=gone')[1])['value'])

    def test_saved_lists_have_a_total_size_limit(self):
        big = 'x' * (900 * 1024)  # under the 1 MB request limit
        with mock.patch.object(server, 'MAX_DATA_BYTES', 2 * 1024 * 1024):
            for wid in ('a', 'b'):
                self.assertEqual(self.request('POST', '/api/data?id=' + wid, {'value': big})[0], 200)
            status, body = self.request('POST', '/api/data?id=c', {'value': big})
            self.assertEqual(status, 400)
            self.assertIn('full', json.loads(body)['error'])
            self.assertEqual(self.request('POST', '/api/data?id=a', {'value': 'small'})[0], 200)  # shrinking still saves
        _, body = self.request('GET', '/api/data?id=c')
        self.assertIsNone(json.loads(body)['value'])

    def test_disabled_permission_is_forbidden(self):
        self.config['permissions']['stats'] = False
        self.assertEqual(self.request('GET', '/api/stats')[0], 403)

    def test_open_rejects_non_http_urls(self):
        status, body = self.request('POST', '/api/open', {'url': 'file:///etc/passwd'})
        self.assertEqual(status, 400)
        self.assertIn('http', json.loads(body)['error'])

    def test_time_zone_offset(self):
        _, body = self.request('GET', '/api/time?tz=UTC')
        self.assertEqual(json.loads(body)['offset'], 0)
        status, body = self.request('GET', '/api/time')
        self.assertEqual(status, 200)
        self.assertIn('now', json.loads(body))
        status, body = self.request('GET', '/api/time?tz=Not/AZone')
        self.assertEqual(status, 400)
        # The English, and the template and values the iPad words it with in its own language.
        self.assertEqual(json.loads(body), {'error': 'Unknown time zone: Not/AZone',
                                            'i18n': ['Unknown time zone: {zone}', {'zone': 'Not/AZone'}]})

    def test_notification_reaches_the_event_stream(self):
        self.config['permissions']['calendar'] = False  # keep the meeting check away from the real Calendar
        status, _ = self.request('POST', '/api/notify', {'title': 'Hello', 'body': 'World'})
        self.assertEqual(status, 200)
        req = urllib.request.Request(self.base + '/api/events?topics=notifications,stats,bogus',
                                     headers={'X-Token': self.config['token']})
        seen = {}
        with urllib.request.urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.headers['Content-Type'], 'text/event-stream')
            topic = None
            while not {'notifications', 'stats'} <= set(seen):
                line = resp.readline().decode()
                if line.startswith('event: '):
                    topic = line[7:].strip()
                elif line.startswith('data: '):
                    seen[topic] = json.loads(line[6:])
        self.assertEqual(seen['notifications']['items'][0]['title'], 'Hello')
        self.assertEqual(seen['stats']['cpu'], 12.5)
        self.assertEqual(seen['hello'], {'version': __version__})

    def test_reminder_ids_are_validated(self):
        status, body = self.request('POST', '/api/reminders', {'action': 'delete', 'id': '" & do shell script "x'})
        self.assertEqual(status, 400)

    def test_join_opens_only_links_from_the_calendar(self):
        end = time.time() + 3600
        calendar = {'events': [{'id': 'A@1', 'title': 'Daily', 'link': 'https://meet.google.com/abc', 'end': end},
                               {'id': 'B@2', 'title': 'Lunch', 'link': None, 'end': end}]}
        with mock.patch.object(events, 'get_events', return_value=calendar), \
                mock.patch.object(host.music, 'status', return_value={'state': 'paused'}), \
                mock.patch.object(host.system, 'open_url') as open_url:
            self.assertEqual(self.request('POST', '/api/meeting/join', {'id': 'A@1'})[0], 200)
            self.assertEqual(self.request('POST', '/api/meeting/join', {'id': 'B@2'})[0], 400)
            self.assertEqual(self.request('POST', '/api/meeting/join', {'id': 'https://evil'})[0], 400)
        open_url.assert_called_once_with('https://meet.google.com/abc')

    def test_join_turns_focus_on_and_pauses_music(self):
        calendar = {'events': [{'id': 'A@1', 'title': 'Daily', 'link': 'https://zoom.us/j/1', 'end': time.time() + 3600}]}
        self.server.app.notifications.focus_ready = True
        with mock.patch.object(events, 'get_events', return_value=calendar), \
                mock.patch.object(host.system, 'open_url'), \
                mock.patch.object(host.music, 'status', return_value={'state': 'playing'}), \
                mock.patch.object(actions, 'music_command') as music, \
                mock.patch.object(host.shortcuts, 'run') as shortcuts:
            status, body = self.request('POST', '/api/meeting/join', {'id': 'A@1'})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {'title': 'Daily', 'focus': True, 'paused': True})
        shortcuts.assert_called_once_with(['shortcuts', 'run', 'Afterdeck Focus On'], timeout=20)
        music.assert_called_once_with('playpause')

    def test_a_timer_turns_focus_on_until_its_end_and_no_longer_than_3_hours(self):
        notifications = self.server.app.notifications
        notifications.focus_ready = True
        with mock.patch.object(host.shortcuts, 'run') as shortcuts:
            for end in (time.time() + 4 * 3600, time.time() - 1, '9999999999', None):
                status, _ = self.request('POST', '/api/notifications', {'action': 'focus-until', 'end': end})
                self.assertEqual(status, 400)
            shortcuts.assert_not_called()
            end = time.time() + 25 * 60
            status, body = self.request('POST', '/api/notifications', {'action': 'focus-until', 'end': end})
            notifications._cancel_focus_off()
        self.assertEqual((status, json.loads(body)), (200, {'focus': True}))
        shortcuts.assert_called_once_with(['shortcuts', 'run', 'Afterdeck Focus On'], timeout=20)

    def test_idle_connections_are_closed(self):
        with mock.patch.object(server, 'REQUEST_TIMEOUT', 0.3):
            with socket.create_connection(self.server.server_address, timeout=5) as s:
                self.assertEqual(s.recv(1), b'')  # closed by the agent, not by our 5 s timeout

    def test_connections_per_client_are_capped(self):
        port = self.server.server_address[1]
        with mock.patch.object(server, 'MAX_PER_CLIENT', 2):
            held = [socket.create_connection(('127.0.0.1', port)) for _ in range(2)]
            time.sleep(0.2)
            with socket.create_connection(('127.0.0.1', port), timeout=5) as extra:
                self.assertEqual(extra.recv(1), b'')
            for s in held:
                s.close()
        self.assertEqual(self.request('GET', '/api/bootstrap')[0], 200)

    def test_unknown_route(self):
        self.assertEqual(self.request('GET', '/api/nope')[0], 404)


class TrustedNetworkTests(unittest.TestCase):
    def test_port_is_closed_off_trusted_networks(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = Store(tmp.name)
        config = load_config(store)
        app = App(config, store, FakeStats(), os.path.join(ROOT, 'web'), [])
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        state = {'trusted': True}

        def reachable(expected=True):
            """Whether the port reaches `expected` within two seconds: closing waits for the server's poll loop."""
            for _ in range(40):
                try:
                    socket.create_connection(('127.0.0.1', port), timeout=1).close()
                    is_open = True
                except OSError:
                    is_open = False
                if is_open == expected:
                    return is_open
                time.sleep(0.05)
            return not expected

        with mock.patch.object(network, 'is_trusted', lambda c: state['trusted']), \
                mock.patch.object(main, 'NETWORK_CHECK_SECONDS', 0.05):
            threading.Thread(target=main.serve_on_trusted_networks, args=(app, config, '127.0.0.1', port, None),
                             daemon=True).start()
            self.assertTrue(reachable())
            state['trusted'] = False
            self.assertFalse(reachable(expected=False))
            self.assertTrue(app.paused)
            state['trusted'] = True
            self.assertTrue(reachable())
            self.assertFalse(app.paused)


class HttpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        store = Store(cls.tmp.name)
        cls.config = load_config(store)
        folder = os.path.join(cls.tmp.name, 'tls')
        app = App(cls.config, store, FakeStats(), os.path.join(ROOT, 'web'), [])
        cls.server = make_server(app, '127.0.0.1', 0, tls.context(folder, ['localhost', '127.0.0.1'], 'test'))
        cls.port = cls.server.server_address[1]
        cls.client = ssl.create_default_context(cafile=os.path.join(folder, tls.CA_FILE))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def test_authority_key_is_not_kept(self):
        self.assertEqual(sorted(os.listdir(os.path.join(self.tmp.name, 'tls'))), ['afterdeck-ca.pem', 'server.key', 'server.pem'])

    def test_api_works_over_verified_tls(self):
        req = urllib.request.Request('https://localhost:%d/api/bootstrap' % self.port, headers={'X-Token': self.config['token']})
        with urllib.request.urlopen(req, context=self.client) as resp:
            self.assertEqual(resp.status, 200)

    def test_certificate_is_offered_without_a_token(self):
        with urllib.request.urlopen('https://localhost:%d/afterdeck.crt' % self.port, context=self.client) as resp:
            self.assertEqual(resp.headers['Content-Type'], 'application/x-x509-ca-cert')
            self.assertEqual(resp.read()[:1], b'\x30')  # DER

    def test_plain_http_is_sent_to_setup_without_the_token(self):
        with socket.create_connection(('127.0.0.1', self.port)) as s:
            s.sendall(b'GET /?t=secret HTTP/1.1\r\nHost: mac.local:8765\r\n\r\n')
            reply = s.recv(4096).decode()
        self.assertIn('301', reply.split('\r\n')[0])
        self.assertIn('Location: https://mac.local:8765/setup.html\r\n', reply)
        self.assertNotIn('secret', reply)


if __name__ == '__main__':
    unittest.main()
