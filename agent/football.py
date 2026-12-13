"""Football from ESPN's public site API: live scores, fixtures, tables, teams and match details, with no key.

The API is the one espn.com's own pages use. It is undocumented, so every field is read defensively: a missing one
leaves a blank on the iPad rather than an error.
"""
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .errors import ActionError

SITE = 'https://site.api.espn.com/apis/site/v2/sports/soccer/'
STANDINGS = 'https://site.api.espn.com/apis/v2/sports/soccer/'
LOGO_HOST = 'a.espncdn.com'
LOGO_SIZE = 80  # px: plenty for a 40 pt logo on a Retina iPad, and light on old ones
MAX_LOGO = 512 * 1024
LEAGUE = re.compile(r'^[a-z]{2,5}(\.[a-z0-9_]{1,24}){1,2}$')  # eng.1, uefa.champions, uefa.europa.conf
EVENT_ID = re.compile(r'^\d{1,12}$')
MAX_LEAGUES = 5
DAYS_BACK = 1
DAYS_AHEAD = 6

# Matches the iPad and the goal alerts poll often, so the slow parts are cached on the Mac.
LIVE_SECONDS = 30
IDLE_SECONDS = 180
TABLE_SECONDS = 600
TEAM_SECONDS = 300
TEAMS_SECONDS = 24 * 3600

# Short codes for statuses the iPad names in its own language.
STATUS_CODES = {
    'STATUS_HALFTIME': 'HT', 'STATUS_FULL_TIME': 'FT', 'STATUS_FINAL': 'FT', 'STATUS_FINAL_AET': 'AET',
    'STATUS_FINAL_PEN': 'PEN', 'STATUS_SHOOTOUT': 'PEN', 'STATUS_END_OF_EXTRATIME': 'AET',
    'STATUS_POSTPONED': 'POSTPONED', 'STATUS_CANCELED': 'CANCELED', 'STATUS_SUSPENDED': 'SUSPENDED',
    'STATUS_ABANDONED': 'ABANDONED', 'STATUS_DELAYED': 'DELAYED',
}
# Team match statistics, in the order shown, when the summary has them.
MATCH_STATS = ['possessionPct', 'totalShots', 'shotsOnTarget', 'wonCorners', 'foulsCommitted', 'offsides',
               'yellowCards', 'redCards', 'saves']

_cache = {}
_lock = threading.Lock()


# --- Fetching ---------------------------------------------------------------

def _download(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Macintosh) Afterdeck', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)


def _get(url, ttl):
    """JSON from ESPN, cached for ttl seconds (or ttl(data)). A failed refresh falls back to the last copy."""
    now = time.time()
    with _lock:
        hit = _cache.get(url)
    if hit and hit[0] > now:
        return hit[1]
    try:
        data = _download(url)
    except (OSError, ValueError):
        if hit:
            return hit[1]
        raise
    seconds = ttl(data) if callable(ttl) else ttl
    with _lock:
        _cache[url] = (now + seconds, data)
        if len(_cache) > 200:  # many leagues and matches over weeks: drop what has expired
            for key in [k for k, v in _cache.items() if v[0] < now]:
                del _cache[key]
    return data


def league_slug(value):
    slug = str(value or '').strip().lower()
    if not LEAGUE.match(slug):
        raise ActionError('Unknown league: %s' % (value or ''))
    return slug


# --- Shaping ESPN's data ----------------------------------------------------

def _epoch(text):
    """ESPN's '2026-12-12T15:00Z' as seconds."""
    if not text:
        return None
    try:
        text = text.replace('Z', '+00:00')
        if len(text) == 22:  # no seconds: '2026-12-12T15:00+00:00'
            text = text[:16] + ':00' + text[16:]
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def _logo(team):
    if not isinstance(team, dict):
        return None
    if team.get('logo'):
        return team['logo']
    logos = team.get('logos') or []
    for logo in logos:
        if 'default' in (logo.get('rel') or []):
            return logo.get('href')
    return logos[0].get('href') if logos else None


def _score(value):
    if isinstance(value, dict):
        value = value.get('displayValue', value.get('value'))
    if value in (None, ''):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _side(competitor):
    team = competitor.get('team') or {}
    return {
        'id': str(team.get('id') or competitor.get('id') or ''),
        'name': team.get('shortDisplayName') or team.get('displayName') or team.get('name') or '',
        'fullName': team.get('displayName') or team.get('name') or '',
        'abbr': team.get('abbreviation') or '',
        'logo': _logo(team),
        'score': _score(competitor.get('score')),
        'shootout': _score(competitor.get('shootoutScore')),
        'winner': bool(competitor.get('winner')),
        'form': competitor.get('form') or '',
    }


def _detail(d):
    """A goal or card from a scoreboard's competitions[0].details."""
    kind = 'other'
    if d.get('scoringPlay'):
        kind = 'own' if d.get('ownGoal') else 'pen' if d.get('penaltyKick') else 'goal'
    elif d.get('redCard'):
        kind = 'red'
    elif d.get('yellowCard'):
        kind = 'yellow'
    if d.get('shootout'):
        return None
    athletes = d.get('athletesInvolved') or []
    return {
        'kind': kind,
        'minute': ((d.get('clock') or {}).get('displayValue')) or '',
        'team': str((d.get('team') or {}).get('id') or ''),
        'player': athletes[0].get('displayName', '') if athletes else '',
    }


def match(event, league):
    """One match in the shape the iPad uses, from a scoreboard event or a summary header."""
    comps = event.get('competitions') or [{}]
    comp = comps[0]
    status = comp.get('status') or event.get('status') or {}
    kind = status.get('type') or {}
    state = kind.get('state') or 'pre'
    sides = {}
    for competitor in comp.get('competitors') or []:
        side = _side(competitor)
        if state == 'pre':
            side['score'] = None
        sides[competitor.get('homeAway') or ('home' if not sides else 'away')] = side
    start = _epoch(comp.get('date') or event.get('date'))
    local = datetime.fromtimestamp(start) if start else None
    venue = (comp.get('venue') or event.get('venue') or {}).get('fullName') or ''
    details = [x for x in (_detail(d) for d in comp.get('details') or []) if x and x['kind'] != 'other']
    return {
        'id': str(event.get('id') or comp.get('id') or ''),
        'league': league,
        'start': start,
        # The Mac's wall clock: the iPad's own clock and time zone may be off.
        'day': local.strftime('%Y-%m-%d') if local else '',
        'time': local.strftime('%H:%M') if local else '',
        'state': state,  # pre | in | post
        'code': STATUS_CODES.get(kind.get('name')),
        'clock': status.get('displayClock') if state == 'in' else '',
        'detail': kind.get('shortDetail') or kind.get('detail') or '',
        'home': sides.get('home'),
        'away': sides.get('away'),
        'venue': venue,
        'events': details,
    }


def _involves(m, team_id):
    return bool(team_id) and any((m.get(side) or {}).get('id') == team_id for side in ('home', 'away'))


# --- Scores -----------------------------------------------------------------

def _scoreboard_ttl(data):
    """Short while a match is on or about to start, long otherwise."""
    soon = time.time() + 15 * 60
    for event in data.get('events') or []:
        comp = (event.get('competitions') or [{}])[0]
        status = (comp.get('status') or event.get('status') or {}).get('type') or {}
        start = _epoch(comp.get('date') or event.get('date'))
        if status.get('state') == 'in' or (status.get('state') == 'pre' and start and start <= soon):
            return LIVE_SECONDS
    return IDLE_SECONDS


def scoreboard(league):
    """This league's matches from yesterday to a week ahead, plus its name and logo."""
    league = league_slug(league)
    today = datetime.now().date()
    span = '%s-%s' % ((today - timedelta(days=DAYS_BACK)).strftime('%Y%m%d'),
                      (today + timedelta(days=DAYS_AHEAD)).strftime('%Y%m%d'))
    data = _get('%s%s/scoreboard?dates=%s&limit=200' % (SITE, league, span), _scoreboard_ttl)
    info = (data.get('leagues') or [{}])[0]
    return {
        'league': {'slug': league, 'name': info.get('name') or info.get('abbreviation') or league, 'logo': _logo(info)},
        'matches': [match(e, league) for e in data.get('events') or []],
    }


def _follow(league, team):
    """The followed team's id, to highlight it; a name that matches no team just highlights nothing."""
    if not team:
        return None
    try:
        return find_team(league, team)['id']
    except (LookupError, ActionError):
        return None


def scores(leagues, team=None):
    """Matches in up to five leagues (comma-separated slugs), with the followed team's id to highlight."""
    slugs = []
    for slug in str(leagues or '').split(','):
        slug = league_slug(slug)
        if slug not in slugs:
            slugs.append(slug)
    out = {'leagues': [], 'matches': []}
    for slug in slugs[:MAX_LEAGUES]:
        board = scoreboard(slug)
        out['leagues'].append(board['league'])
        out['matches'].extend(board['matches'])
    out['matches'].sort(key=lambda m: (m['start'] or 0, m['league']))
    out.update(follow=_follow(slugs[0], team), now=time.time(), today=datetime.now().strftime('%Y-%m-%d'))
    return out


# --- Tables -----------------------------------------------------------------

def _stats(entry):
    values = {}
    for s in entry.get('stats') or []:
        if s.get('name') and 'value' in s:
            values[s['name']] = s['value']
    return values


def _color(note):
    color = '#' + str(note.get('color') or '').lstrip('#')  # ESPN sometimes sends '##B5E7CE'
    return color if re.match(r'^#[0-9A-Fa-f]{6}$', color) else None


def _group(node):
    standings = node.get('standings') or {}
    rows = []
    for entry in standings.get('entries') or []:
        team = entry.get('team') or {}
        s = _stats(entry)
        note = entry.get('note') or {}
        rows.append({
            'rank': int(s.get('rank') or 0),
            'id': str(team.get('id') or ''),
            'name': team.get('shortDisplayName') or team.get('displayName') or '',
            'abbr': team.get('abbreviation') or '',
            'logo': _logo(team),
            'played': int(s.get('gamesPlayed') or 0),
            'won': int(s.get('wins') or 0),
            'drawn': int(s.get('ties') or 0),
            'lost': int(s.get('losses') or 0),
            'gd': int(s.get('pointDifferential') or 0),
            'points': int(s.get('points') or 0),
            'note': {'color': _color(note), 'text': note.get('description') or ''} if note else None,
        })
    rows.sort(key=lambda r: (r['rank'] or 999, -r['points']))
    return {'name': node.get('name') or standings.get('name') or '', 'rows': rows}


def table(league, team=None):
    league = league_slug(league)
    data = _get('%s%s/standings' % (STANDINGS, league), TABLE_SECONDS)
    nodes = data.get('children') or ([data] if data.get('standings') else [])
    groups = [g for g in (_group(n) for n in nodes) if g['rows']]
    if not groups:
        raise LookupError('This competition has no table right now')
    return {'league': league, 'name': data.get('name') or league, 'groups': groups, 'follow': _follow(league, team)}


# --- Teams ------------------------------------------------------------------

def _plain(text):
    """Lower case without accents, so 'atletico' finds 'Atlético Madrid'."""
    text = unicodedata.normalize('NFKD', str(text or ''))
    return ''.join(c for c in text if not unicodedata.combining(c)).lower().strip()


def teams(league):
    league = league_slug(league)
    data = _get('%s%s/teams' % (SITE, league), TEAMS_SECONDS)
    found = []
    for sport in data.get('sports') or []:
        for lg in sport.get('leagues') or []:
            for item in lg.get('teams') or []:
                team = item.get('team') or item
                found.append({'id': str(team.get('id') or ''), 'name': team.get('displayName') or '',
                              'short': team.get('shortDisplayName') or '', 'abbr': team.get('abbreviation') or '',
                              'location': team.get('location') or '', 'nickname': team.get('nickname') or '',
                              'logo': _logo(team)})
    return found


def find_team(league, query):
    """A team in a league by ESPN id, abbreviation or name; part of the name is enough when it is unambiguous."""
    query = str(query or '').strip()
    if not query:
        raise ActionError('Choose a team')
    candidates = teams(league)
    if query.isdigit():
        for t in candidates:
            if t['id'] == query:
                return t
    wanted = _plain(query)

    def names(t):
        return [_plain(t[k]) for k in ('name', 'short', 'abbr', 'location', 'nickname') if t[k]]

    for test in (lambda n: n == wanted, lambda n: n.startswith(wanted), lambda n: wanted in n):
        hits = [t for t in candidates if any(test(n) for n in names(t))]
        if hits:
            return min(hits, key=lambda t: len(t['name']))  # 'Real Madrid' over 'Real Madrid Castilla'
    raise LookupError('No team called "%s" in this league' % query)


def _result(event, team_id):
    """A finished match from a team's schedule, from that team's side."""
    m = match(event, '')
    if m['state'] != 'post' or not m['home'] or not m['away']:
        return None
    home = m['home']['id'] == team_id
    us, them = (m['home'], m['away']) if home else (m['away'], m['home'])
    if us['score'] is None or them['score'] is None:
        return None
    if us['score'] == them['score'] and us['shootout'] is None:
        outcome = 'D'
    else:
        outcome = 'W' if us['winner'] or (us['score'] > them['score']) else 'L'
    return {'id': m['id'], 'day': m['day'], 'home': home, 'opponent': them['name'], 'opponentLogo': them['logo'],
            'goalsFor': us['score'], 'goalsAgainst': them['score'], 'result': outcome}


def team(league, query):
    """A team's card: name, place in the league, the match on now or next, and its latest results."""
    league = league_slug(league)
    found = find_team(league, query)
    tid = found['id']
    info = _get('%s%s/teams/%s' % (SITE, league, tid), TEAM_SECONDS).get('team') or {}
    current = None
    # The scoreboard has the live minute and the goals, so it wins over the team page's nextEvent.
    upcoming = [m for m in scoreboard(league)['matches'] if _involves(m, tid) and m['state'] != 'post']
    if upcoming:
        current = upcoming[0]
    else:
        for event in info.get('nextEvent') or []:
            m = match(event, league)
            if m['state'] != 'post':
                current = m
                break
    position = None
    try:  # the place in the table, which the iPad words in its own language
        for group in table(league)['groups']:
            for row in group['rows']:
                if row['id'] == tid:
                    position = {'rank': row['rank'], 'points': row['points'], 'played': row['played']}
    except (LookupError, OSError, ValueError):
        pass  # a cup without a table: the standing text from ESPN is still there
    recent = []
    try:
        schedule = _get('%s%s/teams/%s/schedule' % (SITE, league, tid), TEAM_SECONDS)
        results = [r for r in (_result(e, tid) for e in schedule.get('events') or []) if r]
        results.sort(key=lambda r: r['day'])
        recent = results[-5:][::-1]
    except (OSError, ValueError):
        pass  # the card still works without its form guide
    return {
        'league': league,
        'id': tid,
        'name': info.get('displayName') or found['name'],
        'abbr': info.get('abbreviation') or found['abbr'],
        'logo': _logo(info) or found['logo'],
        'color': '#' + info['color'] if re.match(r'^[0-9A-Fa-f]{6}$', str(info.get('color') or '')) else None,
        'standing': info.get('standingSummary') or '',
        'position': position,
        'match': current,
        'recent': recent,
        'now': time.time(),
        'today': datetime.now().strftime('%Y-%m-%d'),
    }


# --- One match --------------------------------------------------------------

def _key_event(item):
    kind_text = _plain(((item.get('type') or {}).get('text')) or '')
    if item.get('scoringPlay'):
        kind = 'own' if 'own' in kind_text else 'pen' if 'penalty' in kind_text else 'goal'
    elif 'red' in kind_text:
        kind = 'red'
    elif 'yellow' in kind_text:
        kind = 'yellow'
    elif 'substitution' in kind_text:
        kind = 'sub'
    else:
        return None
    if 'shootout' in kind_text:
        return None
    people = [((p.get('athlete') or {}).get('displayName')) or '' for p in item.get('participants') or []]
    return {'kind': kind, 'minute': ((item.get('clock') or {}).get('displayValue')) or '',
            'team': str((item.get('team') or {}).get('id') or ''), 'player': people[0] if people else '',
            'other': people[1] if len(people) > 1 else ''}


def _lineup(roster):
    def person(p):
        athlete = p.get('athlete') or {}
        return {'name': athlete.get('shortName') or athlete.get('displayName') or '', 'number': p.get('jersey') or '',
                'position': (p.get('position') or {}).get('abbreviation') or ''}
    players = roster.get('roster') or []
    return {'team': str((roster.get('team') or {}).get('id') or ''), 'formation': roster.get('formation') or '',
            'starters': [person(p) for p in players if p.get('starter')],
            'bench': [person(p) for p in players if not p.get('starter')]}


def match_detail(league, event_id):
    league = league_slug(league)
    if not EVENT_ID.match(str(event_id or '')):
        raise ActionError('Invalid match')

    def ttl(data):
        state = ((((data.get('header') or {}).get('competitions') or [{}])[0].get('status') or {}).get('type') or {}).get('state')
        return LIVE_SECONDS if state == 'in' else IDLE_SECONDS

    data = _get('%s%s/summary?event=%s' % (SITE, league, event_id), ttl)
    header = data.get('header') or {}
    m = match(header, league) if header.get('competitions') else None
    # The summary's header can lack the score; the scoreboard has it, and the goals.
    for listed in scoreboard(league)['matches']:
        if listed['id'] == str(event_id):
            m = listed
            break
    if m is None:
        raise LookupError('Match not found')

    stats = []
    sides = {}
    for t in (data.get('boxscore') or {}).get('teams') or []:
        values = {}
        for s in t.get('statistics') or []:
            if s.get('name'):
                values[s['name']] = (s.get('displayValue'), s.get('label') or s['name'])
        sides[t.get('homeAway')] = values
    home, away = sides.get('home', {}), sides.get('away', {})
    for name in MATCH_STATS:
        if name in home and name in away:
            stats.append({'name': name, 'label': home[name][1], 'home': home[name][0], 'away': away[name][0]})

    events = [e for e in (_key_event(k) for k in data.get('keyEvents') or []) if e]
    lineups = [_lineup(r) for r in data.get('rosters') or [] if r.get('roster')]
    return {'match': m, 'stats': stats, 'events': events or m['events'], 'lineups': lineups,
            'now': time.time(), 'today': datetime.now().strftime('%Y-%m-%d')}


# --- Logos ------------------------------------------------------------------

def logo(base_dir, url):
    """A club or league logo from ESPN's image server, small, and cached on the Mac. Only that server is used."""
    parts = urllib.parse.urlparse(str(url or ''))
    if parts.scheme != 'https' or parts.hostname != LOGO_HOST or not parts.path.startswith('/'):
        raise ActionError('Only ESPN logos can be fetched')
    path = parts.path if parts.path.startswith('/i/') else None
    if path:  # ESPN's resizer: an 80 px PNG instead of a 500 px one
        url = 'https://%s/combiner/i?%s' % (LOGO_HOST, urllib.parse.urlencode(
            {'img': path, 'w': LOGO_SIZE, 'h': LOGO_SIZE, 'scale': 'crop', 'cquality': 80, 'location': 'origin'}))
    folder = os.path.join(base_dir, 'football-logos')
    cached = os.path.join(folder, hashlib.sha1(url.encode()).hexdigest() + '.img')
    try:
        with open(cached, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        pass
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Macintosh) Afterdeck'})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = resp.read(MAX_LOGO + 1)
    if len(data) > MAX_LOGO:
        raise ActionError('Logo too large')
    os.makedirs(folder, exist_ok=True)
    with open(cached, 'wb') as f:
        f.write(data)
    return data


# --- Goal alerts ------------------------------------------------------------

def followed(layout):
    """(league, team) for every Football widget in the layout that has a team and goal alerts on."""
    seen = []
    for page in (layout or {}).get('pages') or []:
        for w in page.get('widgets') or []:
            s = w.get('settings') or {}
            if w.get('type') == 'football' and s.get('team') and s.get('alerts', True):
                pair = (s.get('league') or 'eng.1', str(s['team']).strip())
                if pair not in seen:
                    seen.append(pair)
    return seen


class Watcher:
    """Turns score changes of followed teams into notifications: kick-off, goals and full time.

    The first look at a match only records it, so starting the agent mid-match doesn't replay its goals."""

    def __init__(self):
        self.known = {}  # match id -> (state, home goals, away goals)
        self.next_check = {}  # league -> time

    def check(self, layout, notify):
        now = time.time()
        by_league = {}
        for league, query in followed(layout):
            try:
                by_league.setdefault(league_slug(league), set()).add(find_team(league, query)['id'])
            except (ActionError, LookupError, OSError, ValueError):
                continue
        for league, ids in by_league.items():
            if self.next_check.get(league, 0) > now:
                continue
            try:
                board = scoreboard(league)
            except (OSError, ValueError):
                self.next_check[league] = now + 60
                continue
            mine = [m for m in board['matches'] if any(_involves(m, i) for i in ids)]
            for m in mine:
                self._compare(m, ids, notify)
            self.next_check[league] = now + self._wait(mine, now)

    @staticmethod
    def _wait(matches, now):
        if any(m['state'] == 'in' or (m['state'] == 'pre' and m['start'] and m['start'] - now < 20 * 60) for m in matches):
            return LIVE_SECONDS
        if any(m['state'] == 'pre' and m['start'] and m['start'] - now < 6 * 3600 for m in matches):
            return 10 * 60
        return 30 * 60

    def _compare(self, m, ids, notify):
        if not m['home'] or not m['away']:
            return
        hs, as_ = m['home']['score'] or 0, m['away']['score'] or 0
        now = (m['state'], hs, as_)
        before = self.known.get(m['id'])
        self.known[m['id']] = now
        if before is None:
            return
        line = {'home': m['home']['name'], 'away': m['away']['name'], 'homeGoals': hs, 'awayGoals': as_}
        score = ['{home} {homeGoals}–{awayGoals} {away}', line]
        if before[0] == 'pre' and now[0] == 'in':
            notify(['{home} – {away}', line], ['Kick-off', {}])
        for side, goals, was in (('home', hs, before[1]), ('away', as_, before[2])):
            if goals > was and now[0] != 'pre':
                scorer = [e for e in m['events'] if e['team'] == m[side]['id'] and e['kind'] in ('goal', 'pen', 'own')]
                who = scorer[-1] if scorer else None
                title = ['Goal for {team}!', {'team': m[side]['name']}]
                body = ['{score} · {minute} {player}', dict(line, score=fill(*score), minute=who['minute'] if who else '',
                                                                  player=who['player'] if who else '')] if who else score
                notify(title, body)
        if now[0] == 'post' and before[0] != 'post':
            notify(['Full time', {}], score)
        # Finished matches are not seen again after a few days; forget them.
        if len(self.known) > 300:
            self.known = dict(list(self.known.items())[-100:])


def fill(text, values):
    for key, value in values.items():
        text = text.replace('{%s}' % key, str(value))
    return text
