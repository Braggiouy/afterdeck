"""Photos from a folder on the Mac for the Photo Frame, made small for the iPad and kept until the photo changes."""
import hashlib
import os
import tempfile

from . import host
from .errors import NotFound

FOLDER = '~/Pictures/Afterdeck'
TYPES = ('.gif', '.heic', '.jpeg', '.jpg', '.png', '.tif', '.tiff', '.webp')
# Longest side: an old iPad has little memory, and a camera's full-size photo can make Safari reload the page.
SIZE = 1600
CACHE = 'photos'


def folder(config):
    return config.get('photos_folder') or FOLDER


def _files(config):
    """Name -> path of each photo in the folder now."""
    try:
        entries = os.scandir(os.path.expanduser(folder(config)))
    except (FileNotFoundError, NotADirectoryError):
        return {}
    return {e.name: e.path for e in entries if e.is_file() and not e.name.startswith('.') and e.name.lower().endswith(TYPES)}


def photos(config):
    return {'photos': sorted(_files(config)), 'folder': folder(config)}


def _small_name(path):
    """The small copy's file name: a new one whenever the photo is replaced or edited."""
    stat = os.stat(path)
    return hashlib.sha1(('%s|%s|%s' % (path, stat.st_mtime_ns, stat.st_size)).encode()).hexdigest() + '.jpg'


def photo(config, base_dir, name):
    """A photo in the folder as a small JPEG, made once and kept while the photo is there."""
    files = _files(config)
    if name not in files:  # only a photo in the folder now: never a path the iPad makes up
        raise NotFound('{name} is no longer in the photo folder', name=name)
    cache = os.path.join(base_dir, CACHE)
    os.makedirs(cache, exist_ok=True)
    small = os.path.join(cache, _small_name(files[name]))
    if not os.path.exists(small):
        fd, tmp = tempfile.mkstemp(prefix='new-', suffix='.jpg', dir=cache)
        os.close(fd)
        try:
            host.system.resize_photo(files[name], tmp, SIZE)
            os.replace(tmp, small)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        _prune(cache, {_small_name(path) for path in files.values()})
    with open(small, 'rb') as f:
        return f.read()


def _prune(cache, kept):
    """Drops the small copies of photos that were removed or changed. Copies still being made are left alone."""
    for entry in os.scandir(cache):
        if entry.name not in kept and not entry.name.startswith('new-'):
            os.remove(entry.path)
