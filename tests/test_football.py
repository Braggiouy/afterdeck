"""Football: ESPN's JSON shaped for the iPad, team lookup, logos and goal alerts. No network: _download is mocked."""
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from agent import football
from agent.errors import ActionError


def iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def competitor(side, tid, name, abbr, score=None, winner=False, form=''):
    c = {'id': tid, 'homeAway': side, 'winner': winner, 'form': form,
         'team': {'id': tid, 'displayName': name, 'shortDisplayName': name, 'abbreviation': abbr,
                  'logo': 'https://a.espncdn.com/i/teamlogos/soccer/500/%s.png' % tid}}
    if score is not None:
        c['score'] = score
    return c


def event(eid, start, state, home, away, name='STATUS_SCHEDULED', clock="0'", details=()):
    return {'id': eid, 'date': iso(start), 'competitions': [{
        'id': eid, 'date': iso(start), 'venue': {'fullName': 'Somewhere Park'},
        'status': {'displayClock': clock, 'type': {'name': name, 'state': state, 'shortDetail': 'FT' if state == 'post' else ''}},
        'competitors': [home, away], 'details': list(details)}]}


def goal(team, minute, player, **flags):
    d = {'type': {'text': 'Goal'}, 'clock': {'displayValue': minute}, 'team': {'id': team}, 'scoringPlay': True,
         'athletesInvolved': [{'displayName': player}]}
    d.update(flags)
    return d


TEAMS = {'sports': [{'leagues': [{'teams': [
    {'team': {'id': '86', 'displayName': 'Real Madrid', 'shortDisplayName': 'Real Madrid', 'abbreviation': 'RMA', 'location': 'Real Madrid'}},
    {'team': {'id': '1068', 'displayName': 'Atlético Madrid', 'shortDisplayName': 'Atlético', 'abbreviation': 'ATM', 'location': 'Atlético Madrid'}},
    {'team': {'id': '83', 'displayName': 'Barcelona', 'shortDisplayName': 'Barcelona', 'abbreviation': 'BAR', 'location': 'Barcelona'}},
]}]}]}


class FootballTest(unittest.TestCase):
    def setUp(self):
        football._cache.clear()
        self.now = time.time()
        self.responses = {}
        patcher = mock.patch.object(football, '_download', side_effect=self.download)
        self.download_mock = patcher.start()
        self.addCleanup(patcher.stop)
        self.responses['/teams'] = TEAMS

    def download(self, url):
        for key in sorted(self.responses, key=len, reverse=True):
            if key in url:
                return self.responses[key]
        raise OSError('no fixture for ' + url)

    def board(self, *events):
        self.responses['/scoreboard'] = {'leagues': [{'name': 'Spanish LALIGA', 'logos': [{'href': 'https://a.espncdn.com/l.png'}]}],
                                         'events': list(events)}
        football._cache.clear()

    def test_scoreboard_event_is_shaped_for_the_ipad(self):
        self.board(event('1', self.now - 3000, 'in', competitor('home', '86', 'Real Madrid', 'RMA', '2'),
                         competitor('away', '83', 'Barcelona', 'BAR', '1'), 'STATUS_SECOND_HALF', "67'",
                         [goal('86', "12'", 'Vinícius Júnior'), goal('83', "40'", 'Lewandowski', penaltyKick=True),
                          goal('86', "55'", 'Araujo', ownGoal=True),
                          {'type': {'text': 'Yellow Card'}, 'clock': {'displayValue': "30'"}, 'team': {'id': '83'},
                           'yellowCard': True, 'athletesInvolved': [{'displayName': 'Gavi'}]}]))
        data = football.scores('esp.1')
        m = data['matches'][0]
        self.assertEqual(data['league']['name'], 'Spanish LALIGA')
        self.assertEqual((m['state'], m['clock'], m['home']['score'], m['away']['score']), ('in', "67'", 2, 1))
        self.assertEqual([e['kind'] for e in m['events']], ['goal', 'pen', 'own', 'yellow'])
        self.assertEqual(m['home']['abbr'], 'RMA')
        self.assertEqual(m['venue'], 'Somewhere Park')
        self.assertIn('dates=', self.download_mock.call_args[0][0])

    def test_scores_before_kick_off_are_hidden_and_statuses_get_codes(self):
        self.board(event('1', self.now + 3600, 'pre', competitor('home', '86', 'Real Madrid', 'RMA', '0'),
                         competitor('away', '83', 'Barcelona', 'BAR', '0')),
                   event('2', self.now - 7200, 'post', competitor('home', '1068', 'Atlético Madrid', 'ATM', {'displayValue': '1'}),
                         competitor('away', '83', 'Barcelona', 'BAR', {'displayValue': '1'}), 'STATUS_FINAL_PEN'))
        first, second = sorted(football.scores('esp.1')['matches'], key=lambda m: m['id'])
        self.assertIsNone(first['home']['score'])
        self.assertEqual(first['code'], None)
        self.assertEqual(second['code'], 'PEN')
        self.assertEqual(second['home']['score'], 1)

    def test_scoreboards_are_asked_by_month_and_kept_to_the_window(self):
        # ESPN answers HTTP 400 to date ranges, so each month the window touches is asked for and the rest dropped
        today = datetime(2026, 12, 28, 12)  # six days ahead reaches into January
        at = lambda days: (today + timedelta(days=days)).timestamp()
        self.board(event('1', at(2), 'pre', competitor('home', '86', 'A', 'A'), competitor('away', '83', 'B', 'B')),
                   event('2', at(-5), 'post', competitor('home', '86', 'A', 'A'), competitor('away', '83', 'B', 'B')),
                   event('3', at(20), 'pre', competitor('home', '86', 'A', 'A'), competitor('away', '83', 'B', 'B')))
        with mock.patch.object(football, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = today
            ids = [m['id'] for m in football.scoreboard('esp.1')['matches']]
        self.assertEqual(ids, ['1'])  # once, though both months returned it
        months = sorted(c[0][0].split('dates=')[1].split('&')[0] for c in self.download_mock.call_args_list)
        self.assertEqual(months, ['202612', '202701'])

    def test_live_scoreboards_are_cached_briefly(self):
        self.board(event('1', self.now - 60, 'in', competitor('home', '86', 'A', 'A', '0'), competitor('away', '83', 'B', 'B', '0')))
        football.scoreboard('esp.1')
        downloads = self.download_mock.call_count  # two near a month's end, when the week ahead reaches the next
        football.scoreboard('esp.1')
        self.assertEqual(self.download_mock.call_count, downloads)
        expires = [v[0] for k, v in football._cache._items.items() if '/scoreboard' in k][0]
        self.assertLessEqual(expires - time.time(), football.LIVE_SECONDS + 1)

    def test_a_failed_refresh_keeps_the_last_scores(self):
        self.board(event('1', self.now - 60, 'in', competitor('home', '86', 'A', 'A', '1'), competitor('away', '83', 'B', 'B', '0')))
        football.scoreboard('esp.1')
        for key, (_, value) in list(football._cache._items.items()):
            football._cache._items[key] = (0, value)  # expired
        self.download_mock.side_effect = OSError('offline')
        self.assertEqual(football.scoreboard('esp.1')['matches'][0]['home']['score'], 1)

    def test_the_followed_team_is_named_for_highlighting(self):
        self.board(event('1', self.now + 3600, 'pre', competitor('home', '86', 'Real Madrid', 'RMA'), competitor('away', '83', 'Barcelona', 'BAR')),
                   event('2', self.now + 7200, 'pre', competitor('home', '1068', 'Atlético Madrid', 'ATM'), competitor('away', '5', 'Sevilla', 'SEV')))
        data = football.scores('esp.1', 'barcel')
        self.assertEqual([m['id'] for m in data['matches']], ['1', '2'])
        self.assertEqual(data['follow'], '83')
        self.assertIsNone(football.scores('esp.1', 'Liverpool')['follow'])  # no such team: nothing highlighted
        self.assertIsNone(football.scores('esp.1')['follow'])
        with self.assertRaises(ActionError):
            football.scores('')

    def test_teams_are_found_by_name_without_accents_id_or_abbreviation(self):
        self.assertEqual(football.find_team('esp.1', 'atletico')['id'], '1068')
        self.assertEqual(football.find_team('esp.1', 'RMA')['id'], '86')
        self.assertEqual(football.find_team('esp.1', '83')['name'], 'Barcelona')
        self.assertEqual(football.find_team('esp.1', 'madrid')['id'], '86')  # the shortest name wins
        with self.assertRaises(LookupError):
            football.find_team('esp.1', 'Liverpool')
        with self.assertRaises(ActionError):
            football.find_team('esp.1', '')

    def test_leagues_are_validated(self):
        for good in ('eng.1', 'uefa.champions', 'uefa.europa.conf', 'esp.copa_del_rey'):
            self.assertEqual(football.league_slug(good.upper()), good)
        for bad in ('', 'eng', '../x', 'eng.1/../../x', 'eng.1?x=1', 'a.b.c.d'):
            with self.assertRaises(ActionError):
                football.league_slug(bad)

    def test_table(self):
        def entry(rank, tid, name, points, note=None):
            e = {'team': {'id': tid, 'displayName': name, 'abbreviation': name[:3].upper()},
                 'stats': [{'name': 'rank', 'value': rank}, {'name': 'points', 'value': points}, {'name': 'gamesPlayed', 'value': 15},
                           {'name': 'pointDifferential', 'value': 3}, {'name': 'overall', 'summary': '1-2-3', 'displayValue': '1-2-3'}]}
            if note:
                e['note'] = note
            return e
        self.responses['/standings'] = {'name': 'LALIGA', 'children': [{'name': 'LALIGA', 'standings': {'entries': [
            entry(2, '83', 'Barcelona', 34), entry(1, '86', 'Real Madrid', 36, {'color': '##81D6AC', 'description': 'Champions League'}),
            entry(18, '5', 'Sevilla', 12, {'color': 'red', 'description': 'Relegation'})]}}]}
        rows = football.table('esp.1')['groups'][0]['rows']
        self.assertEqual([r['id'] for r in rows], ['86', '83', '5'])
        self.assertEqual(rows[0]['note'], {'color': '#81D6AC', 'text': 'Champions League'})
        self.assertIsNone(rows[2]['note']['color'])
        self.assertEqual((rows[0]['points'], rows[0]['played'], rows[0]['gd']), (36, 15, 3))

    def test_team_card(self):
        self.board(event('9', self.now + 86400, 'pre', competitor('home', '83', 'Barcelona', 'BAR'), competitor('away', '86', 'Real Madrid', 'RMA')))
        self.responses['/teams/86'] = {'team': {'id': '86', 'displayName': 'Real Madrid', 'abbreviation': 'RMA', 'color': 'ffffff',
                                                'standingSummary': '1st in LALIGA', 'logos': [{'href': 'https://a.espncdn.com/x.png', 'rel': ['full', 'default']}]}}
        past = [event(str(i), self.now - 86400 * (i + 1), 'post',
                      competitor('home', '86', 'Real Madrid', 'RMA', {'displayValue': str(s1)}, winner=s1 > s2),
                      competitor('away', str(100 + i), 'Rival %d' % i, 'R%d' % i, {'displayValue': str(s2)}, winner=s2 > s1), 'STATUS_FULL_TIME')
                for i, (s1, s2) in enumerate([(2, 0), (1, 1), (0, 3), (4, 1), (2, 2), (1, 0)])]
        self.responses['/teams/86/schedule'] = {'events': past}
        self.responses['/standings'] = {'children': [{'standings': {'entries': [
            {'team': {'id': '86'}, 'stats': [{'name': 'rank', 'value': 1}, {'name': 'points', 'value': 40}, {'name': 'gamesPlayed', 'value': 16}]}]}}]}
        card = football.team('esp.1', 'real madrid')
        self.assertEqual(card['position'], {'rank': 1, 'points': 40, 'played': 16})
        self.assertEqual(card['standing'], '1st in LALIGA')
        self.assertEqual(card['color'], '#ffffff')
        self.assertEqual(card['match']['id'], '9')
        self.assertEqual([r['result'] for r in card['recent']], ['W', 'D', 'L', 'W', 'D'])  # newest first, five
        self.assertEqual(card['recent'][2]['goalsAgainst'], 3)

    def test_a_team_card_fetches_its_parts_at_once(self):
        self.board(event('9', self.now + 86400, 'pre', competitor('home', '83', 'Barcelona', 'BAR'), competitor('away', '86', 'Real Madrid', 'RMA')))
        self.responses['/teams/86'] = {'team': {'id': '86', 'displayName': 'Real Madrid'}}
        self.responses['/teams/86/schedule'] = {'events': []}
        self.responses['/standings'] = {'children': []}
        football.teams('esp.1')  # the team list is cached for a day, so time only the card's own parts
        download = self.download

        def slow(url):
            time.sleep(0.3)
            return download(url)

        self.download_mock.side_effect = slow
        started = time.time()
        card = football.team('esp.1', 'Real Madrid')
        self.assertLess(time.time() - started, 0.8)  # four parts one after another would take 1.2 s
        self.assertEqual(card['match']['id'], '9')
        self.assertIsNone(card['position'])  # no table: the card still comes back

    def test_match_detail(self):
        self.board(event('7', self.now - 1800, 'in', competitor('home', '86', 'Real Madrid', 'RMA', '1'),
                         competitor('away', '83', 'Barcelona', 'BAR', '0'), 'STATUS_FIRST_HALF', "31'", [goal('86', "20'", 'Mbappé')]))
        self.responses['/summary'] = {
            'header': {'id': '7', 'competitions': [{'status': {'type': {'state': 'in'}}, 'competitors': []}]},
            'boxscore': {'teams': [
                {'homeAway': 'home', 'statistics': [{'name': 'possessionPct', 'label': 'Possession', 'displayValue': '58'},
                                                    {'name': 'shotsOnTarget', 'label': 'On Target', 'displayValue': '4'},
                                                    {'name': 'goalDifference', 'label': 'GD', 'displayValue': '1'}]},
                {'homeAway': 'away', 'statistics': [{'name': 'possessionPct', 'label': 'Possession', 'displayValue': '42'},
                                                    {'name': 'shotsOnTarget', 'label': 'On Target', 'displayValue': '1'}]}]},
            'keyEvents': [{'type': {'text': 'Goal'}, 'scoringPlay': True, 'clock': {'displayValue': "20'"}, 'team': {'id': '86'},
                           'participants': [{'athlete': {'displayName': 'Kylian Mbappé'}}, {'athlete': {'displayName': 'Bellingham'}}]},
                          {'type': {'text': 'Kickoff'}, 'clock': {'displayValue': "0'"}}],
            'rosters': [{'homeAway': 'home', 'team': {'id': '86'}, 'formation': '4-3-3', 'roster': [
                {'starter': True, 'jersey': '1', 'athlete': {'displayName': 'Thibaut Courtois', 'shortName': 'T. Courtois'}, 'position': {'abbreviation': 'G'}},
                {'starter': False, 'jersey': '13', 'athlete': {'displayName': 'Andriy Lunin'}}]}]}
        detail = football.match_detail('esp.1', '7')
        self.assertEqual(detail['match']['home']['score'], 1)
        self.assertEqual([s['name'] for s in detail['stats']], ['possessionPct', 'shotsOnTarget'])
        self.assertEqual(detail['events'], [{'kind': 'goal', 'minute': "20'", 'team': '86', 'player': 'Kylian Mbappé', 'other': 'Bellingham'}])
        self.assertEqual(detail['lineups'][0]['formation'], '4-3-3')
        self.assertEqual(detail['lineups'][0]['starters'][0]['name'], 'T. Courtois')
        self.assertEqual(len(detail['lineups'][0]['bench']), 1)
        with self.assertRaises(ActionError):
            football.match_detail('esp.1', '7&x=1')

    def test_only_espn_logos_are_fetched_and_they_are_resized_and_cached(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for bad in ('http://a.espncdn.com/i/x.png', 'https://evil.com/i/x.png', 'https://a.espncdn.com.evil.com/x.png', 'file:///etc/passwd'):
            with self.assertRaises(ActionError):
                football.logo(tmp.name, bad)
        with mock.patch.object(football.fetch, 'get_bytes', return_value=b'\x89PNG...') as get_bytes:
            self.assertEqual(football.logo(tmp.name, 'https://a.espncdn.com/i/teamlogos/soccer/500/86.png'), b'\x89PNG...')
            self.assertEqual(football.logo(tmp.name, 'https://a.espncdn.com/i/teamlogos/soccer/500/86.png'), b'\x89PNG...')
        self.assertEqual(get_bytes.call_count, 1)
        self.assertIn('/combiner/i?img=%2Fi%2Fteamlogos', get_bytes.call_args[0][0])
        self.assertIs(get_bytes.call_args[1]['via'], football.fetch.PUBLIC)  # public addresses only, like site icons

    def test_goal_alerts_for_followed_teams(self):
        layout = {'pages': [{'widgets': [
            {'type': 'football', 'settings': {'league': 'esp.1', 'team': 'Barcelona', 'alerts': True}},
            {'type': 'football', 'settings': {'league': 'esp.1', 'team': 'Atlético', 'alerts': False}}]}]}
        sent = []

        def notify(title, body):
            sent.append((football.fill(*title), football.fill(*body)))

        watcher = football.Watcher()

        def state(st, hs, as_, details=()):
            self.board(event('1', self.now - 60, st, competitor('home', '86', 'Real Madrid', 'RMA', str(hs)),
                             competitor('away', '83', 'Barcelona', 'BAR', str(as_)),
                             'STATUS_FULL_TIME' if st == 'post' else 'STATUS_SCHEDULED', "1'", details),
                       event('2', self.now - 60, 'in', competitor('home', '1068', 'Atlético Madrid', 'ATM', '0'),
                             competitor('away', '5', 'Sevilla', 'SEV', '0')))
            watcher.next_check.clear()
            watcher.check(layout, notify)

        state('pre', 0, 0)  # first look: recorded, nothing sent
        self.assertEqual(sent, [])
        state('in', 0, 0)
        state('in', 0, 1, [goal('83', "12'", 'Lamine Yamal')])
        state('in', 1, 1, [goal('83', "12'", 'Lamine Yamal'), goal('86', "50'", 'Vinícius Júnior')])
        state('post', 1, 1)
        self.assertEqual(sent, [
            ('Real Madrid – Barcelona', 'Kick-off'),
            ('Goal for Barcelona!', "Real Madrid 0–1 Barcelona · 12' Lamine Yamal"),
            ('Goal for Real Madrid!', "Real Madrid 1–1 Barcelona · 50' Vinícius Júnior"),
            ('Full time', 'Real Madrid 1–1 Barcelona')])

    def test_watcher_waits_longer_when_nothing_is_on(self):
        now = time.time()
        self.assertEqual(football.Watcher._wait([{'state': 'in', 'start': now}], now), football.LIVE_SECONDS)
        self.assertEqual(football.Watcher._wait([{'state': 'pre', 'start': now + 3 * 3600}], now), 600)
        self.assertEqual(football.Watcher._wait([], now), 1800)


if __name__ == '__main__':
    unittest.main()
