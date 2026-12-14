"""Caches: values in memory for a while, and images on disk for good."""
import hashlib
import os
import threading
import time


class Cache:
    """Values kept for ttl seconds (a number, or a function of the value), at most max_items, oldest dropped first."""

    def __init__(self, ttl, max_items=64):
        self.ttl = ttl
        self.max_items = max_items
        self._items = {}  # key -> (expires, value)
        self._lock = threading.Lock()

    def get(self, key, load, ttl=None, keep_stale=False):
        """The cached value, or load()'s. With keep_stale, a failing load returns the expired value when there is one."""
        hit = self._items.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        try:
            value = load()
        except (OSError, ValueError):
            if keep_stale and hit:
                return hit[1]
            raise
        ttl = self.ttl if ttl is None else ttl
        expires = time.time() + (ttl(value) if callable(ttl) else ttl)
        with self._lock:
            self._items.pop(key, None)
            if len(self._items) >= self.max_items:
                del self._items[next(iter(self._items))]
            self._items[key] = (expires, value)
        return value

    def clear(self):
        self._items.clear()

    def __len__(self):
        return len(self._items)

    def __contains__(self, key):
        return key in self._items


class DiskCache:
    """Files in one folder, each made once by produce() and written whole: a reader never sees half a file."""

    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)

    def path(self, key):
        return os.path.join(self.folder, hashlib.sha1(key.encode()).hexdigest() + '.img')

    def get(self, key, produce):
        path = self.path(key)
        try:
            with open(path, 'rb') as f:
                return f.read()
        except FileNotFoundError:
            pass
        data = produce()
        tmp = '%s.%d.tmp' % (path, threading.get_ident())
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
        return data
