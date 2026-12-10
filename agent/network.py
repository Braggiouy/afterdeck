"""Which network the computer is on, so the agent only listens on networks the owner trusts. A network is known by
its router's hardware (MAC) address."""
from . import host


def is_trusted(config):
    """True when no trusted networks are set (the feature is off) or the computer is on one of them."""
    trusted = config.get('trusted_networks') or []
    if not trusted:
        return True
    current = host.system.router_address()
    return current is not None and any(n.get('id') == current for n in trusted)
