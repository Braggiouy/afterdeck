"""Web requests that reach only the addresses a caller allows.

Addresses are checked as the connection opens, after DNS and on every redirect, so a name can't be rebound to the Mac or
the local network in between.
"""
import http.client
import ipaddress
import json
import socket
import urllib.parse
import urllib.request

USER_AGENT = 'Mozilla/5.0 (Macintosh) Afterdeck'


class Refused(ValueError):
    """The link leads to an address the caller doesn't allow."""


def _ip(address):
    ip = ipaddress.ip_address(address[0].split('%')[0])
    return getattr(ip, 'ipv4_mapped', None) or ip


def opener(allowed, refusal):
    """A urllib opener for http(s) only, redirects included, that connects only where allowed(ip) is true.

    Any other address raises Refused(refusal). It has no proxy handler, since a proxy would hide the address being reached.
    """
    def connect(host, port, timeout):
        error = OSError('Unknown host')
        for family, kind, proto, _, address in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM):
            if not allowed(_ip(address)):
                raise Refused(refusal)
            sock = socket.socket(family, kind, proto)
            sock.settimeout(timeout)
            try:
                sock.connect(address)
                return sock
            except OSError as e:
                sock.close()
                error = e
        raise error

    class HTTPConnection(http.client.HTTPConnection):
        def connect(self):
            self.sock = connect(self.host, self.port, self.timeout)

    class HTTPSConnection(http.client.HTTPSConnection):
        def connect(self):
            self.sock = self._context.wrap_socket(connect(self.host, self.port, self.timeout), server_hostname=self.host)

    class HTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(HTTPConnection, req)

    class HTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(HTTPSConnection, req, context=self._context)

    # Only http(s), redirects included: no file:// or ftp:// handlers.
    result = urllib.request.OpenerDirector()
    for handler in (HTTPHandler(), HTTPSHandler(), urllib.request.HTTPRedirectHandler(), urllib.request.UnknownHandler(),
                    urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPErrorProcessor()):
        result.add_handler(handler)
    return result


def request(url, params=None, headers=None):
    """A request with the agent's User-Agent, and params as its query string."""
    if params:
        url += '?' + urllib.parse.urlencode(params)
    return urllib.request.Request(url, headers=dict({'User-Agent': USER_AGENT}, **(headers or {})))


def get_json(url, params=None, timeout=10):
    with urllib.request.urlopen(request(url, params, {'Accept': 'application/json'}), timeout=timeout) as resp:
        return json.load(resp)


def get_bytes(url, limit, timeout=10, via=None):
    """At most limit bytes of url's body, through the opener via (one made by opener()) when given."""
    with (via.open if via else urllib.request.urlopen)(request(url), timeout=timeout) as resp:
        return resp.read(limit)


# Icons and crests come from addresses a site chooses, so only public addresses are reached: services that listen only on
# the Mac or the local network (routers, printers, development servers) stay out of reach.
PUBLIC = opener(lambda ip: ip.is_global, 'Only public sites are reached')
