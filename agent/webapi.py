"""JSON from public web services."""
import json
import urllib.parse
import urllib.request


def get_json(url, params):
    req = urllib.request.Request(url + '?' + urllib.parse.urlencode(params), headers={'User-Agent': 'Afterdeck'})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.load(resp)
