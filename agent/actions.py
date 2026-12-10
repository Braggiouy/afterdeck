"""Actions on the Mac: music, volume, power, apps, WhatsApp and Shortcuts."""
import os
import re
import signal
import urllib.request

from .macos import CommandError, osascript, run


class ActionError(Exception):
    """The request was invalid (reported to the client as HTTP 400)."""


def clamp_int(value, lo=0, hi=100):
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        raise ActionError('Expected a number')
    return max(lo, min(hi, number))


def _num(text):
    # AppleScript formats reals with the user's locale, e.g. "12,5".
    try:
        return float(text.replace(',', '.'))
    except ValueError:
        return 0.0


# --- Music (Spotify and Apple Music) ---------------------------------------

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

_music = {'player': 'Spotify', 'art': None, 'art_key': None, 'data': None, 'type': None}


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


def music_status():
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


def music_command(command, value=None, player=None):
    player = player or _music['player']
    if player not in PLAYERS:
        raise ActionError('Unknown player')
    if command == 'volume':
        osascript('tell application "%s" to set sound volume to %d' % (player, clamp_int(value)))
    elif command in PLAYER_COMMANDS:
        osascript('tell application "%s" to %s' % (player, PLAYER_COMMANDS[command]))
    else:
        raise ActionError('Unknown music command')


IMAGE_TYPES = {b'\x89PNG': 'image/png', b'\xff\xd8': 'image/jpeg', b'GIF8': 'image/gif', b'\x00\x00\x01\x00': 'image/x-icon'}


def image_type(data):
    for magic, ctype in IMAGE_TYPES.items():
        if data.startswith(magic):
            return ctype
    return None


def music_art(cache_dir):
    """Artwork of the current track. Spotify's is proxied because the iPad cannot load modern HTTPS."""
    key = (_music['player'], _music['art'])
    if not _music['art']:
        raise ActionError('No artwork')
    if _music['art_key'] != key:
        if _music['player'] == 'Spotify':
            if not _music['art'].startswith('https://'):
                raise ActionError('No artwork')
            req = urllib.request.Request(_music['art'], headers={'User-Agent': 'Afterdeck'})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = resp.read()
        else:
            path = os.path.join(cache_dir, 'music-art')
            osascript(MUSIC_ART, path)
            with open(path, 'rb') as f:
                data = f.read()
        _music.update(art_key=key, data=data, type=image_type(data) or 'image/jpeg')
    return _music['data'], _music['type']


# --- Volume and power ------------------------------------------------------

def get_volume():
    out = osascript('set v to get volume settings\n'
                    'return (output volume of v as string) & tab & (output muted of v as string) & tab & (input volume of v as string)')
    level, muted, mic = (out.split('\t') + ['', ''])[:3]
    return {'level': int(level) if level.isdigit() else None, 'muted': muted == 'true',
            'mic': int(mic) if mic.isdigit() else None, 'micMuted': mic == '0'}


_mic = {'level': 75}


def set_mic(muted):
    """Mutes every app's microphone by setting the input volume to 0, and restores the old level after."""
    current = get_volume()['mic']
    if muted:
        if current:
            _mic['level'] = current
        osascript('set volume input volume 0')
    else:
        osascript('set volume input volume %d' % (_mic['level'] or 75))
    return get_volume()


# Meeting apps have no shared API, so we press each one's own shortcuts. Apps are matched by bundle id: the new Teams
# runs as "MSTeams". Shortcuts are (key, with shift), always with ⌘. Zoom and Webex ask to confirm leaving, and Return
# could end the meeting for everyone, so they have no leave key.
TEAMS_KEYS = {'mic': ('m', True), 'camera': ('o', True), 'leave': ('h', True)}
MEETING_APPS = [
    ('com.microsoft.teams2', 'Teams', TEAMS_KEYS),
    ('com.microsoft.teams', 'Teams', TEAMS_KEYS),
    ('us.zoom.xos', 'Zoom', {'mic': ('a', True), 'camera': ('v', True)}),
    ('Cisco-Systems.Spark', 'Webex', {'mic': ('m', True), 'camera': ('v', True)}),
]

APP_KEY = '''
on run argv
  tell application id (item 1 of argv) to activate
  delay 0.3
  if (item 3 of argv) is "shift" then
    tell application "System Events" to keystroke (item 2 of argv) using {command down, shift down}
  else
    tell application "System Events" to keystroke (item 2 of argv) using {command down}
  end if
end run
'''

# Google Meet in a Chromium browser (they share Chrome's AppleScript dictionary). Leaving closes the Meet tab.
MEET_BROWSERS = [('com.google.Chrome', 'Google Chrome'), ('com.brave.Browser', 'Brave Browser'),
                 ('com.microsoft.edgemac', 'Microsoft Edge')]
MEET_URL = re.compile(r'https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}')
MEET_KEYS = {'mic': 'd', 'camera': 'e', 'leave': 'w'}

# The browser name comes from MEET_BROWSERS, never from the iPad. Inside the browser's tell block "tab" means a
# browser tab, so the separator is made outside it.
MEET_TABS = '''
set sep to ASCII character 9
tell application "%s"
  set out to ""
  repeat with w from 1 to count of windows
    repeat with t from 1 to count of tabs of window w
      set out to out & w & sep & t & sep & (URL of tab t of window w) & linefeed
    end repeat
  end repeat
  return out
end tell
'''

MEET_KEY = '''
on run argv
  tell application "%s"
    set w to window ((item 1 of argv) as integer)
    set active tab index of w to ((item 2 of argv) as integer)
    set index of w to 1
    activate
  end tell
  delay 0.3
  tell application "System Events" to keystroke (item 3 of argv) using {command down}
end run
'''


def meeting_key(kind):
    """Press the 'mic', 'camera' or 'leave' shortcut of the open meeting and return its app's name.

    A Google Meet tab wins over the apps, because Teams often runs all day without a meeting."""
    running = osascript('tell application "System Events" to get bundle identifier of every process whose background only is false')
    running = set(b.strip() for b in running.split(','))
    for bundle, browser in MEET_BROWSERS:
        if bundle in running:
            for line in osascript(MEET_TABS % browser).splitlines():
                parts = line.split('\t', 2)
                if len(parts) == 3 and MEET_URL.match(parts[2]):
                    osascript(MEET_KEY % browser, parts[0], parts[1], MEET_KEYS[kind])
                    return 'Google Meet'
    for bundle, name, keys in MEETING_APPS:
        if bundle in running:
            if kind not in keys:
                raise ActionError('Leave the meeting in %s itself: it asks to confirm' % name)
            key, shift = keys[kind]
            osascript(APP_KEY, bundle, key, 'shift' if shift else '')
            return name
    raise ActionError('No Teams, Zoom, Webex or Google Meet meeting is open')


MAX_CLIPBOARD = 8192  # a long link or manifest URL, not a document


def clipboard_text():
    """The Mac's clipboard, so a link copied there can be pasted on the iPad. Read on request only."""
    try:
        text = osascript('get the clipboard as text')
    except CommandError:  # an image or a file, say
        raise ActionError('The Mac\'s clipboard has no text')
    if not text:
        raise ActionError('The Mac\'s clipboard is empty')
    if len(text) > MAX_CLIPBOARD:
        raise ActionError('The Mac\'s clipboard holds too much text to paste')
    return {'text': text}


def set_volume(level=None, muted=None):
    if level is not None:
        osascript('set volume output volume %d' % clamp_int(level))
    if muted is not None:
        osascript('set volume output muted %s' % ('true' if muted else 'false'))
    return get_volume()


def lock_screen():
    # Needs Accessibility permission for the app running the agent (e.g. Terminal).
    osascript('tell application "System Events" to keystroke "q" using {control down, command down}')


def display_sleep():
    run(['pmset', 'displaysleepnow'])


def system_sleep():
    run(['pmset', 'sleepnow'])


# --- Apps and URLs ---------------------------------------------------------

def open_url(url):
    if not isinstance(url, str) or not re.match(r'^https?://\S+$', url):
        raise ActionError('Only http(s) URLs can be opened')
    run(['open', url])


def open_app(name):
    if not isinstance(name, str) or not name.strip():
        raise ActionError('Missing app name')
    if '/' in name or name.strip().startswith('.'):
        raise ActionError('Use the app name, not a path')
    run(['open', '-a', name.strip()])


# --- WhatsApp and Shortcuts ------------------------------------------------

def open_whatsapp(phone=None):
    """Bring WhatsApp forward on the Mac, or open the chat with a phone number (with country code)."""
    if not phone:
        run(['open', '-b', 'net.whatsapp.WhatsApp'])
        return
    digits = re.sub(r'[\s()+.-]', '', str(phone))
    if not re.match(r'^\d{6,15}$', digits):
        raise ActionError('Use the full number with its country code, e.g. +44 7700 900123')
    run(['open', 'whatsapp://send?phone=' + digits])


# A Shortcut can run shell scripts, so only those the owner puts in this folder are offered to the iPad.
SHORTCUTS_FOLDER = 'Afterdeck'
SHORTCUT_LINE = re.compile(r'^(.*) \(([0-9A-F-]{36})\)$', re.I)


def list_shortcuts():
    found = []
    for line in run(['shortcuts', 'list', '--folder-name', SHORTCUTS_FOLDER, '--show-identifiers']).splitlines():
        match = SHORTCUT_LINE.match(line.strip())
        if match:
            found.append({'name': match.group(1), 'id': match.group(2)})
    return sorted(found, key=lambda s: s['name'].lower())


def run_shortcut(shortcut_id):
    shortcut = next((s for s in list_shortcuts() if s['id'] == shortcut_id), None)
    if not shortcut:
        raise ActionError('Only Shortcuts in the "%s" folder can be run' % SHORTCUTS_FOLDER)
    run(['shortcuts', 'run', shortcut['id']], timeout=60)
    return shortcut['name']


APPS_SCRIPT = '''
tell application "System Events"
  set ids to unix id of every process whose background only is false
  set names to name of every process whose background only is false
  set paths to POSIX path of application file of every process whose background only is false
end tell
set out to ""
repeat with i from 1 to count of ids
  set out to out & (item i of ids) & tab & (item i of names) & tab & (item i of paths) & linefeed
end repeat
return out
'''


def list_apps():
    apps = []
    for line in osascript(APPS_SCRIPT).splitlines():
        pid, name, path = (line.split('\t') + ['', ''])[:3]
        if pid.isdigit() and name:
            # The bundle name finds the app's icon; the process name can differ ("Code" for VS Code).
            bundle = os.path.basename(path.rstrip('/'))
            apps.append({'pid': int(pid), 'name': name, 'app': bundle[:-4] if bundle.endswith('.app') else name})
    apps.sort(key=lambda a: a['name'].lower())
    return apps


def force_quit(pid):
    pid = clamp_int(pid, 1, 2 ** 31)
    names = {a['pid']: a['name'] for a in list_apps()}
    # Only foreground apps can be killed, never arbitrary PIDs.
    if pid not in names:
        raise ActionError('That app is not running')
    os.kill(pid, signal.SIGKILL)
    return names[pid]
