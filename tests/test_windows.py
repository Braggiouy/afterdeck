"""The Windows layer's own logic, which runs anywhere; the calls into Windows itself need a PC to test."""
import base64
import json
import unittest
from unittest import mock

from agent.errors import ActionError, CommandError
from agent.windows import audio, calendar, mail, meetings, music, pointer, script, stats, system


class StatsTest(unittest.TestCase):
    def test_battery_in_the_macs_terms(self):
        self.assertEqual(stats.parse_power_status(0, 1, 64, 7500), {'percent': 64, 'state': 'discharging', 'remaining': '2:05'})
        self.assertEqual(stats.parse_power_status(1, 8, 40, 0xFFFFFFFF), {'percent': 40, 'state': 'charging', 'remaining': None})
        self.assertEqual(stats.parse_power_status(1, 1, 100, 0xFFFFFFFF)['state'], 'charged')
        self.assertIsNone(stats.parse_power_status(1, 128, 255, 0xFFFFFFFF))  # a desktop PC

    def test_each_adapter_counts_once_and_only_ethernet_and_wifi(self):
        rows = [(b'a', 6, 10, 20), (b'a', 6, 10, 20), (b'b', 71, 5, 5), (b'', 24, 99, 99), (b'c', 131, 7, 7)]
        self.assertEqual(stats.sum_interfaces(rows), (15, 25))

    def test_busy_percent(self):
        self.assertEqual(stats.busy_percent(75, 100), 25.0)
        self.assertIsNone(stats.busy_percent(0, 0))


class MusicTest(unittest.TestCase):
    def test_player_names(self):
        self.assertEqual(music.player_name('Spotify.exe'), 'Spotify')
        self.assertEqual(music.player_name('Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic'), 'Media Player')
        self.assertEqual(music.player_name('VLC.exe'), 'VLC')

    def test_a_playing_position_moves_on_from_windows_last_update(self):
        reply = {'app': 'Spotify.exe', 'status': 'Playing', 'title': 'T', 'artist': 'A', 'album': None,
                 'duration': 200, 'position': 10, 'updated': 1000}
        self.assertEqual(music.parse_status(json.dumps(reply), 3500)['position'], 12.5)
        reply['status'] = 'Paused'
        self.assertEqual(music.parse_status(json.dumps(reply), 3500)['position'], 10)
        self.assertEqual(music.parse_status('{"status": "Closed"}', 0)['state'], 'closed')


class ScriptTest(unittest.TestCase):
    def test_text_travels_as_json_and_never_in_the_script(self):
        with mock.patch.object(script, 'run', return_value=' out \n') as run:
            self.assertEqual(script.powershell('Write-Output $argv[0]', '"; Remove-Item C:\\ #'), 'out')
        args, timeout = run.call_args[0]
        source = base64.b64decode(args[-1]).decode('utf-16-le')
        self.assertNotIn('Remove-Item', source)
        self.assertEqual(json.loads(run.call_args[1]['input']), ['"; Remove-Item C:\\ #'])


class MeetingTest(unittest.TestCase):
    def press(self, kind, running):
        calls = []

        def powershell(source, *args):
            calls.append(args)
            return running if source == meetings.FIND else ''

        with mock.patch.object(meetings, 'powershell', side_effect=powershell):
            return meetings.press(kind), calls[-1]

    def test_teams_uses_ctrl_shift(self):
        self.assertEqual(self.press('mic', 'ms-teams'), ('Teams', ('ms-teams', '^+m')))
        self.assertEqual(self.press('camera', 'Zoom'), ('Zoom', ('Zoom', '%v')))

    def test_zoom_has_no_leave_and_nothing_open_is_explained(self):
        for kind, running in (('leave', 'Zoom'), ('mic', '')):
            with self.assertRaises(ActionError):
                self.press(kind, running)


class CalendarTest(unittest.TestCase):
    def test_missing_outlook_is_explained(self):
        with mock.patch.object(calendar, 'powershell', side_effect=CommandError(calendar.NO_OUTLOOK)):
            with self.assertRaisesRegex(ActionError, 'classic Outlook'):
                calendar.events(1)

    def test_events_pass_through(self):
        with mock.patch.object(calendar, 'powershell', return_value='[{"title": "Standup"}]'):
            self.assertEqual(calendar.events(1), [{'title': 'Standup'}])


class SystemTest(unittest.TestCase):
    def test_router_address_format(self):
        self.assertEqual(system.format_mac(bytes([0x12, 0x3, 0xab, 0, 0xff, 1])), '12:03:ab:00:ff:01')

    def test_mac_only_features_are_explained_not_crashed(self):
        for feature in (system.stay_awake, system.dark_mode, system.run_command, system.backup_status, system.screenshot,
                        system.open_file, system.eject, system.resize_photo, system.privacy_pane, stats.volumes,
                        mail.unread, audio.outputs, audio.set_output, pointer.move, pointer.press):
            with self.assertRaisesRegex(ActionError, 'only works on macOS'):
                feature('x', 1)
        self.assertEqual(stats.bluetooth_devices(), [])

    def test_clipboard_text_travels_as_an_argument(self):
        with mock.patch.object(system, 'powershell') as powershell:
            system.set_clipboard_text('Año "x"; exit')
        self.assertEqual(powershell.call_args.args, ('Set-Clipboard -Value $argv[0]', 'Año "x"; exit'))


if __name__ == '__main__':
    unittest.main()
