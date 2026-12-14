"""Spotify and Apple Music through AppleScript."""
import os

from .. import fetch
from ..errors import ActionError, CommandError
from .script import osascript


def _num(text):
    # AppleScript formats reals with the user's locale, e.g. "12,5".
    try:
        return float(text.replace(',', '.'))
    except ValueError:
        return 0.0


# Checks "is running" first so polling never launches a player. The 5th field identifies the artwork:
# Spotify gives a URL, Music gives the track's persistent ID (its artwork is read with MUSIC_ART).
STATUS_SCRIPT = '''
if application "%(app)s" is running then
  tell application "%(app)s"
    try
      set s to (player state as string)
      if s is "stopped" then return "stopped"
      set t to current track
      return s & tab & (name of t) & tab & (artist of t) & tab & (album of t) & tab & %(art)s & tab & (sound volume as string) & tab & ((duration of t) as string) & tab & ((player position) as string)
    on error
      return "stopped"
    end try
  end tell
end if
return "closed"
'''

MAX_ART = 2 * 1024 * 1024  # a cover is far smaller; this only stops a runaway download

PLAYERS = {
    'Spotify': {'art': '(artwork url of t)', 'ms': True},
    'Music': {'art': '(persistent ID of t)', 'ms': False},
}

MUSIC_ART = '''
on run argv
tell application "Music" to set d to raw data of artwork 1 of current track
set f to open for access POSIX file (item 1 of argv) with write permission
set eof f to 0
write d to f
close access f
end run
'''

PLAYER_COMMANDS = {'playpause': 'playpause', 'next': 'next track', 'previous': 'previous track'}

_music = {'player': 'Spotify', 'art': None, 'art_key': None, 'data': None}


def _player_status(player):
    cfg = PLAYERS[player]
    out = osascript(STATUS_SCRIPT % {'app': player, 'art': cfg['art']})
    if out in ('closed', 'stopped'):
        return {'state': out, 'player': player}
    parts = out.split('\t')
    if len(parts) < 8:
        raise CommandError('Unexpected reply from %s' % player)
    state, title, artist, album, art, volume, duration, position = parts[:8]
    return {
        'player': player,
        'state': 'playing' if state == 'playing' else 'paused',
        'title': title,
        'artist': artist,
        'album': album,
        'art': art,
        'volume': int(_num(volume)),
        'duration': _num(duration) / (1000.0 if cfg['ms'] else 1.0),
        'position': _num(position),
    }


def _installed(player):
    return any(os.path.isdir(os.path.join(d, player + '.app')) for d in ('/Applications', '/System/Applications'))


def status():
    """The playing player, else a paused one, else the first one open."""
    rank = {'playing': 0, 'paused': 1, 'stopped': 2, 'closed': 3}
    states = []
    for player in PLAYERS:
        try:
            states.append(_player_status(player) if _installed(player) else {'state': 'closed', 'player': player})
        except CommandError:
            states.append({'state': 'closed', 'player': player})
    best = min(states, key=lambda s: rank[s['state']])
    _music['player'] = best['player']
    _music['art'] = best.get('art')
    return best


def command(name, volume=None, player=None):
    """Play/pause, next or previous, or set the player's volume (0-100) when name is 'volume'."""
    player = player or _music['player']
    if player not in PLAYERS:
        raise ActionError('Unknown player')
    if name == 'volume':
        osascript('tell application "%s" to set sound volume to %d' % (player, volume))
    elif name in PLAYER_COMMANDS:
        osascript('tell application "%s" to %s' % (player, PLAYER_COMMANDS[name]))
    else:
        raise ActionError('Unknown music command')


def art(cache_dir):
    """Artwork of the current track. Spotify's is proxied because the iPad cannot load modern HTTPS."""
    key = (_music['player'], _music['art'])
    if not _music['art']:
        raise ActionError('No artwork')
    if _music['art_key'] != key:
        if _music['player'] == 'Spotify':
            if not _music['art'].startswith('https://'):
                raise ActionError('No artwork')
            data = fetch.get_bytes(_music['art'], MAX_ART + 1, timeout=8)
            if len(data) > MAX_ART:
                raise ActionError('Artwork too large')
        else:
            path = os.path.join(cache_dir, 'music-art')
            osascript(MUSIC_ART, path)
            with open(path, 'rb') as f:
                data = f.read()
        _music.update(art_key=key, data=data)
    return _music['data']
