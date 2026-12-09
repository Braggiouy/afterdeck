"""Which network the Mac is on, so the agent only listens on networks the owner trusts.

Since macOS 14 the Wi-Fi name needs Location Services, so a network is identified by its router's
hardware (MAC) address instead, as macOS itself does. It needs no permission and works over Ethernet too.
"""
import re

from .macos import CommandError, run

SERVICE = re.compile(r'PrimaryService : ([\w-]+)')
ROUTER_MAC = re.compile(r'ARPResolvedHardwareAddress : ([0-9a-f:]{11,17})', re.I)


def _scutil(key):
    # The `arp` command shows nothing to Python without Local Network permission; the system configuration store does.
    return run(['scutil'], input='show %s\n' % key)


def router_address():
    """The primary network's router MAC address, e.g. '12:34:56:78:9a:bc', or None when offline."""
    try:
        service = SERVICE.search(_scutil('State:/Network/Global/IPv4'))
        found = service and ROUTER_MAC.search(_scutil('State:/Network/Service/%s/IPv4' % service.group(1)))
    except CommandError:
        return None
    return found.group(1).lower() if found else None


def is_trusted(config):
    """True when no trusted networks are set (the feature is off) or the Mac is on one of them."""
    trusted = config.get('trusted_networks') or []
    if not trusted:
        return True
    current = router_address()
    return current is not None and any(n.get('id') == current for n in trusted)
