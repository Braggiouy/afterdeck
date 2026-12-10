import json
import socket
import time
import unittest
from unittest import mock

from agent import actions, events, github, icons, youtube
from agent.macos import CommandError
from agent.live import Hub


class MusicTest(unittest.TestCase):
    def test_prefers_the_playing_player_and_normalises_units(self):
        replies = {
            'Spotify': 'paused\tA\tB\tC\thttps://art\t50\t200000\t10,5',
            'Music': 'playing\tSong\tArtist\tAlbum\tABC123\t70\t180.5\t42.25',
        }
        with mock.patch.object(actions, 'osascript', side_effect=lambda s: replies['Music' if '"Music"' in s else 'Spotify']):
            status = actions.music_status()
        self.assertEqual(status['player'], 'Music')
        self.assertEqual(status['duration'], 180.5)
        self.assertEqual(status['position'], 42.25)

    def test_spotify_duration_is_milliseconds(self):
        replies = {'Spotify': 'playing\tA\tB\tC\thttps://art\t50\t200000\t10,5', 'Music': 'closed'}
        with mock.patch.object(actions, 'osascript', side_effect=lambda s: replies['Music' if '"Music"' in s else 'Spotify']):
            status = actions.music_status()
        self.assertEqual(status['player'], 'Spotify')
        self.assertEqual(status['duration'], 200.0)
        self.assertEqual(status['position'], 10.5)

    def test_unknown_player_is_rejected(self):
        with self.assertRaises(actions.ActionError):
            actions.music_command('playpause', player='Finder')


class IconTest(unittest.TestCase):
    def test_app_names_cannot_be_paths(self):
        for name in ('../etc', '/Applications/Safari', '.hidden', ''):
            with self.assertRaises(actions.ActionError):
                icons.find_app(name)

    def test_icons_are_only_fetched_from_public_addresses(self):
        for url in ('http://127.0.0.1:8765/', 'http://localhost:5000/x', 'http://[::1]/', 'http://[::ffff:127.0.0.1]/',
                    'http://192.168.1.5/', 'https://10.0.0.1/', 'http://169.254.169.254/'):
            with self.assertRaises(ValueError, msg=url):
                icons._get(url, 10)

    def test_icon_address_is_checked_when_connecting(self):
        # A name that resolved to a public address before now resolves to the Mac (DNS rebinding).
        rebound = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 80))]
        with mock.patch.object(icons.socket, 'getaddrinfo', return_value=rebound):
            with self.assertRaises(ValueError):
                icons._get('http://example.com/favicon.ico', 10)

    def test_icons_use_only_http(self):
        for url in ('file:///etc/passwd', 'ftp://example.com/x'):
            with self.assertRaises(OSError, msg=url):
                icons._get(url, 10)

    def test_apps_open_by_name_only(self):
        for name in ('/tmp/evil.app', '../evil', '.hidden'):
            with self.assertRaises(actions.ActionError):
                actions.open_app(name)

    def test_image_sniffing(self):
        self.assertEqual(actions.image_type(b'\x89PNG\r\n'), 'image/png')
        self.assertEqual(actions.image_type(b'\x00\x00\x01\x00'), 'image/x-icon')
        self.assertIsNone(actions.image_type(b'<html>'))


class EventsTest(unittest.TestCase):
    def test_ended_events_are_dropped_and_times_are_local(self):
        now = time.time()
        raw = [
            {'title': 'Done', 'start': now - 7200, 'end': now - 3600, 'allDay': False},
            {'title': 'Soon', 'start': now + 3600, 'end': now + 5400, 'allDay': False,
             'location': 'Room 4', 'url': '', 'key': 'K1',
             'notes': 'Join: <https://teams.microsoft.com/l/meetup-join/19%3a1> thanks'},
        ]
        raw[0].update(location='', url='', notes='', key='K0')
        events._cache.clear()
        with mock.patch.object(events, 'run', return_value=json.dumps(raw)):
            data = events.get_events(1)
        self.assertEqual([e['title'] for e in data['events']], ['Soon'])
        self.assertRegex(data['events'][0]['from'], r'^\d\d:\d\d$')
        self.assertEqual(data['events'][0]['link'], 'https://teams.microsoft.com/l/meetup-join/19%3a1')
        self.assertIn('now', events.get_events(1))  # also when served from the cache


class MeetingLinkTest(unittest.TestCase):
    def test_only_real_meeting_domains_count(self):
        self.assertEqual(events.MEETING_LINK.search('see https://us02web.zoom.us/j/123 ').group(0), 'https://us02web.zoom.us/j/123')
        self.assertIsNone(events.MEETING_LINK.search('https://evilzoom.us/j/1'))
        self.assertIsNone(events.MEETING_LINK.search('https://zoom.us.evil.com/j/1'))


class MeetingKeyTest(unittest.TestCase):
    def press(self, kind, running, tabs=''):
        calls = []

        def osascript(script, *args):
            calls.append((script, args))
            if 'bundle identifier' in script:
                return ', '.join(running)
            return tabs if 'count of windows' in script else ''

        with mock.patch.object(actions, 'osascript', side_effect=osascript):
            return actions.meeting_key(kind), calls[-1][1]

    def test_new_teams_is_found_by_bundle_id(self):
        self.assertEqual(self.press('camera', ['com.apple.finder', 'com.microsoft.teams2']), ('Teams', ('com.microsoft.teams2', 'o', 'shift')))
        self.assertEqual(self.press('leave', ['com.microsoft.teams2']), ('Teams', ('com.microsoft.teams2', 'h', 'shift')))
        self.assertEqual(self.press('mic', ['us.zoom.xos']), ('Zoom', ('us.zoom.xos', 'a', 'shift')))

    def test_zoom_has_no_leave_shortcut(self):
        with self.assertRaises(actions.ActionError):
            self.press('leave', ['us.zoom.xos'])

    def test_google_meet_tab_wins_over_a_running_app(self):
        tabs = '1\t1\thttps://mail.google.com/\n2\t3\thttps://meet.google.com/abc-defg-hij?authuser=0\n'
        running = ['com.microsoft.teams2', 'com.google.Chrome']
        self.assertEqual(self.press('mic', running, tabs), ('Google Meet', ('2', '3', 'd')))
        self.assertEqual(self.press('leave', running, tabs), ('Google Meet', ('2', '3', 'w')))

    def test_meet_home_page_is_not_a_meeting(self):
        with self.assertRaises(actions.ActionError):
            self.press('camera', ['com.google.Chrome'], '1\t1\thttps://meet.google.com/landing\n')


class YouTubeTest(unittest.TestCase):
    def test_links_give_video_and_playlist_ids(self):
        self.assertEqual(youtube.parse('https://youtu.be/dQw4w9WgXcQ?t=3'), ('dQw4w9WgXcQ', None))
        self.assertEqual(youtube.parse('https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL123'), ('dQw4w9WgXcQ', 'PL123'))
        self.assertEqual(youtube.parse('https://m.youtube.com/playlist?list=PL123'), (None, 'PL123'))
        for link in ('https://www.youtube.com/', 'https://evil.com/watch?v=dQw4w9WgXcQ', 'dQw4w9WgXcQ'):
            with self.assertRaises(actions.ActionError, msg=link):
                youtube.parse(link)

    def test_mac_video_is_the_first_youtube_tab(self):
        tabs = [('Safari', '1', '1', 'https://www.youtube.com/'), ('Safari', '1', '2', 'https://youtu.be/dQw4w9WgXcQ')]
        with mock.patch.object(youtube, 'running_apps', return_value=set()), \
                mock.patch.object(youtube, 'browser_tabs', return_value=tabs), \
                mock.patch.object(youtube, 'get_json', return_value={'title': 'Song', 'author_name': 'Band'}):
            youtube._oembed.cache_clear()
            found = youtube.from_mac()
        self.assertEqual((found['id'], found['title'], found['channel']), ('dQw4w9WgXcQ', 'Song', 'Band'))

    def test_search_without_a_key_uses_the_site_search(self):
        reply = {'contents': {'any': [{'videoRenderer': {'videoId': 'dQw4w9WgXcQ', 'title': {'runs': [{'text': 'Song'}]},
                                                         'ownerText': {'runs': [{'text': 'Band'}]}}},
                                      {'channelRenderer': {'channelId': 'UC1'}}]}}
        with mock.patch.object(youtube, 'post_json', return_value=reply):
            items = youtube.search(None, 'lofi')['items']
        self.assertEqual([(v['id'], v['title'], v['channel']) for v in items], [('dQw4w9WgXcQ', 'Song', 'Band')])

    def test_search_with_a_key_unescapes_titles(self):
        reply = {'items': [{'id': {'videoId': 'dQw4w9WgXcQ'}, 'snippet': {'title': 'Rock &amp; Roll', 'channelTitle': 'A&#39;s'}}]}
        with mock.patch.object(youtube, 'get_json', return_value=reply):
            items = youtube.search('key', 'lofi')['items']
        self.assertEqual(items, [{'id': 'dQw4w9WgXcQ', 'list': None, 'title': 'Rock & Roll', 'channel': "A's",
                                  'thumb': 'https://i.ytimg.com/vi/dQw4w9WgXcQ/mqdefault.jpg'}])


class IdleTest(unittest.TestCase):
    def test_idle_minutes_from_ioreg(self):
        from agent.macos import parse_idle_minutes
        self.assertEqual(parse_idle_minutes('  | |   "HIDIdleTime" = 5365174125\n'), 0)
        self.assertEqual(parse_idle_minutes('"HIDIdleTime" = 600000000000'), 10)
        with self.assertRaises(ValueError):
            parse_idle_minutes('nothing here')


class HubTest(unittest.TestCase):
    def test_new_listeners_get_the_last_state_and_only_changes_are_pushed(self):
        hub = Hub()
        hub.publish('music', {'state': 'paused'})
        q = hub.subscribe(['music'])
        self.assertEqual(q.get_nowait(), ('music', '{"state": "paused"}'))
        hub.publish('music', {'state': 'paused'})
        self.assertTrue(q.empty())
        hub.publish('music', {'state': 'playing'})
        self.assertEqual(q.get_nowait()[1], '{"state": "playing"}')
        hub.unsubscribe(q)
        hub.publish('music', {'state': 'paused'})
        self.assertTrue(q.empty())


class NotificationsTest(unittest.TestCase):
    def test_low_battery_alerts_once(self):
        from agent.notifications import Notifications

        class Stats:
            level = {'percent': 10, 'state': 'discharging'}

            def battery(self):
                return self.level

        stats = Stats()
        centre = Notifications(Hub(), {'permissions': {'stats': True, 'calendar': False}}, stats)
        centre.check()
        centre.check()
        self.assertEqual([n['title'] for n in centre.snapshot()['items']], ['Mac battery low'])
        stats.level = {'percent': 80, 'state': 'charging'}
        centre.check()
        stats.level = {'percent': 9, 'state': 'discharging'}
        centre.check()
        self.assertEqual(len(centre.snapshot()['items']), 2)

    def test_meeting_alert_carries_the_event_to_join(self):
        from agent.notifications import Notifications

        start = time.time() + 120
        meetings = {'events': [
            {'id': 'a@1', 'title': 'Standup', 'start': start, 'from': '10:00', 'location': '', 'allDay': False, 'link': 'https://zoom.us/j/1'},
            {'id': 'b@1', 'title': 'Lunch', 'start': start, 'from': '10:00', 'location': '', 'allDay': False, 'link': None}]}
        centre = Notifications(Hub(), {'permissions': {'stats': False, 'calendar': True}}, None)
        centre.focus_ready = True
        with mock.patch.object(events, 'get_events', return_value=meetings):
            centre.check()
        self.assertEqual({n['title']: n['event'] for n in centre.snapshot()['items']}, {'Standup': 'a@1', 'Lunch': None})


def _pr(number, state=None, draft=False):
    rollup = {'state': state} if state else None
    return {'number': number, 'title': 'PR %d' % number, 'url': 'https://github.com/o/r/pull/%d' % number,
            'isDraft': draft, 'repository': {'nameWithOwner': 'o/r'},
            'commits': {'nodes': [{'commit': {'statusCheckRollup': rollup}}]}}


class GithubTests(unittest.TestCase):
    def test_parse_maps_check_states(self):
        reply = {'data': {'mine': {'nodes': [_pr(1, 'SUCCESS'), _pr(2, 'ERROR'), _pr(3, draft=True), {}]},
                          'review': {'nodes': [_pr(4, 'EXPECTED')]}}}
        pulls = github.parse(json.dumps(reply))
        self.assertEqual([p['checks'] for p in pulls['mine']], ['success', 'failure', None])
        self.assertTrue(pulls['mine'][2]['draft'])
        self.assertEqual(pulls['review'][0], {'repo': 'o/r', 'number': 4, 'title': 'PR 4',
                                              'url': 'https://github.com/o/r/pull/4', 'draft': False, 'checks': 'pending'})

    def test_missing_gh_is_explained(self):
        with mock.patch.object(github.shutil, 'which', return_value=None):
            with self.assertRaisesRegex(actions.ActionError, 'brew install gh'):
                github.get_pulls()

    def test_signed_out_gh_is_explained(self):
        error = CommandError('To get started with GitHub CLI, please run:  gh auth login')
        with mock.patch.object(github, '_gh', return_value='gh'), mock.patch.object(github, 'run', side_effect=error):
            with self.assertRaisesRegex(actions.ActionError, 'Sign in to GitHub'):
                github.get_pulls()

if __name__ == '__main__':
    unittest.main()
