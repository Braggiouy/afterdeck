"""JSON from public web services."""
import json
import urllib.parse
import urllib.request


def get_json(url, params):
    return _load(urllib.request.Request(url + '?' + urllib.parse.urlencode(params), headers={'User-Agent': 'Afterdeck'}))


def post_json(url, body):
    return _load(urllib.request.Request(url, data=json.dumps(body).encode(),
                                        headers={'User-Agent': 'Afterdeck', 'Content-Type': 'application/json'}))


def _load(req):
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)
