import json
import os
import socket
import threading
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

from agent import actions, awake, backup, bluetooth, clock, commands, downloads, drives, mail, events, fetch, github, host, icons, news, photos, speedtest, weather
from agent.errors import ActionError, CommandError, NotFound
from agent.mac import apps, meetings, music, stats, system
from agent.mac import mail as mac_mail
from agent.live import Hub


class MusicTest(unittest.TestCase):
    def test_prefers_the_playing_player_and_normalises_units(self):
        replies = {
            'Spotify': 'paused\tA\tB\tC\thttps://art\t50\t200000\t10,5',
            'Music': 'playing\tSong\tArtist\tAlbum\tABC123\t70\t180.5\t42.25',
        }
        with mock.patch.object(music, '_installed', return_value=True), \
                mock.patch.object(music, 'osascript', side_effect=lambda s: replies['Music' if '"Music"' in s else 'Spotify']):
            status = music.status()
        self.assertEqual(status['player'], 'Music')
        self.assertEqual(status['duration'], 180.5)
        self.assertEqual(status['position'], 42.25)

    def test_spotify_duration_is_milliseconds(self):
        replies = {'Spotify': 'playing\tA\tB\tC\thttps://art\t50\t200000\t10,5', 'Music': 'closed'}
        with mock.patch.object(music, '_installed', return_value=True), \
                mock.patch.object(music, 'osascript', side_effect=lambda s: replies['Music' if '"Music"' in s else 'Spotify']):
            status = music.status()
        self.assertEqual(status['player'], 'Spotify')
        self.assertEqual(status['duration'], 200.0)
        self.assertEqual(status['position'], 10.5)

    def test_unknown_player_is_rejected(self):
        with self.assertRaises(actions.ActionError):
            actions.music_command('playpause', player='Finder')


class IconTest(unittest.TestCase):
    def test_app_names_cannot_be_paths(self):
        for name in ('../etc', '/Applications/Safari', '..\\x', '.hidden', '', ' '):
            with self.assertRaises(actions.ActionError, msg=name):
                actions.app_name(name)
        self.assertEqual(actions.app_name(' Safari '), 'Safari')

    def test_icons_are_only_fetched_from_public_addresses(self):
        for url in ('http://127.0.0.1:8765/', 'http://localhost:5000/x', 'http://[::1]/', 'http://[::ffff:127.0.0.1]/',
                    'http://192.168.1.5/', 'https://10.0.0.1/', 'http://169.254.169.254/'):
            with self.assertRaises(ValueError, msg=url):
                icons._get(url, 10)

    def test_icon_address_is_checked_when_connecting(self):
        # A name that resolved to a public address before now resolves to the Mac (DNS rebinding).
        rebound = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('127.0.0.1', 80))]
        with mock.patch.object(fetch.socket, 'getaddrinfo', return_value=rebound):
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
        self.assertEqual(icons.image_type(b'\x89PNG\r\n'), 'image/png')
        self.assertEqual(icons.image_type(b'\x00\x00\x01\x00'), 'image/x-icon')
        self.assertIsNone(icons.image_type(b'<html>'))



class CacheTest(unittest.TestCase):
    def test_values_expire_and_a_failed_reload_can_keep_the_last_one(self):
        from agent.cache import Cache
        cache = Cache(60)
        self.assertEqual(cache.get('k', lambda: 1), 1)
        self.assertEqual(cache.get('k', lambda: 2), 1)  # still fresh
        cache._items['k'] = (0, 1)  # expired

        def offline():
            raise OSError('offline')

        self.assertEqual(cache.get('k', offline, keep_stale=True), 1)
        with self.assertRaises(OSError):
            cache.get('k', offline)

    def test_the_oldest_value_goes_when_full(self):
        from agent.cache import Cache
        cache = Cache(60, max_items=2)
        for key in 'abc':
            cache.get(key, lambda: key)
        self.assertEqual((len(cache), 'a' in cache, 'c' in cache), (2, False, True))

    def test_a_disk_cache_makes_each_file_once_and_never_leaves_half_a_file(self):
        import tempfile
        from agent.cache import DiskCache
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        disk = DiskCache(tmp.name)
        made = []
        with mock.patch('os.replace', wraps=os.replace) as replace:
            self.assertEqual(disk.get('k', lambda: made.append(1) or b'data'), b'data')
            self.assertEqual(disk.get('k', lambda: made.append(1) or b'other'), b'data')
        self.assertEqual(made, [1])
        replace.assert_called_once()  # written to a temporary file, then moved into place
        self.assertEqual(os.listdir(tmp.name), [os.path.basename(disk.path('k'))])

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
        with mock.patch.object(host.calendar, 'events', return_value=raw):
            data = events.get_events(1)
        self.assertEqual([e['title'] for e in data['events']], ['Soon'])
        self.assertRegex(data['events'][0]['from'], r'^\d\d:\d\d$')
        self.assertEqual(data['events'][0]['link'], 'https://teams.microsoft.com/l/meetup-join/19%3a1')
        self.assertIn('now', events.get_events(1))  # also when served from the cache

    def test_a_meeting_still_running_from_yesterday_belongs_to_today(self):
        now = time.time()
        raw = [{'title': 'Late call', 'start': now - 2 * 86400, 'end': now + 1800, 'allDay': False,
                'location': '', 'url': '', 'notes': 'https://zoom.us/j/1', 'key': 'K2'}]
        events._cache.clear()
        with mock.patch.object(host.calendar, 'events', return_value=raw):
            data = events.get_events(1)
        self.assertEqual(data['events'][0]['day'], data['today'])  # so the iPad offers Join, under Today

    def test_calendar_access_is_requested_on_macos_12_and_13_too(self):
        from agent.mac import calendar
        self.assertIn('requestFullAccessToEventsWithCompletion', calendar.REQUEST_SCRIPT)  # macOS 14 and later
        self.assertIn('requestAccessToEntityTypeCompletion', calendar.REQUEST_SCRIPT)  # macOS 12 and 13


class PrivacyPaneTest(unittest.TestCase):
    def test_each_macos_names_its_own_settings_app(self):
        from agent.mac import system
        for version, pane in (('12.7.4', 'System Preferences > Security & Privacy > Privacy > Calendars'),
                              ('13.0', 'System Settings > Privacy & Security > Calendars'),
                              ('15.2', 'System Settings > Privacy & Security > Calendars'),
                              ('', 'System Settings > Privacy & Security > Calendars')):
            with mock.patch.object(system.platform, 'mac_ver', return_value=(version, ('', '', ''), '')):
                self.assertEqual(system.privacy_pane('Calendars'), pane)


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

        with mock.patch.object(meetings, 'osascript', side_effect=osascript):
            return meetings.press(kind), calls[-1][1]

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


class ClipboardTest(unittest.TestCase):
    def test_text_is_returned_and_anything_else_is_explained(self):
        with mock.patch.object(host.system, 'clipboard_text', return_value='https://example.com/live.m3u8'):
            self.assertEqual(actions.clipboard_text(), {'text': 'https://example.com/live.m3u8'})
        for reply in (CommandError("Can't make picture into type text"), '', 'x' * (actions.MAX_CLIPBOARD + 1)):
            with mock.patch.object(host.system, 'clipboard_text', side_effect=[reply]), self.assertRaises(actions.ActionError):
                actions.clipboard_text()


class SetClipboardTest(unittest.TestCase):
    def test_text_goes_to_the_macs_clipboard_as_an_argument(self):
        with mock.patch.object(system, 'osascript') as osascript:
            actions.set_clipboard('Café "quoted" end tell')
        self.assertEqual(osascript.call_args.args[1:], ('Café "quoted" end tell',))

    def test_empty_or_long_text_is_refused(self):
        with mock.patch.object(host.system, 'set_clipboard_text') as set_text:
            for text in ('', '  ', None, 'x' * (actions.MAX_CLIPBOARD + 1)):
                with self.assertRaises(actions.ActionError):
                    actions.set_clipboard(text)
        set_text.assert_not_called()


class RouterAddressTest(unittest.TestCase):
    WIFI = 'State:/Network/Service/WIFI/IPv4'
    VPN = 'State:/Network/Service/VPN/IPv4'

    def lookup(self, primary):
        store = {
            'show State:/Network/Global/IPv4': '<dictionary> {\n  PrimaryService : %s\n}' % primary if primary else '',
            'list State:/Network/Service/[^/]+/IPv4': '  subKey [0] = %s\n  subKey [1] = %s' % (self.VPN, self.WIFI),
            'show ' + self.WIFI: '<dictionary> {\n  ARPResolvedHardwareAddress : 12:34:56:78:9A:BC\n}',
            'show ' + self.VPN: '<dictionary> {\n  InterfaceName : utun4\n}',
        }
        with mock.patch.object(system, '_scutil', side_effect=store.get):
            return system.router_address()

    def test_primary_network(self):
        self.assertEqual(self.lookup('WIFI'), '12:34:56:78:9a:bc')

    def test_behind_a_vpn_uses_the_network_under_it(self):
        self.assertEqual(self.lookup('VPN'), '12:34:56:78:9a:bc')

    def test_offline(self):
        self.assertIsNone(self.lookup(None))


class IdleTest(unittest.TestCase):
    def test_idle_minutes_from_ioreg(self):
        from agent.mac.stats import parse_idle_minutes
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


    def test_an_idle_hub_waits_instead_of_polling(self):
        hub = Hub()
        waits = []
        real_wait = hub.wake.wait
        hub.wake.wait = lambda timeout=None: waits.append(timeout) or real_wait(timeout)
        q = hub.subscribe([])
        hub.unsubscribe(q)
        time.sleep(0.5)
        self.assertLessEqual(len(waits), 2)  # polling every 0.1 s would have woken about 5 times
        self.assertIsNone(waits[-1])  # nobody listens: it sleeps until someone subscribes

    def test_poke_refreshes_a_topic_at_once(self):
        hub = Hub()
        calls = []
        hub.add('music', lambda: calls.append(1) or {'n': len(calls)}, 60)
        q = hub.subscribe(['music'])
        self.assertEqual(q.get(timeout=1)[0], 'music')
        hub.poke('music')
        self.assertEqual(q.get(timeout=1)[1], '{"n": 2}')  # well before the 60 s interval
        hub.unsubscribe(q)

    def test_a_poke_during_a_fetch_is_not_lost(self):
        hub = Hub()
        calls = []
        fetching = threading.Event()
        release = threading.Event()

        def fetch():
            calls.append(1)
            if len(calls) == 2:  # the second fetch is under way when the command pokes the topic
                fetching.set()
                release.wait(1)
            return {'n': len(calls)}

        hub.add('music', fetch, 60)
        q = hub.subscribe(['music'])
        self.assertEqual(q.get(timeout=1)[1], '{"n": 1}')
        hub.poke('music')
        self.assertTrue(fetching.wait(1))
        hub.poke('music')  # e.g. play pressed while the old state was being read
        release.set()
        self.assertEqual(q.get(timeout=1)[1], '{"n": 2}')
        self.assertEqual(q.get(timeout=1)[1], '{"n": 3}')  # fetched again, not after the 60 s interval
        hub.unsubscribe(q)


class NotificationsTest(unittest.TestCase):
    def test_a_slow_watcher_doesnt_hold_up_the_check(self):
        from agent.notifications import Notifications

        centre = Notifications(Hub(), {'permissions': {'stats': False, 'calendar': False}}, None)
        started, release, finished = [], threading.Event(), threading.Event()

        def slow():
            started.append(1)
            release.wait(5)
            finished.set()
        centre.watchers.append(slow)
        centre.check()
        centre.check()  # while the first run is still going: not started again
        self.assertFalse(finished.is_set())  # check() returned while the watcher was still busy
        release.set()
        self.assertTrue(finished.wait(1))
        self.assertEqual(started, [1])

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

    def test_low_bluetooth_batteries_alert_once_per_device(self):
        from agent.notifications import Notifications

        found = [{'name': 'Magic Mouse', 'levels': {'main': 10}}, {'name': 'AirPods', 'levels': {'left': 60, 'right': 12}}]
        centre = Notifications(Hub(), {'permissions': {'stats': False, 'calendar': False, 'bluetooth': True}}, None)
        with mock.patch.object(bluetooth, 'devices', side_effect=lambda: {'devices': found}):
            centre.check()
            centre.check()
            self.assertEqual([n['title'] for n in centre.snapshot()['items']], ['AirPods battery low', 'Magic Mouse battery low'])
            found[0]['levels']['main'] = 100
            centre.check()
            found[0]['levels']['main'] = 14
            centre.check()
        self.assertEqual(len(centre.snapshot()['items']), 3)
        self.assertEqual(centre.snapshot()['items'][0]['i18n']['title'], ['{device} battery low', {'device': 'Magic Mouse'}])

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

    def test_meetings_from_over_a_day_ago_are_forgotten(self):
        from agent.notifications import Notifications

        centre = Notifications(Hub(), {'permissions': {'stats': False, 'calendar': True}}, None)
        centre.focus_ready = True
        centre.alerted = {('Old', time.time() - 2 * 86400), ('Recent', time.time() - 3600)}
        with mock.patch.object(events, 'get_events', return_value={'events': []}):
            centre.check()
        self.assertEqual({k[0] for k in centre.alerted}, {'Recent'})

    def _store(self):
        import tempfile
        from agent.config import Store
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Store(tmp.name)

    def test_notifications_survive_a_restart(self):
        from agent.notifications import Notifications

        store = self._store()
        config = {'permissions': {'stats': False, 'calendar': False}}
        Notifications(Hub(), config, None, store).add('Build finished')
        again = Notifications(Hub(), config, None, store)
        self.assertEqual([n['title'] for n in again.snapshot()['items']], ['Build finished'])
        self.assertEqual(again.add('Next')['id'], 2)  # ids keep counting, so the iPad doesn't think it saw it

    def test_battery_alert_is_translatable(self):
        from agent.notifications import Notifications

        class Stats:
            def battery(self):
                return {'percent': 12, 'state': 'discharging'}

        centre = Notifications(Hub(), {'permissions': {'stats': True, 'calendar': False}}, Stats())
        centre.check()
        item = centre.snapshot()['items'][0]
        self.assertEqual(item['body'], '12% remaining')
        self.assertEqual(item['i18n']['body'], ['{percent}% remaining', {'percent': 12}])

    def test_focus_from_join_is_turned_off_after_a_restart(self):
        from agent.notifications import Notifications

        store = self._store()
        config = {'permissions': {'stats': False, 'calendar': False}}
        with mock.patch.object(host.shortcuts, 'set_focus') as set_focus:
            centre = Notifications(Hub(), config, None, store)
            centre.focus_ready = True
            self.assertTrue(centre.focus_until(time.time() + 3600))
            centre.focus_timer.cancel()  # the agent stops before the meeting ends
            self.assertIsNotNone(store.read('notifications.json')['focusEnd'])
            state = store.read('notifications.json')
            state['focusEnd'] = time.time() - 1  # ...and starts again after it
            store.write('notifications.json', state)
            restarted = Notifications(Hub(), config, None, store)
            deadline = time.time() + 2
            while ((restarted.focus or store.read('notifications.json')['focusEnd'] is not None)
                   and time.time() < deadline):  # the overdue "off" runs on the timer's thread
                time.sleep(0.01)
        self.assertEqual(set_focus.call_args_list, [mock.call(True), mock.call(False)])
        self.assertFalse(restarted.focus)
        self.assertIsNone(store.read('notifications.json')['focusEnd'])

    def test_flipping_focus_by_hand_cancels_the_pending_off(self):
        from agent.notifications import Notifications

        with mock.patch.object(host.shortcuts, 'set_focus'):
            centre = Notifications(Hub(), {'permissions': {}}, None, self._store())
            centre.focus_ready = True
            centre.focus_until(time.time() + 3600)
            centre.set_focus(True)
        self.assertIsNone(centre.focus_timer)
        self.assertIsNone(centre.focus_end)



def _pr(number, state=None, draft=False):
    rollup = {'state': state} if state else None
    return {'number': number, 'title': 'PR %d' % number, 'url': 'https://github.com/o/r/pull/%d' % number,
            'isDraft': draft, 'repository': {'nameWithOwner': 'o/r'},
            'commits': {'nodes': [{'commit': {'statusCheckRollup': rollup}}]}}


class OpenUrlTest(unittest.TestCase):
    def test_only_a_whole_http_url_opens(self):
        with mock.patch.object(host.system, 'open_url') as opened:
            actions.open_url('https://example.com/a')
            for bad in ('https://example.com\n', 'file:///etc/passwd', 'https://a b', 'javascript:alert(1)'):
                with self.assertRaises(actions.ActionError):
                    actions.open_url(bad)
        opened.assert_called_once_with('https://example.com/a')


class WeatherCacheTest(unittest.TestCase):
    def setUp(self):
        weather._places.clear()
        weather._cache.clear()

    def test_impossible_coordinates_are_refused_before_any_request(self):
        with mock.patch.object(weather, '_get') as get:
            for lat, lon in (('nan', '1'), ('inf', '1'), ('91', '0'), ('0', '-181')):
                with self.assertRaises(ValueError):
                    weather.locate(lat, lon)
        get.assert_not_called()

    def test_air_quality_is_named_by_its_band_and_optional(self):
        place = {'name': 'X', 'lat': 1, 'lon': 2}
        forecast = {'current': {'temperature_2m': 1, 'apparent_temperature': 1, 'weather_code': 0, 'wind_speed_10m': 1,
                                'uv_index': 2.6},
                    'daily': {'time': [], 'temperature_2m_max': [], 'temperature_2m_min': [], 'weather_code': []}}

        def reply(url, params):
            if url == weather.AIR_URL:
                return {'current': {'us_aqi': 101}}
            return forecast
        with mock.patch.object(weather, '_get', side_effect=reply):
            data = weather._forecast(place, 'c', air=True)
            self.assertNotIn('air', weather._forecast(place, 'c'))
        self.assertEqual(data['air'], {'index': 101, 'text': 'Unhealthy for some'})
        self.assertEqual(data['current']['uv'], 2.6)

        def offline(url, params):
            if url == weather.AIR_URL:
                raise OSError('down')
            return forecast
        with mock.patch.object(weather, '_get', side_effect=offline):
            self.assertIsNone(weather._forecast(place, 'c', air=True)['air'])  # the forecast still shows

    def test_caches_keep_only_the_newest_places(self):
        reply = {'results': [{'name': 'X', 'latitude': 1, 'longitude': 2}]}
        with mock.patch.object(weather, '_get', return_value=reply):
            for i in range(weather.MAX_CACHED + 10):
                weather.geocode('town %d' % i)
        self.assertEqual(len(weather._places), weather.MAX_CACHED)
        self.assertIn('town %d' % (weather.MAX_CACHED + 9), weather._places)
        self.assertNotIn('town 0', weather._places)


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
            with self.assertRaisesRegex(actions.ActionError, 'Install the GitHub CLI'):
                github.get_pulls()

    def test_signed_out_gh_is_explained(self):
        error = CommandError('To get started with GitHub CLI, please run:  gh auth login')
        with mock.patch.object(github, '_gh', return_value='gh'), mock.patch.object(github, 'run', side_effect=error):
            with self.assertRaisesRegex(actions.ActionError, 'Sign in to GitHub'):
                github.get_pulls()


class FakeProcess:
    def __init__(self):
        self.running = True

    def poll(self):
        return None if self.running else 0

    def terminate(self):
        self.running = False

    def wait(self):
        return 0


class AwakeTest(unittest.TestCase):
    def test_on_for_a_while_off_again_and_on_until_turned_off(self):
        started = []

        def stay_awake(seconds=None):
            started.append((seconds, FakeProcess()))
            return started[-1][1]

        keeper = awake.Awake()
        with mock.patch.object(host.system, 'stay_awake', side_effect=stay_awake):
            self.assertEqual(keeper.status(), {'on': False, 'until': None})
            self.assertTrue(keeper.set(True, 60)['until'])
            self.assertEqual(started[0][0], 3600)
            self.assertEqual(keeper.set(True, 0), {'on': True, 'until': None})
            self.assertFalse(started[0][1].running)  # the first one stopped when the second started
            self.assertEqual(keeper.set(False), {'on': False, 'until': None})
            self.assertFalse(started[1][1].running)
            keeper.set(True, 10 ** 6)
            self.assertEqual(started[2][0], awake.MAX_MINUTES * 60)
            with self.assertRaises(actions.ActionError):
                keeper.set(True, 'soon')

    def test_caffeinate_ends_with_the_agent(self):
        with mock.patch.object(system.subprocess, 'Popen') as popen:
            system.stay_awake(600)
        args = popen.call_args[0][0]
        self.assertEqual(args[:2], ['caffeinate', '-i'])
        self.assertEqual(args[args.index('-w') + 1], str(os.getpid()))
        self.assertEqual(args[args.index('-t') + 1], '600')

    def test_a_finished_caffeinate_shows_as_off(self):
        process = FakeProcess()
        keeper = awake.Awake()
        with mock.patch.object(host.system, 'stay_awake', return_value=process):
            keeper.set(True, 60)
        process.running = False  # its time ran out
        self.assertEqual(keeper.status(), {'on': False, 'until': None})


class DarkModeTest(unittest.TestCase):
    def test_reads_and_sets_the_appearance(self):
        with mock.patch.object(system, 'osascript', return_value='true') as script:
            self.assertTrue(system.dark_mode())
            system.set_dark_mode(False)
        self.assertIn('set dark mode to false', script.call_args[0][0])



class CommandsTest(unittest.TestCase):
    CONFIG = {'commands': [{'name': 'Disk', 'run': 'df -h /'}, {'name': 'Disk', 'run': 'ignored'}, {'name': ' '},
                           {'run': 'no name'}, 'junk', {'name': 'Slow', 'run': 'sleep 99'}]}

    def test_only_well_formed_commands_are_offered(self):
        self.assertEqual(commands.configured(self.CONFIG), {'Disk': 'df -h /', 'Slow': 'sleep 99'})
        self.assertEqual(commands.configured({}), {})

    def test_a_run_keeps_its_result_and_the_iPad_can_only_name_a_command(self):
        runner = commands.Commands(self.CONFIG)
        with mock.patch.object(host.system, 'run_command', return_value=(1, '\x1b[31mfull\x1b[0m\n')) as run:
            result = runner.run('Disk')
            with self.assertRaisesRegex(actions.ActionError, 'No command named'):
                runner.run('rm -rf /')
        run.assert_called_once_with('df -h /', commands.TIMEOUT)
        self.assertEqual((result['code'], result['output'], result['stopped']), (1, 'full', False))
        listed = runner.list()['commands']
        self.assertEqual([c['name'] for c in listed], ['Disk', 'Slow'])
        self.assertEqual(listed[0]['last']['output'], 'full')
        self.assertIsNone(listed[1]['last'])

    def test_a_command_that_runs_too_long_is_reported_as_stopped(self):
        timeout = commands.subprocess.TimeoutExpired('sleep', 30)
        with mock.patch.object(host.system, 'run_command', side_effect=timeout):
            result = commands.Commands(self.CONFIG).run('Slow')
        self.assertEqual((result['code'], result['stopped']), (None, True))

    def test_one_run_at_a_time(self):
        runner = commands.Commands(self.CONFIG)
        runner.runs.running.add('Disk')
        with self.assertRaisesRegex(actions.ActionError, 'already running'):
            runner.run('Disk')

    def test_long_output_keeps_its_end(self):
        output = commands.tidy('x' * commands.MAX_OUTPUT + 'END')
        self.assertTrue(output.endswith('END'))
        self.assertEqual(len(output), commands.MAX_OUTPUT + 1)

    @unittest.skipUnless(os.path.exists('/bin/zsh'), 'needs the Mac\'s shell')
    def test_the_mac_runs_it_in_the_login_shell_and_stops_it_in_time(self):
        self.assertEqual(system.run_command('echo out; echo err >&2; exit 3', 10), (3, 'out\nerr\n'))
        started = time.time()
        with self.assertRaises(system.subprocess.TimeoutExpired):
            system.run_command('sleep 20', 0.5)
        self.assertLess(time.time() - started, 5)



class SpeedTestTest(unittest.TestCase):
    # Trimmed from a real `networkQuality -c` on macOS 27.
    OUTPUT = json.dumps({'base_rtt': 35.02545928955078, 'dl_throughput': 505809248, 'ul_throughput': 46672960,
                         'responsiveness': 105.80305480957031, 'interface_name': 'en0', 'il_tls_handshake': [43, 50]})

    def test_reads_speeds_responsiveness_and_latency(self):
        self.assertEqual(system.parse_network_quality(self.OUTPUT),
                         {'download': 505809248, 'upload': 46672960, 'responsiveness': 106, 'latency': 35})

    def test_a_test_without_results_is_an_error(self):
        with self.assertRaisesRegex(CommandError, 'no network'):
            system.parse_network_quality(json.dumps({'error_description': 'no network'}))

    def test_the_last_result_is_kept_and_one_test_runs_at_a_time(self):
        with mock.patch.object(host.system, 'speed_test', return_value={'download': 1}):
            self.assertEqual(speedtest.run()['download'], 1)
            self.assertEqual(speedtest.status()['last']['download'], 1)
            speedtest._runs.running.add('speed')
            try:
                with self.assertRaisesRegex(actions.ActionError, 'already running'):
                    speedtest.run()
            finally:
                speedtest._runs.running.discard('speed')


class BluetoothTest(unittest.TestCase):
    # Trimmed from `system_profiler SPBluetoothDataType -json`, with the battery fields Apple devices add.
    OUTPUT = json.dumps({'SPBluetoothDataType': [{
        'controller_properties': {'controller_state': 'attrib_on'},
        'device_connected': [
            {'MX Master 3S': {'device_address': 'AA:BB', 'device_minorType': 'Mouse'}},
            {'AirPods Pro': {'device_batteryLevelLeft': '80%', 'device_batteryLevelRight': '12%',
                             'device_batteryLevelCase': '55%', 'device_minorType': 'Headphones'}},
            {'Magic Keyboard': {'device_batteryLevelMain': '64%', 'device_minorType': 'Keyboard'}}],
        'device_not_connected': [{'Old Speaker': {'device_batteryLevelMain': '5%'}}]}]})

    def test_reads_the_levels_of_connected_devices(self):
        self.assertEqual(stats.parse_bluetooth(self.OUTPUT), [
            {'name': 'MX Master 3S', 'levels': {}},
            {'name': 'AirPods Pro', 'levels': {'left': 80, 'right': 12, 'case': 55}},
            {'name': 'Magic Keyboard', 'levels': {'main': 64}}])

    def test_lowest_battery_first_and_devices_without_a_level_last(self):
        bluetooth._cache.clear()
        with mock.patch.object(host.stats, 'bluetooth_devices', return_value=stats.parse_bluetooth(self.OUTPUT)):
            self.assertEqual([d['name'] for d in bluetooth.devices()['devices']], ['AirPods Pro', 'Magic Keyboard', 'MX Master 3S'])
        bluetooth._cache.clear()


class TimeMachineTest(unittest.TestCase):
    PREFS = {'Destinations': [{'SnapshotDates': [datetime(2026, 12, 17, 9, 0), datetime(2026, 12, 18, 21, 30)]},
                              {'SnapshotDates': [datetime(2026, 12, 18, 8, 0)]}]}

    def test_reads_the_newest_backup_across_destinations(self):
        state = system.parse_backup({'Running': False, 'Percent': -1}, self.PREFS)
        self.assertEqual(state, {'configured': True, 'running': False, 'percent': None,
                                 'last': datetime(2026, 12, 18, 21, 30, tzinfo=timezone.utc).timestamp()})

    def test_a_running_backup_shows_its_progress(self):
        state = system.parse_backup({'Running': True, 'BackupPhase': 'Copying', 'Percent': 0.4237}, self.PREFS)
        self.assertEqual((state['running'], state['percent']), (True, 42))
        self.assertIsNone(system.parse_backup({'Running': True, 'Percent': -1}, self.PREFS)['percent'])

    def test_no_destination_means_not_set_up(self):
        self.assertEqual(system.parse_backup({'Running': False}, {'PreferencesVersion': 6}),
                         {'configured': False, 'running': False, 'percent': None, 'last': None})

    def test_backing_up_without_a_destination_is_refused(self):
        state = {'configured': False, 'running': False, 'percent': None, 'last': None}
        with mock.patch.object(host.system, 'backup_status', return_value=state), \
                mock.patch.object(host.system, 'start_backup') as start:
            with self.assertRaisesRegex(actions.ActionError, "isn't set up"):
                backup.start()
        start.assert_not_called()

    def test_the_last_backup_is_given_on_the_macs_clock(self):
        state = {'configured': True, 'running': False, 'percent': None, 'last': time.time() - 3 * 86400 - 60}
        with mock.patch.object(host.system, 'backup_status', return_value=state):
            last = backup.status()['last']
        self.assertEqual(last['days'], 3)
        self.assertRegex(last['time'], r'^\d\d:\d\d$')


class NewsTest(unittest.TestCase):
    def setUp(self):
        news._cache.clear()

    def test_reads_rss_headlines_with_their_links_and_times(self):
        feed = b"""<?xml version="1.0"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
            <title><![CDATA[Daily News]]></title><atom:link href="https://x.test/rss" rel="self"/>
            <item><title>First</title><link>https://x.test/1</link><pubDate>Mon, 28 Dec 2026 14:05:00 GMT</pubDate></item>
            <item><title>No date</title><link>https://x.test/2</link></item>
            <item><description>No title, so left out</description></item>
        </channel></rss>"""
        with mock.patch.object(fetch, 'get_bytes', return_value=feed) as get:
            data = news.headlines(' https://x.test/rss ')
        self.assertEqual(get.call_args[1]['via'], fetch.PUBLIC)  # never the Mac or the local network
        self.assertEqual(data['title'], 'Daily News')
        self.assertEqual([i['title'] for i in data['items']], ['First', 'No date'])
        first = data['items'][0]
        self.assertEqual(first['link'], 'https://x.test/1')
        when = datetime(2026, 12, 28, 14, 5, tzinfo=timezone.utc).timestamp()
        self.assertEqual((first['day'], first['time']), (clock.day(when), clock.hhmm(when)))
        self.assertIsNone(data['items'][1]['day'])

    def test_reads_atom_entries_and_their_page_link(self):
        feed = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Releases</title>
            <entry><title>v2</title><link rel="replies" href="https://x.test/c"/><link href="https://x.test/v2"/>
            <updated>2026-12-15T10:00:00Z</updated></entry></feed>"""
        with mock.patch.object(fetch, 'get_bytes', return_value=feed):
            data = news.headlines('https://x.test/atom')
        self.assertEqual(data['items'][0]['link'], 'https://x.test/v2')
        self.assertIsNotNone(data['items'][0]['day'])

    def test_a_page_that_is_not_a_feed_is_named_as_such(self):
        for page in (b'<html><body>Hi</body></html>', b'not xml at all'):
            news._cache.clear()
            with mock.patch.object(fetch, 'get_bytes', return_value=page):
                with self.assertRaises(ActionError) as caught:
                    news.headlines('https://x.test/')
            self.assertEqual(caught.exception.text, 'That address is not a news feed')
        with self.assertRaises(ActionError):
            news.headlines('  ')


class DownloadsTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for i, name in enumerate(['old.pdf', 'Tool.app', 'photos', '.DS_Store', 'movie.mp4.crdownload', 'new.zip']):
            path = os.path.join(tmp.name, name)
            if '.' in name and not name.endswith('.app'):
                with open(path, 'w') as f:
                    f.write('x' * 10)
            else:
                os.mkdir(path)
            time.sleep(0.01)  # each arrives after the last
        patcher = mock.patch.object(downloads, 'FOLDER', tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_newest_first_without_hidden_or_unfinished_files(self):
        files = downloads.recent()['files']
        self.assertEqual([f['name'] for f in files], ['new.zip', 'photos', 'Tool.app', 'old.pdf'])
        self.assertEqual([(f['folder'], f['size'], f['runnable']) for f in files],
                         [(False, 10, False), (True, None, False), (False, mock.ANY, True), (False, 10, False)])

    def test_only_files_in_the_folder_open_and_apps_only_show(self):
        with mock.patch.object(host.system, 'open_file') as open_file, mock.patch.object(host.system, 'reveal') as reveal:
            downloads.open_file('new.zip')
            open_file.assert_called_once_with(os.path.join(downloads.FOLDER, 'new.zip'))
            with self.assertRaisesRegex(actions.ActionError, 'it would run'):
                downloads.open_file('Tool.app')
            downloads.reveal('Tool.app')
            reveal.assert_called_once_with(os.path.join(downloads.FOLDER, 'Tool.app'))
            for name in ('../.ssh/id_rsa', '/etc/hosts', '.DS_Store', None):
                with self.assertRaises(actions.ActionError):
                    downloads.open_file(name)
            self.assertEqual(open_file.call_count, 1)

    def test_a_folder_macos_keeps_private_says_where_to_allow_it(self):
        with mock.patch('os.scandir', side_effect=PermissionError(1, 'Operation not permitted')):
            with self.assertRaisesRegex(actions.ActionError, '^Allow access to Downloads on the Mac: .*Files and Folders$'):
                downloads.recent()
            with self.assertRaisesRegex(actions.ActionError, '^Allow access to Downloads'):
                downloads.reveal('new.zip')


class PhotosTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = os.path.join(tmp.name, 'Frame')
        self.home = os.path.join(tmp.name, 'home')
        os.mkdir(self.folder)
        for name in ['beach.JPG', 'dog.heic', '.hidden.jpg', 'notes.txt']:
            with open(os.path.join(self.folder, name), 'w') as f:
                f.write(name)
        os.mkdir(os.path.join(self.folder, 'album.jpg'))
        self.config = {'photos_folder': self.folder}
        patcher = mock.patch.object(host.system, 'resize_photo', side_effect=self.resize)
        self.resize_photo = patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def resize(src, dest, size):
        with open(dest, 'wb') as f:
            f.write(b'small ' + os.path.basename(src).encode())

    def test_lists_the_photos_in_the_folder_only(self):
        self.assertEqual(photos.photos(self.config), {'photos': ['beach.JPG', 'dog.heic'], 'folder': self.folder})
        self.assertEqual(photos.photos({'photos_folder': os.path.join(self.folder, 'missing')})['photos'], [])
        self.assertEqual(photos.folder({}), '~/Pictures/Afterdeck')
        with mock.patch('os.scandir', side_effect=PermissionError(1, 'Operation not permitted')):
            with self.assertRaisesRegex(actions.ActionError, '^Allow access to ~/Desktop/Frame on the Mac: '):
                photos.photos({'photos_folder': '~/Desktop/Frame'})

    def test_a_photo_is_made_small_once_and_never_from_outside_the_folder(self):
        self.assertEqual(photos.photo(self.config, self.home, 'beach.JPG'), b'small beach.JPG')
        self.assertEqual(photos.photo(self.config, self.home, 'beach.JPG'), b'small beach.JPG')
        self.resize_photo.assert_called_once_with(os.path.join(self.folder, 'beach.JPG'), mock.ANY, photos.SIZE)
        for name in ['../Frame/beach.JPG', 'notes.txt', '.hidden.jpg', 'album.jpg', None]:
            with self.assertRaises(NotFound):
                photos.photo(self.config, self.home, name)

    def test_copies_of_removed_or_changed_photos_are_dropped(self):
        photos.photo(self.config, self.home, 'beach.JPG')
        photos.photo(self.config, self.home, 'dog.heic')
        os.remove(os.path.join(self.folder, 'dog.heic'))
        os.utime(os.path.join(self.folder, 'beach.JPG'), (1, 1))
        self.assertEqual(photos.photo(self.config, self.home, 'beach.JPG'), b'small beach.JPG')
        self.assertEqual(len(os.listdir(os.path.join(self.home, photos.CACHE))), 1)

    def test_a_photo_the_mac_cannot_read_leaves_nothing_behind(self):
        self.resize_photo.side_effect = CommandError('Could not read dog.heic')
        with self.assertRaises(CommandError):
            photos.photo(self.config, self.home, 'dog.heic')
        self.assertEqual(os.listdir(os.path.join(self.home, photos.CACHE)), [])


class DrivesTest(unittest.TestCase):
    VOLUMES = [{'name': 'Macintosh HD', 'path': '/', 'total': 100, 'free': 40, 'ejectable': False},
               {'name': 'Backup', 'path': '/Volumes/Backup', 'total': 50, 'free': 5, 'ejectable': True}]

    def test_the_ipad_sees_names_and_space_but_no_paths(self):
        with mock.patch.object(host.stats, 'volumes', return_value=self.VOLUMES):
            self.assertEqual(drives.drives()['drives'][1], {'name': 'Backup', 'total': 50, 'free': 5, 'ejectable': True})

    def test_only_a_connected_ejectable_drive_is_ejected(self):
        with mock.patch.object(host.stats, 'volumes', return_value=self.VOLUMES), \
                mock.patch.object(host.system, 'eject') as eject:
            drives.eject('Backup')
            for name in ('Macintosh HD', 'Gone', '/Volumes/Backup', None):
                with self.assertRaisesRegex(actions.ActionError, 'is not connected'):
                    drives.eject(name)
        eject.assert_called_once_with('/Volumes/Backup')

    def test_a_share_that_isnt_a_disk_is_unmounted(self):
        with mock.patch.object(system, 'run', side_effect=[CommandError('not a disk'), '']) as run:
            system.eject('/Volumes/share')
        self.assertEqual([c.args[0][:2] for c in run.call_args_list], [['diskutil', 'eject'], ['diskutil', 'unmount']])


class MailTest(unittest.TestCase):
    UNREAD = {'running': True, 'accounts': [{'name': 'Work', 'unread': 3}, {'name': 'Home', 'unread': 1}],
              'latest': [{'id': 'a1@example.com', 'sender': '"Ana Pérez" <ana@example.com>', 'subject': 'Lunch?',
                          'account': 'Home', 'at': time.time()}]}

    def setUp(self):
        mail._cache.clear()
        self.addCleanup(mail._cache.clear)

    def test_sender_names(self):
        self.assertEqual(mail.sender_name('Ana Pérez <ana@example.com>'), 'Ana Pérez')
        self.assertEqual(mail.sender_name('"Pérez, Ana" <ana@example.com>'), 'Pérez, Ana')
        self.assertEqual(mail.sender_name('<ana@example.com>'), 'ana@example.com')
        self.assertEqual(mail.sender_name('ana@example.com'), 'ana@example.com')

    def test_unread_totals_and_messages(self):
        with mock.patch.object(host.mail, 'unread', return_value=self.UNREAD):
            data = mail.unread()
        self.assertEqual((data['total'], data['latest'][0]['sender']), (4, 'Ana Pérez'))
        self.assertEqual(set(data['latest'][0]), {'id', 'sender', 'subject', 'account', 'day', 'time'})

    def test_mail_that_isnt_open_isnt_launched(self):
        with mock.patch.object(host.mail, 'unread', return_value={'running': False}):
            self.assertEqual(mail.unread(), {'running': False})

    def test_only_a_listed_message_opens(self):
        with mock.patch.object(host.mail, 'unread', return_value=self.UNREAD), \
                mock.patch.object(mac_mail, 'run') as run:
            with self.assertRaisesRegex(actions.ActionError, 'no longer unread'):
                mail.open_message('a1@example.com')  # not listed yet
            mail.unread()
            mail.open_message('a1@example.com')
        run.assert_called_once_with(['open', 'message://%3Ca1@example.com%3E'])


if __name__ == '__main__':
    unittest.main()


class PointerTest(unittest.TestCase):
    """CoreGraphics only exists on a Mac, so its calls are replaced, and nothing reaches the real pointer."""

    def setUp(self):
        from agent.mac import pointer
        self.pointer = pointer
        self.cg = mock.MagicMock()
        for name, value in (('_frameworks', lambda: (self.cg, mock.MagicMock(), mock.MagicMock())), ('_allowed', lambda: True),
                            ('_location', lambda: pointer._Point(10, 10)), ('_screens', lambda: (0, 0, 99, 99))):
            patcher = mock.patch.object(pointer, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_moves_stay_on_the_screens(self):
        self.pointer.move(500, -500)
        point = self.cg.CGEventCreateMouseEvent.call_args[0][2]
        self.assertEqual((point.x, point.y), (99, 0))

    def test_distances_and_clicks_are_checked(self):
        for bad in (True, float('nan'), '5', None):
            with self.assertRaises(ActionError):
                self.pointer.move(bad, 0)
        with self.assertRaises(ActionError):
            self.pointer.click('middle')
        with self.assertRaises(ActionError):
            self.pointer.press('f13')
        self.cg.CGEventCreateMouseEvent.assert_not_called()

    def test_a_double_click_is_marked_as_the_second_click(self):
        self.pointer.click('left', 2)
        kinds = [c[0][1] for c in self.cg.CGEventCreateMouseEvent.call_args_list]
        self.assertEqual(kinds, [self.pointer.LEFT_DOWN, self.pointer.LEFT_UP])
        self.assertEqual({c[0][2] for c in self.cg.CGEventSetIntegerValueField.call_args_list}, {2})

    def test_long_text_is_typed_in_pieces_without_splitting_a_character(self):
        self.pointer.type_text('a' * 19 + '\U0001F44B' + 'b')
        lengths = [c[0][1] for c in self.cg.CGEventKeyboardSetUnicodeString.call_args_list]
        self.assertEqual(lengths, [19, 19, 3, 3])  # each piece goes down and up

    def test_without_accessibility_it_says_where_to_allow_it(self):
        with mock.patch.object(self.pointer, '_allowed', return_value=False):
            with self.assertRaises(ActionError) as caught:
                self.pointer.move(1, 1)
        self.assertIn('Accessibility', str(caught.exception))
        self.cg.CGEventPost.assert_not_called()


class SoundOutputTest(unittest.TestCase):
    """CoreAudio itself only exists on a Mac, so its calls are replaced by a few fake devices."""
    DEVICES = {
        10: {'output': True, 'choosable': True, 'tran': 'bltn', 'lnam': 'Speakers', 'uid ': 'BuiltIn'},
        11: {'output': False, 'choosable': False, 'tran': 'bltn', 'lnam': 'Microphone', 'uid ': 'Mic'},
        12: {'output': True, 'choosable': True, 'tran': 'blue', 'lnam': 'AirPods', 'uid ': 'AA-BB'},
        13: {'output': True, 'choosable': False, 'tran': 'virt', 'lnam': 'Meeting App Audio', 'uid ': 'Virtual'},
    }

    def setUp(self):
        from agent.mac import audio
        self.audio = audio
        self.playing = 10
        fakes = {
            '_devices': lambda: list(self.DEVICES),
            '_default': lambda: self.playing,
            '_is_output': lambda d: self.DEVICES[d]['output'] and self.DEVICES[d]['choosable'],
            '_get': lambda d, selector, ctype, scope='glob': ctype(audio._code(self.DEVICES[d]['tran'])),
            '_string': lambda d, selector: self.DEVICES[d][selector],
        }
        for name, fake in fakes.items():
            patcher = mock.patch.object(audio, name, side_effect=fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_lists_outputs_only_with_their_kind_and_the_one_playing(self):
        self.assertEqual(self.audio.outputs()['outputs'], [
            {'name': 'Speakers', 'uid': 'BuiltIn', 'kind': 'speaker', 'current': True},
            {'name': 'AirPods', 'uid': 'AA-BB', 'kind': 'headphones', 'current': False}])

    def test_switches_only_to_an_output_there_now_and_says_when_macos_refuses(self):
        def switch(system, address, qualifier_size, qualifier, size, value):
            self.playing = 12
            return 0
        with mock.patch.object(self.audio, '_frameworks') as frameworks:
            frameworks.return_value[0].AudioObjectSetPropertyData.side_effect = switch
            self.audio.set_output('AA-BB')
            self.assertEqual(self.playing, 12)
            for uid in ('Mic', 'Virtual', 'nope', None):
                with self.assertRaisesRegex(NotFound, 'no longer connected'):
                    self.audio.set_output(uid)
            frameworks.return_value[0].AudioObjectSetPropertyData.side_effect = None
            frameworks.return_value[0].AudioObjectSetPropertyData.return_value = 0  # accepted, yet nothing changed
            with self.assertRaisesRegex(CommandError, 'could not switch'):
                self.audio.set_output('BuiltIn')
