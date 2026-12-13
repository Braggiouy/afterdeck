"""Real icons as PNG: apps rendered by the operating system itself, websites from their own touch icon or favicon."""
import hashlib
import os
import re
import threading
import urllib.parse
import urllib.request

from . import fetch, host
from .actions import image_type
from .errors import ActionError, CommandError

ICON_LINK = re.compile(r'<link[^>]+>', re.I)


# Icons come from addresses a site chooses, so only public addresses are reached: services that listen only on the Mac
# or the local network (routers, printers, development servers) stay out of reach.
_opener = fetch.opener(lambda ip: ip.is_global, 'Icons are only fetched from public sites')


def _get(url, limit):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 Afterdeck'})
    with _opener.open(req, timeout=6) as resp:
        return resp.read(limit)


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
    raise LookupError('No icon found')


class IconCache:
    """Icons on disk in ~/.afterdeck/icons, so each is fetched or rendered once."""

    def __init__(self, base_dir, size=120):
        self.dir = os.path.join(base_dir, 'icons')
        self.size = size
        self.missing = set()  # apps not found, so a bad name doesn't run Spotlight on every request
        os.makedirs(self.dir, exist_ok=True)

    def get(self, app=None, url=None):
        key = ('app:' + app) if app else ('url:' + urllib.parse.urlsplit(url or '').netloc)
        path = os.path.join(self.dir, hashlib.sha1(key.encode()).hexdigest() + '.img')
        if key in self.missing:
            raise LookupError('No icon for %s' % (app or url))
        if not os.path.exists(path):
            if app:
                try:
                    host.apps.render_icon(app, path, self.size)
                except (CommandError, LookupError):
                    self.missing.add(key)
                    raise LookupError('No icon for %s' % app)
            else:
                tmp = '%s.%d.tmp' % (path, threading.get_ident())
                with open(tmp, 'wb') as f:
                    f.write(site_icon(url))
                os.replace(tmp, path)  # never leave a half-written icon to be served forever
        with open(path, 'rb') as f:
            data = f.read()
        return data, image_type(data) or 'application/octet-stream'
