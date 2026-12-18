"""Work that runs one at a time per key, remembering each key's last result and when it ran."""
import threading
import time

from . import clock


class LastRuns:
    def __init__(self):
        self.results = {}
        self.running = set()
        self.lock = threading.Lock()

    def run(self, key, work, busy):
        """work()'s result (a dict), stored with when it started. Raises busy, an ActionError, while key is running."""
        with self.lock:
            if key in self.running:
                raise busy
            self.running.add(key)
        started = time.time()
        try:
            result = dict(work(), time=started, at=clock.hhmm(started), seconds=round(time.time() - started, 1))
        finally:
            with self.lock:
                self.running.discard(key)
        with self.lock:
            self.results[key] = result
        return self._aged(result)

    def status(self, key):
        """{'running', 'last'}: the last result with its age in seconds, or None."""
        with self.lock:
            return {'running': key in self.running, 'last': self._aged(self.results.get(key))}

    @staticmethod
    def _aged(result):
        return dict(result, ago=int(time.time() - result['time'])) if result else None
