"""Battery levels of the computer's connected Bluetooth devices: keyboards, mice, trackpads and earbuds."""
from . import host
from .cache import Cache

CACHE_SECONDS = 60

_cache = Cache(CACHE_SECONDS, max_items=1)


def lowest(device):
    """The device's lowest battery level (AirPods report one per earbud and the case), or None."""
    return min(device['levels'].values()) if device['levels'] else None


def devices():
    """Devices with a battery level first, lowest first, then the rest by name."""
    found = _cache.get('devices', host.stats.bluetooth_devices)
    return {'devices': sorted(found, key=lambda d: (lowest(d) is None, lowest(d) or 0, d['name'].lower()))}
