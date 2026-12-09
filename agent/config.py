"""Config, auth token and JSON persistence in ~/.afterdeck."""
import json
import os
import secrets
import threading

# No look-alike characters, so the token is easy to type on the iPad.
TOKEN_ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789'

DEFAULT_PERMISSIONS = {
    'stats': True,
    'weather': True,
    'music': True,
    'calendar': True,
    'processes': True,
    'processes.kill': True,
    'volume': True,
    'power': True,
    'open': True,
    'macros': True,
    'notes': True,
    'meeting': True,
    'reminders': True,
    'notifications': True,
    'whatsapp': True,
    'shortcuts': True,
}

EXAMPLE_MACROS = [
    {
        'id': 'focus',
        'name': 'Focus mode',
        'steps': [
            {'action': 'music', 'value': 'playpause'},
            {'action': 'volume', 'value': 25},
        ],
    },
    {
        'id': 'away',
        'name': 'Away from desk',
        'steps': [
            {'action': 'mute', 'value': True},
            {'action': 'lock'},
        ],
    },
]


class Store:
    """JSON files in one directory, written atomically."""

    def __init__(self, base_dir):
        self.base_dir = base_dir
        os.makedirs(base_dir, exist_ok=True)
        os.chmod(base_dir, 0o700)  # holds the token, the log and the layout: owner only
        self._lock = threading.Lock()

    def _path(self, name):
        return os.path.join(self.base_dir, name)

    def read(self, name, default=None):
        try:
            with open(self._path(name), encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            return default

    def write(self, name, data):
        path = self._path(name)
        tmp = path + '.tmp'
        with self._lock:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, path)


def new_token():
    return ''.join(secrets.choice(TOKEN_ALPHABET) for _ in range(10))


def load_config(store):
    """Read config.json, filling in and saving any missing defaults."""
    cfg = store.read('config.json', {})
    before = json.dumps(cfg, sort_keys=True)
    if not cfg.get('token'):
        cfg['token'] = new_token()
    cfg.setdefault('port', 8765)
    permissions = dict(DEFAULT_PERMISSIONS)
    permissions.update(cfg.get('permissions', {}))
    cfg['permissions'] = permissions
    cfg.setdefault('macros', EXAMPLE_MACROS)
    if json.dumps(cfg, sort_keys=True) != before:
        store.write('config.json', cfg)
    return cfg
