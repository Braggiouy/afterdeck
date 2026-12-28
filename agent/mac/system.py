"""The Mac itself: sound, clipboard, power, drives, Time Machine, the screen, photos, opening links and apps, its network and name, privacy settings, and starting at login."""
import json
import os
import platform
import plistlib
import re
import signal
import subprocess
import sys
import tempfile
from datetime import timezone

from ..errors import CommandError
from ..process import run
from .script import jxa, osascript

# --- Sound -----------------------------------------------------------------

def get_volume():
    out = osascript('set v to get volume settings\n'
                    'return (output volume of v as string) & tab & (output muted of v as string) & tab & (input volume of v as string)')
    level, muted, mic = (out.split('\t') + ['', ''])[:3]
    return {'level': int(level) if level.isdigit() else None, 'muted': muted == 'true',
            'mic': int(mic) if mic.isdigit() else None, 'micMuted': mic == '0'}


def set_volume(level=None, muted=None):
    if level is not None:
        osascript('set volume output volume %d' % level)
    if muted is not None:
        osascript('set volume output muted %s' % ('true' if muted else 'false'))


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


def clipboard_text():
    """The clipboard as text; CommandError when it holds no text (an image or a file, say)."""
    return osascript('get the clipboard as text')


def set_clipboard_text(text):
    # Not pbcopy: run without a UTF-8 locale (as a login item), it garbles accented text.
    osascript('on run argv\nset the clipboard to (item 1 of argv)\nend run', text)


# --- Power -----------------------------------------------------------------

def lock_screen():
    # Needs Accessibility permission for the app running the agent (e.g. Terminal).
    osascript('tell application "System Events" to keystroke "q" using {control down, command down}')


def display_sleep():
    run(['pmset', 'displaysleepnow'])


def system_sleep():
    run(['pmset', 'sleepnow'])


def stay_awake(seconds=None):
    """A process that keeps the Mac from idle sleep for seconds (None: until stopped), and ends with the agent."""
    args = ['caffeinate', '-i', '-w', str(os.getpid())] + (['-t', str(seconds)] if seconds else [])
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_command(command, timeout):
    """(exit code, output) of a command from config.json, run by the login shell so it finds what Terminal finds. On a
    timeout, it and everything it started are stopped, and subprocess.TimeoutExpired is raised."""
    proc = subprocess.Popen(['/bin/zsh', '-lc', command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors='replace', start_new_session=True)
    try:
        output = proc.communicate(timeout=timeout)[0]
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise
    return proc.returncode, output


def parse_network_quality(text):
    """Download and upload (bits/s), responsiveness (round trips per minute under load) and idle latency (ms) from
    `networkQuality -c`."""
    data = json.loads(text)
    if 'dl_throughput' not in data:
        raise CommandError(data.get('error_description') or 'The speed test gave no result')

    def number(key):
        value = data.get(key)
        return round(value) if isinstance(value, (int, float)) else None

    return {'download': number('dl_throughput'), 'upload': number('ul_throughput'),
            'responsiveness': number('responsiveness'), 'latency': number('base_rtt')}


def speed_test():
    """Apple's own network quality test (macOS 12+): about 20 seconds against Apple's servers."""
    return parse_network_quality(run(['networkQuality', '-c'], timeout=60))


# --- Appearance ------------------------------------------------------------

def dark_mode():
    return osascript('tell application "System Events" to tell appearance preferences to get dark mode') == 'true'


def set_dark_mode(on):
    osascript('tell application "System Events" to tell appearance preferences to set dark mode to %s' % ('true' if on else 'false'))


# --- Drives ----------------------------------------------------------------

def eject(path):
    """Ejects a disk so it can be unplugged. A network share isn't a disk of its own, so it is unmounted instead."""
    try:
        run(['diskutil', 'eject', path], timeout=30)
    except CommandError:
        run(['diskutil', 'unmount', path], timeout=30)


# --- Time Machine ----------------------------------------------------------

TIME_MACHINE_PREFS = '/Library/Preferences/com.apple.TimeMachine.plist'


def parse_backup(status, prefs):
    """{'configured', 'running', 'percent' (while it runs, when known), 'last' (timestamp of the newest backup, or
    None)} from `tmutil status -X` and Time Machine's preferences."""
    destinations = prefs.get('Destinations') or []
    dates = [d for dest in destinations for d in dest.get('SnapshotDates') or []]
    running = bool(status.get('Running'))
    percent = status.get('Percent')
    known = running and isinstance(percent, (int, float)) and percent >= 0
    return {'configured': bool(destinations), 'running': running, 'percent': round(percent * 100) if known else None,
            # plistlib gives dates as UTC without a zone
            'last': max(dates).replace(tzinfo=timezone.utc).timestamp() if dates else None}


def backup_status():
    status = plistlib.loads(run(['tmutil', 'status', '-X']).encode())
    try:
        with open(TIME_MACHINE_PREFS, 'rb') as f:
            prefs = plistlib.load(f)
    except (OSError, plistlib.InvalidFileException):
        prefs = {}
    return parse_backup(status, prefs)


def start_backup():
    run(['tmutil', 'startbackup'])


# --- Screen ----------------------------------------------------------------

def screenshot(width=1280):
    """The main display as a JPEG at most width pixels across. Needs Screen Recording permission for the app running the
    agent (e.g. Terminal)."""
    fd, path = tempfile.mkstemp(suffix='.jpg')
    os.close(fd)
    try:
        run(['screencapture', '-x', '-m', '-t', 'jpg', path])
        run(['sips', '-Z', str(width), '-s', 'formatOptions', '60', path])
        with open(path, 'rb') as f:
            return f.read()
    finally:
        os.remove(path)


# --- Photos ----------------------------------------------------------------

# ImageIO rather than sips: it also turns the photo upright as the camera recorded it, which Safari 9 ignores on backgrounds.
PHOTO_SCRIPT = '''ObjC.import('ImageIO');
function run(argv) {
  var source = $.CGImageSourceCreateWithURL($.NSURL.fileURLWithPath(argv[0]), null);
  var image = $.CGImageSourceCreateThumbnailAtIndex(source, 0, $({ kCGImageSourceCreateThumbnailFromImageAlways: true,
    kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: +argv[2] }));
  if (!image) { return false; }
  var out = $.CGImageDestinationCreateWithURL($.NSURL.fileURLWithPath(argv[1]), $('public.jpeg'), 1, null);
  $.CGImageDestinationAddImage(out, image, $({ kCGImageDestinationLossyCompressionQuality: 0.8 }));
  return $.CGImageDestinationFinalize(out);
}'''


def resize_photo(src, dest, size):
    """Saves the photo at src as an upright JPEG at dest, at most size pixels on its longest side."""
    if jxa(PHOTO_SCRIPT, src, dest, size, timeout=30) != 'true':
        raise CommandError('Could not read %s' % os.path.basename(src))


# --- Opening links and apps (already checked by the caller) ----------------

def open_url(url):
    run(['open', url])


def open_app(name):
    run(['open', '-a', name])


def open_file(path):
    run(['open', path])


def reveal(path):
    """Shows the file selected in a Finder window."""
    run(['open', '-R', path])


def open_whatsapp(digits=None):
    """Bring WhatsApp forward, or open the chat with a phone number given as digits with its country code."""
    run(['open', 'whatsapp://send?phone=' + digits] if digits else ['open', '-b', 'net.whatsapp.WhatsApp'])


# --- Network and name ------------------------------------------------------

# Since macOS 14 the Wi-Fi name needs Location Services, so a network is identified by its router's hardware (MAC)
# address instead, as macOS itself does. It needs no permission and works over Ethernet too.
SERVICE = re.compile(r'PrimaryService : ([\w-]+)')
SERVICE_KEY = re.compile(r'= (State:/Network/Service/[\w-]+/IPv4)')
ROUTER_MAC = re.compile(r'ARPResolvedHardwareAddress : ([0-9a-f:]{11,17})', re.I)


def _scutil(command):
    # The `arp` command shows nothing to Python without Local Network permission; the system configuration store does.
    return run(['scutil'], input=command + '\n')


def router_address():
    """The primary network's router MAC address, e.g. '12:34:56:78:9a:bc', or None when offline. A VPN becomes the
    primary network but has no router, so then it's the router of the Wi-Fi or Ethernet connection under it."""
    try:
        primary = SERVICE.search(_scutil('show State:/Network/Global/IPv4'))
        if not primary:
            return None
        services = SERVICE_KEY.findall(_scutil('list State:/Network/Service/[^/]+/IPv4'))
        for key in ['State:/Network/Service/%s/IPv4' % primary.group(1)] + services:
            found = ROUTER_MAC.search(_scutil('show ' + key))
            if found:
                return found.group(1).lower()
    except CommandError:
        pass
    return None


def openssl():
    return 'openssl'  # LibreSSL ships with macOS


def local_name():
    """The Mac's .local name: keeps working when the router hands out a new IP."""
    try:
        return run(['scutil', '--get', 'LocalHostName']).strip() + '.local'
    except CommandError:
        return None


# --- Privacy settings ------------------------------------------------------

def privacy_pane(section):
    """Where to allow access, e.g. to 'Calendars': macOS 13 renamed System Preferences, and its privacy section with it."""
    try:
        major = int(platform.mac_ver()[0].split('.')[0])
    except ValueError:
        major = 0
    if major and major < 13:
        return 'System Preferences > Security & Privacy > Privacy > ' + section
    return 'System Settings > Privacy & Security > ' + section


# --- Starting at login -----------------------------------------------------

LABEL = 'com.afterdeck.agent'
PLIST = os.path.expanduser('~/Library/LaunchAgents/%s.plist' % LABEL)


def install(home, root):
    """Start the agent at login (and restart it if it stops) with a launchd LaunchAgent."""
    log = os.path.join(home, 'agent.log')
    plist = {
        'Label': LABEL,
        'ProgramArguments': [sys.executable, '-m', 'agent'],
        'WorkingDirectory': root,
        'EnvironmentVariables': {'AFTERDECK_HOME': home},
        'RunAtLoad': True,
        'KeepAlive': True,
        'StandardOutPath': log,
        'StandardErrorPath': log,
    }
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, 'wb') as f:
        plistlib.dump(plist, f)
    domain = 'gui/%d' % os.getuid()
    subprocess.run(['launchctl', 'bootout', domain, PLIST], capture_output=True)
    subprocess.run(['launchctl', 'bootstrap', domain, PLIST], check=True)
    print('Installed: the agent now starts at login. Log: %s' % log)
    print('macOS will ask again for permissions, this time for %s.' % sys.executable)


def uninstall():
    subprocess.run(['launchctl', 'bootout', 'gui/%d' % os.getuid(), PLIST], capture_output=True)
    if os.path.exists(PLIST):
        os.remove(PLIST)
    print('Uninstalled the login agent.')
