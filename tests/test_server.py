import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from agent.config import Store, load_config
from agent.server import App, make_server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeStats:
    host = 'Test Mac'

    def get(self):
        return {'cpu': 12.5}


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
        self.assertEqual([p['name'] for p in data['layout']['pages']], ['Desk', 'Control', 'Focus'])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, 'layout.json')))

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
        self.assertEqual(self.request('GET', '/api/time?tz=Not/AZone')[0], 400)

    def test_unknown_route(self):
        self.assertEqual(self.request('GET', '/api/nope')[0], 404)


if __name__ == '__main__':
    unittest.main()
