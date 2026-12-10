"""YouTube videos for the iPad's embedded player: search, the video open on the Mac, and pasted links.

Search uses YouTube's official Data API when there is a key ("youtubeKey" in config.json), and otherwise the
unofficial search behind youtube.com itself, which needs none but may change without notice. Titles of other
videos come from YouTube's oEmbed endpoint, which needs no key either.
"""
import functools
import html
import json
import re
import urllib.error

from .actions import BROWSERS, ActionError, browser_tabs, running_apps
from .webapi import get_json, post_json

SEARCH_URL = 'https://www.googleapis.com/youtube/v3/search'
SITE_SEARCH_URL = 'https://www.youtube.com/youtubei/v1/search?prettyPrint=false'
SITE_CLIENT = {'clientName': 'WEB', 'clientVersion': '2.20250101.00.00', 'hl': 'en'}
VIDEOS_ONLY = 'EgIQAQ=='  # the site's own "Type: Video" filter
OEMBED_URL = 'https://www.youtube.com/oembed'
YOUTUBE_LINK = re.compile(r'^https?://(?:(?:www|m|music)\.)?(?:youtube\.com|youtu\.be)/')
VIDEO_ID = re.compile(r'(?:youtu\.be/|[?&]v=|/embed/|/shorts/|/live/)([\w-]{11})')
LIST_ID = re.compile(r'[?&]list=([\w-]+)')
HTML_TITLE = re.compile(r'title="([^"]*)"')
MAX_RESULTS = 12


def video(video_id, list_id=None, title=None, channel=None, thumb=None):
    """The one shape the iPad gets for every video or playlist."""
    if not thumb and video_id:
        thumb = 'https://i.ytimg.com/vi/%s/mqdefault.jpg' % video_id
    return {'id': video_id, 'list': list_id, 'title': title, 'channel': channel, 'thumb': thumb}


def parse(link):
    """(video id, playlist id) of a YouTube link; either may be None, not both."""
    link = (link or '').strip()
    if not YOUTUBE_LINK.match(link):
        raise ActionError('Not a YouTube link')
    video_id, list_id = VIDEO_ID.search(link), LIST_ID.search(link)
    if not video_id and not list_id:
        raise ActionError('No video or playlist in that link')
    return video_id and video_id.group(1), list_id and list_id.group(1)


@functools.lru_cache(maxsize=256)
def _oembed(video_id, list_id):
    url = ('https://www.youtube.com/watch?v=%s' % video_id) if video_id else (
        'https://www.youtube.com/playlist?list=%s' % list_id)
    info = get_json(OEMBED_URL, {'url': url, 'format': 'json'})
    # Live streams carry their title only inside the player HTML.
    in_html = HTML_TITLE.search(info.get('html', ''))
    title = info.get('title') or (in_html and html.unescape(in_html.group(1)))
    return {'title': title, 'channel': info.get('author_name'), 'thumb': info.get('thumbnail_url')}


def from_link(link):
    video_id, list_id = parse(link)
    try:
        details = _oembed(video_id, list_id)
    except OSError:  # offline, private or not embeddable: still playable by id, just untitled (and not cached)
        details = {}
    return video(video_id, list_id, **details)


def from_mac():
    """The first YouTube video or playlist open in a browser on the Mac."""
    for _, _, _, url in browser_tabs(BROWSERS, running_apps()):
        try:
            return from_link(url)
        except ActionError:
            continue
    raise ActionError('No YouTube video is open in Chrome, Brave, Edge or Safari on the Mac')


def search(key, query):
    query = (query or '').strip()
    if not query:
        return {'items': []}
    return {'items': (_api_search(key, query) if key else _site_search(query))[:MAX_RESULTS]}


def _api_search(key, query):
    params = {'part': 'snippet', 'type': 'video', 'videoEmbeddable': 'true', 'maxResults': MAX_RESULTS,
              'q': query, 'key': key}
    try:
        data = get_json(SEARCH_URL, params)
    except urllib.error.HTTPError as e:  # bad key or daily quota used up: Google says which
        raise ActionError('YouTube search failed: %s' % _google_error(e))
    return [video(r['id']['videoId'], title=html.unescape(r['snippet']['title']),
                  channel=html.unescape(r['snippet']['channelTitle']))
            for r in data.get('items', []) if r.get('id', {}).get('videoId')]


def _site_search(query):
    try:
        data = post_json(SITE_SEARCH_URL, {'context': {'client': SITE_CLIENT}, 'query': query, 'params': VIDEOS_ONLY})
    except OSError as e:
        raise ActionError('YouTube search failed: %s' % e)
    return [video(r['videoId'], title=_text(r.get('title')), channel=_text(r.get('ownerText')))
            for r in _find(data, 'videoRenderer') if r.get('videoId')]


def _find(node, key):
    """Every value stored under key anywhere in the reply: its layout moves around, the video entries don't."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            else:
                yield from _find(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _find(v, key)


def _text(value):
    value = value or {}
    return value.get('simpleText') or ''.join(run.get('text', '') for run in value.get('runs', [])) or None


def _google_error(error):
    try:
        return json.load(error)['error']['message']
    except (ValueError, KeyError, TypeError):
        return 'HTTP %d' % error.code
