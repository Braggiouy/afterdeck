"""The computer's drives with their free space, and ejecting the ones that can be unplugged or disconnected."""
from . import host
from .errors import NotFound


def drives():
    return {'drives': [{k: v for k, v in d.items() if k != 'path'} for d in host.stats.volumes()]}


def eject(name):
    """By name, and only a drive that can be ejected: the iPad never gives a path."""
    for d in host.stats.volumes():
        if d['name'] == name and d['ejectable']:
            host.system.eject(d['path'])
            return {'ok': True}
    raise NotFound('{name} is not connected', name=name)
