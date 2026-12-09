import json
import time
import unittest
from unittest import mock

from agent import actions, events, icons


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

    def test_image_sniffing(self):
        self.assertEqual(actions.image_type(b'\x89PNG\r\n'), 'image/png')
        self.assertEqual(actions.image_type(b'\x00\x00\x01\x00'), 'image/x-icon')
        self.assertIsNone(actions.image_type(b'<html>'))


class EventsTest(unittest.TestCase):
    def test_ended_events_are_dropped_and_times_are_local(self):
        now = time.time()
        raw = [
            {'title': 'Done', 'start': now - 7200, 'end': now - 3600, 'allDay': False},
            {'title': 'Soon', 'start': now + 3600, 'end': now + 5400, 'allDay': False},
        ]
        events._cache.clear()
        with mock.patch.object(events, 'run', return_value=json.dumps(raw)):
            data = events.get_events(1)
        self.assertEqual([e['title'] for e in data['events']], ['Soon'])
        self.assertRegex(data['events'][0]['from'], r'^\d\d:\d\d$')


if __name__ == '__main__':
    unittest.main()
