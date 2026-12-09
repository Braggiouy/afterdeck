"""Real icons as PNG: apps rendered by macOS itself, websites from their own touch icon or favicon."""
import hashlib
import ipaddress
import os
import re
import socket
import urllib.parse
import urllib.request

from .actions import ActionError, image_type
from .macos import CommandError, run

APP_DIRS = ['/Applications', '/Applications/Utilities', '/System/Applications', '/System/Applications/Utilities',
            os.path.expanduser('~/Applications'), '/System/Library/CoreServices']

# NSWorkspace renders every kind of app icon (icns or asset catalog) at the size we ask for.
# Symlinked apps (Safari) are resolved first, or the icon gets an alias arrow.
RENDER_SCRIPT = '''
ObjC.import('AppKit');
function run(argv) {
  var size = Number(argv[2]);
  var img = $.NSWorkspace.sharedWorkspace.iconForFile(argv[0]);
  var rep = $.NSBitmapImageRep.alloc.initWithBitmapDataPlanesPixelsWidePixelsHighBitsPerSampleSamplesPerPixelHasAlphaIsPlanarColorSpaceNameBytesPerRowBitsPerPixel(null, size, size, 8, 4, true, false, $.NSDeviceRGBColorSpace, 0, 0);
  $.NSGraphicsContext.saveGraphicsState;
  $.NSGraphicsContext.setCurrentContext($.NSGraphicsContext.graphicsContextWithBitmapImageRep(rep));
  img.drawInRectFromRectOperationFraction($.NSMakeRect(0, 0, size, size), $.NSZeroRect, $.NSCompositingOperationCopy, 1.0);
  $.NSGraphicsContext.restoreGraphicsState;
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $()).writeToFileAtomically(argv[1], true);
}
'''

ICON_LINK = re.compile(r'<link[^>]+>', re.I)


def find_app(name):
    if not name or '/' in name or name.startswith('.'):
        raise ActionError('Bad app name')
    for folder in APP_DIRS:
        path = os.path.join(folder, name + '.app')
        if os.path.isdir(path):
            return path
    # Spotlight finds apps installed anywhere else.
    for path in run(['mdfind', '-name', name + '.app']).splitlines():
        if path.endswith('/' + name + '.app') and os.path.isdir(path):
            return path
    raise LookupError('No app named %s' % name)


def _check_host(url):
    """Refuse the Mac itself: its local-only services must not be reachable through the icon fetcher."""
    if not re.match(r'^https?://', url):
        raise ValueError('Only http(s) icons')
    try:
        infos = socket.getaddrinfo(urllib.parse.urlsplit(url).hostname, None)
    except (OSError, UnicodeError):
        raise ValueError('Unknown host')
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split('%')[0])
        if ip.is_loopback or ip.is_link_local or ip.is_unspecified:
            raise ValueError('Icons are not fetched from this Mac')


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_host(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_CheckedRedirects)


def _get(url, limit):
    _check_host(url)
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
                    run(['osascript', '-l', 'JavaScript', '-e', RENDER_SCRIPT, os.path.realpath(find_app(app)), path, str(self.size)])
                except (CommandError, LookupError):
                    self.missing.add(key)
                    raise LookupError('No icon for %s' % app)
            else:
                data = site_icon(url)
                with open(path, 'wb') as f:
                    f.write(data)
        with open(path, 'rb') as f:
            data = f.read()
        return data, image_type(data) or 'application/octet-stream'
