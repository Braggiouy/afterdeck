"""Video links played through the Mac: iOS 9 trusts too few of today's certificates (Let's Encrypt among them) to
open most links itself, so the Mac fetches them and the iPad only talks to the agent."""
import re
import urllib.error
import urllib.parse
import urllib.request

from . import fetch

TIMEOUT = 20
MAX_PLAYLIST = 2 * 1024 * 1024
PASSED_HEADERS = ('Content-Type', 'Content-Length', 'Content-Range', 'Accept-Ranges')
URI_ATTRIBUTE = re.compile(r'URI="([^"]+)"')


def reachable(ip):
    """Anywhere but the Mac itself. Links on the local network, such as a NAS, play, but a link can't reach services that
    listen only on the Mac (127.0.0.1, 0.0.0.0, ::1), where the iPad itself could never get."""
    return not (ip.is_loopback or ip.is_unspecified or ip.is_multicast or (ip.version == 4 and ip.packed[0] == 0))


_opener = fetch.opener(lambda ip: reachable(ip), 'Links to the Mac itself don\'t play')


def open_link(url, byte_range=None):
    """The upstream response for url, asking for byte_range (the iPad's Range header) when given."""
    if urllib.parse.urlparse(url).scheme not in ('http', 'https'):
        raise ValueError('Only http and https links play')
    headers = {'User-Agent': 'Mozilla/5.0 Afterdeck'}
    if byte_range:
        headers['Range'] = byte_range
    return _opener.open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT)


def is_playlist(response):
    return 'mpegurl' in response.headers.get('Content-Type', '').lower() or response.peek(7).startswith(b'#EXTM3U')


def read_playlist(response):
    data = response.read(MAX_PLAYLIST + 1)
    if len(data) > MAX_PLAYLIST:
        raise ValueError('Playlist too large')
    return data.decode('utf-8', 'replace')


def rewrite_playlist(text, base, through_mac):
    """The HLS playlist with every link (variants, segments, keys, audio) made absolute and passed to through_mac."""
    def link(uri):
        return through_mac(urllib.parse.urljoin(base, uri.strip()))

    lines = []
    for line in text.splitlines():
        if line.startswith('#'):
            line = URI_ATTRIBUTE.sub(lambda m: 'URI="%s"' % link(m.group(1)), line)
        elif line.strip():
            line = link(line)
        lines.append(line)
    return '\n'.join(lines) + '\n'


def problem(url):
    """Why iOS 9 can't play url, as a code the iPad words in its language, with None when nothing is known."""
    try:
        with open_link(url) as response:
            if not is_playlist(response):
                kind = response.headers.get('Content-Type', '')
                head = response.read(1024).lstrip()
                if 'html' in kind or head[:15].lower().startswith((b'<!doctype html', b'<html')):
                    return {'problem': 'page'}
                if 'dash' in kind or head.startswith((b'<?xml', b'<MPD')):
                    # ContentProtection usually sits in an AdaptationSet, past the first kilobyte
                    protected = b'<ContentProtection' in head + response.read(MAX_PLAYLIST)
                    return {'problem': 'dash_drm' if protected else 'dash'}
                return {'problem': None}
            text = read_playlist(response)
            base = response.geturl()
    except urllib.error.HTTPError as e:
        e.close()
        return {'problem': 'http', 'status': e.code}
    except fetch.Refused:
        return {'problem': 'mac'}
    except (OSError, ValueError):
        return {'problem': 'unreachable'}
    if re.search(r'CODECS="[^"]*\b(?:hvc1|hev1|dvh1|dvhe)', text):
        return {'problem': 'hevc'}
    variant = next((line for line in text.splitlines() if line.strip() and not line.startswith('#')), None)
    if '#EXT-X-STREAM-INF' in text and variant:  # a master playlist: the format is in its first variant
        try:
            with open_link(urllib.parse.urljoin(base, variant.strip())) as response:
                text = read_playlist(response)
        except fetch.Refused:
            return {'problem': 'mac'}
        except (OSError, ValueError):
            return {'problem': None}
    if re.search(r'#EXT-X-KEY:.*METHOD=SAMPLE-AES', text):
        return {'problem': 'drm'}
    if '#EXT-X-MAP' in text:
        return {'problem': 'fmp4'}
    return {'problem': None}
