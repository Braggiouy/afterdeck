import json
import os
import re
import tempfile
import threading
import socket
import unittest
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from agent import fetch, video
from agent.config import Store, load_config
from agent.server import App, make_server
from tests.test_server import ROOT, FakeStats

TS_MEDIA = '#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\nseg0.ts\n#EXT-X-ENDLIST\n'
FMP4_MEDIA = '#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:6,\nseg0.m4s\n'
DRM_MEDIA = '#EXTM3U\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://key"\n#EXTINF:6,\nseg0.ts\n'
SEGMENT = bytes(range(256)) * 4

# path -> (content type, body) served by the stand-in for a video site
SITE = {
    '/ts/master.m3u8': ('application/vnd.apple.mpegurl', '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nlow/index.m3u8\n'),
    '/ts/low/index.m3u8': ('application/vnd.apple.mpegurl', TS_MEDIA),
    '/ts/low/seg0.ts': ('video/mp2t', SEGMENT),
    '/fmp4/master.m3u8': ('application/vnd.apple.mpegurl', '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nv.m3u8\n'),
    '/fmp4/v.m3u8': ('application/vnd.apple.mpegurl', FMP4_MEDIA),
    '/drm.m3u8': ('application/vnd.apple.mpegurl', DRM_MEDIA),
    '/hevc.m3u8': ('application/vnd.apple.mpegurl',
                   '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1,CODECS="hvc1.2.4.L123.B0,mp4a.40.2"\nv.m3u8\n'),
    '/no-extension': ('text/plain', TS_MEDIA),
    '/clip.mpd': ('application/dash+xml', '<?xml version="1.0"?><MPD></MPD>'),
    '/cenc.mpd': ('application/dash+xml', '<?xml version="1.0"?><MPD>' + ' ' * 2048 + '<Period><AdaptationSet>'
                  '<ContentProtection schemeIdUri="urn:mpeg:dash:mp4protection:2011" value="cenc"/></AdaptationSet></Period></MPD>'),
    '/watch': ('text/html; charset=utf-8', '<!DOCTYPE html><html><body>A video page</body></html>'),
    '/clip.mp4': ('video/mp4', SEGMENT),
}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/to-the-mac':
            self.send_response(302)
            self.send_header('Location', 'http://127.0.0.1:%d/clip.mp4' % self.server.server_address[1])
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        if self.path not in SITE:
            self.send_error(404)
            return
        ctype, body = SITE[self.path]
        body = body.encode() if isinstance(body, str) else body
        status = 200
        byte_range = re.match(r'bytes=(\d+)-(\d+)', self.headers.get('Range', ''))
        if byte_range:
            start, end = int(byte_range.group(1)), int(byte_range.group(2))
            self.send_response(206)
            self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, len(body)))
            body = body[start:end + 1]
        else:
            self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Accept-Ranges', 'bytes')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return 'http://127.0.0.1:%d' % server.server_address[1]


class VideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = ThreadingHTTPServer(('127.0.0.1', 0), Site)
        cls.origin = serve(cls.site)

    @classmethod
    def tearDownClass(cls):
        cls.site.shutdown()
        cls.site.server_close()

    def setUp(self):
        # The stand-in site runs on 127.0.0.1, which video links can't otherwise reach (see MacItselfTests).
        if not getattr(self, 'mac_itself', False):
            patcher = mock.patch.object(video, 'reachable', return_value=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.config = load_config(Store(self.tmp.name))
        with open(os.path.join(ROOT, 'agent', 'templates.json')) as f:
            templates = json.load(f)
        self.agent = make_server(App(self.config, Store(self.tmp.name), FakeStats(), os.path.join(ROOT, 'web'), templates),
                                 '127.0.0.1', 0)
        self.base = serve(self.agent)

    def tearDown(self):
        self.agent.shutdown()
        self.agent.server_close()
        self.tmp.cleanup()

    def through_mac(self, url, headers=None):
        path = '/api/video?t=%s&url=%s' % (self.config['token'], urllib.parse.quote(url, safe=''))
        return self.fetch(path, headers)

    def fetch(self, path, headers=None):
        with urllib.request.urlopen(urllib.request.Request(self.base + path, headers=headers or {})) as resp:
            return resp.status, resp.headers, resp.read()

    def test_rewrite_makes_every_link_absolute_and_passes_it_on(self):
        text = '#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,URI="audio/a.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=1\nlow/index.m3u8\n' \
               'https://cdn.example/other.m3u8\n'
        rewritten = video.rewrite_playlist(text, 'https://site.example/live/master.m3u8', lambda u: '<' + u + '>')
        self.assertIn('URI="<https://site.example/live/audio/a.m3u8>"', rewritten)
        self.assertIn('\n<https://site.example/live/low/index.m3u8>\n', rewritten)
        self.assertIn('\n<https://cdn.example/other.m3u8>\n', rewritten)
        self.assertIn('#EXT-X-STREAM-INF:BANDWIDTH=1\n', rewritten)

    def test_hls_plays_through_the_mac_from_master_to_segment(self):
        status, headers, body = self.through_mac(self.origin + '/ts/master.m3u8')
        self.assertEqual(headers['Content-Type'], 'application/vnd.apple.mpegurl')
        variant = body.decode().splitlines()[-1]
        self.assertTrue(variant.startswith('/api/video?t='), variant)
        segment = self.fetch(variant)[2].decode().splitlines()[3]
        self.assertEqual(self.fetch(segment)[2], SEGMENT)

    def test_a_playlist_is_known_by_its_content_too(self):
        _, headers, body = self.through_mac(self.origin + '/no-extension')
        self.assertIn('/api/video?t=', body.decode())

    def test_byte_ranges_pass_through_for_seeking(self):
        status, headers, body = self.through_mac(self.origin + '/clip.mp4', {'Range': 'bytes=10-19'})
        self.assertEqual(status, 206)
        self.assertEqual(headers['Content-Range'], 'bytes 10-19/1024')
        self.assertEqual(body, SEGMENT[10:20])

    def test_only_web_links_are_fetched(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.through_mac('file:///etc/passwd')
        caught.exception.close()
        self.assertEqual(caught.exception.code, 400)

    def test_needs_the_token(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.fetch('/api/video?url=' + urllib.parse.quote(self.origin + '/clip.mp4', safe=''))
        caught.exception.close()
        self.assertEqual(caught.exception.code, 401)

    def test_problems_ios_9_cannot_play(self):
        cases = {'/ts/master.m3u8': {'problem': None}, '/clip.mp4': {'problem': None},
                 '/fmp4/master.m3u8': {'problem': 'fmp4'}, '/hevc.m3u8': {'problem': 'hevc'},
                 '/drm.m3u8': {'problem': 'drm'}, '/clip.mpd': {'problem': 'dash'},
                 '/cenc.mpd': {'problem': 'dash_drm'}, '/watch': {'problem': 'page'},
                 '/missing.m3u8': {'problem': 'http', 'status': 404}}
        for path, expected in cases.items():
            self.assertEqual(video.problem(self.origin + path), expected, path)
        self.assertEqual(video.problem('http://127.0.0.1:1/nothing'), {'problem': 'unreachable'})


class MacItselfTests(unittest.TestCase):
    """Video links reach the local network (a NAS), but not services that listen only on the Mac."""
    mac_itself = True
    # The same stand-in site and agent as VideoTests, without letting links reach 127.0.0.1.
    setUpClass = VideoTests.__dict__['setUpClass']
    tearDownClass = VideoTests.__dict__['tearDownClass']
    setUp, tearDown, through_mac, fetch = VideoTests.setUp, VideoTests.tearDown, VideoTests.through_mac, VideoTests.fetch

    def test_addresses_of_the_mac_itself_are_refused(self):
        refused = ('127.0.0.1', '127.8.9.1', '::1', '::ffff:127.0.0.1', '0.0.0.0', '0.1.2.3', '::', '224.0.0.251')
        allowed = ('192.168.1.20', '10.0.0.5', '172.16.0.9', 'fe80::1', '169.254.10.20', '93.184.216.34', '2606:4700::1')
        for address in refused:
            self.assertFalse(video.reachable(fetch._ip((address,))), address)
        for address in allowed:
            self.assertTrue(video.reachable(fetch._ip((address,))), address)

    def test_a_link_to_the_mac_is_refused(self):
        for url in (self.origin + '/clip.mp4', 'http://localhost:%d/clip.mp4' % self.site.server_address[1]):
            with self.assertRaises(urllib.error.HTTPError, msg=url) as caught:
                self.through_mac(url)
            caught.exception.close()
            self.assertEqual(caught.exception.code, 400)
        self.assertEqual(video.problem(self.origin + '/clip.mp4'), {'problem': 'mac'})

    def test_a_redirect_to_the_mac_is_refused(self):
        # The first connection, to the site, is let in; the one its redirect leads to is the Mac's.
        with mock.patch.object(video, 'reachable', side_effect=[True, False]):
            with self.assertRaises(fetch.Refused):
                video.open_link(self.origin + '/to-the-mac')

    def test_the_address_is_checked_when_connecting(self):
        # A name that pointed somewhere else when the link was saved now resolves to the Mac (DNS rebinding).
        rebound = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 80))]
        with mock.patch.object(fetch.socket, 'getaddrinfo', return_value=rebound):
            with self.assertRaises(fetch.Refused):
                video.open_link('http://video.example/clip.mp4')


if __name__ == '__main__':
    unittest.main()
