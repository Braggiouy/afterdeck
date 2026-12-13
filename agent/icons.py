"""Real icons as PNG: apps rendered by the operating system itself, websites from their own touch icon or favicon."""
import os
import re
import urllib.parse

from . import fetch, host
from .cache import DiskCache
from .errors import ActionError, CommandError, NotFound

ICON_LINK = re.compile(r'<link[^>]+>', re.I)

IMAGE_TYPES = {b'\x89PNG': 'image/png', b'\xff\xd8': 'image/jpeg', b'GIF8': 'image/gif', b'\x00\x00\x01\x00': 'image/x-icon'}


def image_type(data):
    for magic, ctype in IMAGE_TYPES.items():
        if data.startswith(magic):
            return ctype
    return None


def _get(url, limit):
    return fetch.get_bytes(url, limit, timeout=6, via=fetch.PUBLIC)


def site_icon(url):
    """The site's apple-touch-icon if it declares one, else its favicon."""
    if not re.match(r'^https?://[^/\s]+', url or ''):
        raise ActionError('Bad URL')
    candidates = []
    try:
        html = _get(url, 300000).decode('utf-8', 'replace')
        links = ICON_LINK.findall(html)
        for wanted in ('apple-touch-icon', 'icon'):
            for tag in links:
                rel = re.search(r'rel=["\']([^"\']+)', tag, re.I)
                href = re.search(r'href=["\']([^"\']+)', tag, re.I)
                if rel and href and wanted in rel.group(1).lower() and not href.group(1).endswith('.svg'):
                    candidates.append(urllib.parse.urljoin(url, href.group(1)))
    except OSError:
        pass
    candidates += [urllib.parse.urljoin(url, '/apple-touch-icon.png'), urllib.parse.urljoin(url, '/favicon.ico')]
    for icon_url in candidates:
        try:
            data = _get(icon_url, 1000000)
        except (OSError, ValueError):
            continue
        if image_type(data):
            return data
    raise NotFound('No icon found')


class IconCache:
    """Icons on disk in ~/.afterdeck/icons, so each is fetched or rendered once."""

    def __init__(self, base_dir, size=120):
        self.disk = DiskCache(os.path.join(base_dir, 'icons'))
        self.size = size
        self.missing = set()  # apps not found, so a bad name doesn't run Spotlight on every request

    def get(self, app=None, url=None):
        key = ('app:' + app) if app else ('url:' + urllib.parse.urlsplit(url or '').netloc)
        if key in self.missing:
            raise NotFound('No icon for {name}', name=app or url)
        data = self.disk.get(key, (lambda: self._render(app, key)) if app else (lambda: site_icon(url)))
        return data, image_type(data) or 'application/octet-stream'

    def _render(self, app, key):
        path = self.disk.path(key) + '.render'
        try:
            host.apps.render_icon(app, path, self.size)
            with open(path, 'rb') as f:
                return f.read()
        except (CommandError, LookupError, OSError):
            self.missing.add(key)
            raise NotFound('No icon for {name}', name=app)
        finally:
            if os.path.exists(path):
                os.remove(path)
