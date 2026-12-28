"""What the iPad asks the computer to do, checked here before host does it: music, volume, power, apps,
WhatsApp, Shortcuts and the clipboard."""
import re

from . import host
from .icons import image_type
from .errors import ActionError, CommandError


def clamp_int(value, lo=0, hi=100):
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        raise ActionError('Expected a number')
    return max(lo, min(hi, number))


# --- Music -----------------------------------------------------------------

def music_command(command, value=None, player=None):
    host.music.command(command, clamp_int(value) if command == 'volume' else None, player)


def music_art(cache_dir):
    data = host.music.art(cache_dir)
    return data, image_type(data) or 'image/jpeg'


# --- Volume and power ------------------------------------------------------

def set_volume(level=None, muted=None):
    host.system.set_volume(None if level is None else clamp_int(level), muted)
    return host.system.get_volume()


def set_mic(muted):
    host.system.set_mic(muted)
    return host.system.get_volume()


MAX_CLIPBOARD = 8192  # a long link, a note or a snippet, not a document


def clipboard_text():
    """The computer's clipboard, so a link copied there can be pasted on the iPad. Read on request only."""
    try:
        text = host.system.clipboard_text()
    except CommandError:  # an image or a file, say
        raise ActionError('The Mac\'s clipboard has no text')  # the iPad says PC on Windows
    if not text:
        raise ActionError('The Mac\'s clipboard is empty')
    if len(text) > MAX_CLIPBOARD:
        raise ActionError('The Mac\'s clipboard holds too much text to paste')
    return {'text': text}


def set_clipboard(text):
    """Puts text from the iPad on the computer's clipboard, to paste there."""
    if not isinstance(text, str) or not text.strip():
        raise ActionError('Type or paste some text first')
    if len(text) > MAX_CLIPBOARD:
        raise ActionError('That is too much text to send')
    host.system.set_clipboard_text(text)
    return {'ok': True}


# --- Apps and URLs ---------------------------------------------------------

def open_url(url):
    if not isinstance(url, str) or not re.fullmatch(r'https?://\S+', url):  # $ would let a trailing newline through
        raise ActionError('Only http(s) URLs can be opened')
    host.system.open_url(url)


def app_name(name):
    """An app's name from the iPad, trimmed; never a path."""
    if not isinstance(name, str) or not name.strip():
        raise ActionError('Missing app name')
    name = name.strip()
    if '/' in name or '\\' in name or name.startswith('.'):
        raise ActionError('Use the app name, not a path')
    return name


def open_app(name):
    host.system.open_app(app_name(name))


# --- WhatsApp and Shortcuts ------------------------------------------------

def open_whatsapp(phone=None):
    """Bring WhatsApp forward, or open the chat with a phone number (with country code)."""
    if not phone:
        return host.system.open_whatsapp()
    digits = re.sub(r'[\s()+.-]', '', str(phone))
    if not re.match(r'^\d{6,15}$', digits):
        raise ActionError('Use the full number with its country code, e.g. +44 7700 900123')
    host.system.open_whatsapp(digits)


# A Shortcut can run shell scripts, so only those the owner puts in this folder are offered to the iPad.
SHORTCUTS_FOLDER = 'Afterdeck'


def list_shortcuts():
    return sorted(host.shortcuts.list_folder(SHORTCUTS_FOLDER), key=lambda s: s['name'].lower())


def run_shortcut(shortcut_id):
    shortcut = next((s for s in list_shortcuts() if s['id'] == shortcut_id), None)
    if not shortcut:
        raise ActionError('Only Shortcuts in the "{folder}" folder can be run', folder=SHORTCUTS_FOLDER)
    host.shortcuts.run_shortcut(shortcut['id'])
    return shortcut['name']


def force_quit(pid):
    pid = clamp_int(pid, 1, 2 ** 31)
    names = {a['pid']: a['name'] for a in host.apps.list_apps()}
    # Only foreground apps can be killed, never arbitrary PIDs.
    if pid not in names:
        raise ActionError('That app is not running')
    host.apps.kill(pid)
    return names[pid]
