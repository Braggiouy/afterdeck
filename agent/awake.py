"""Keep Awake: stops the computer's idle sleep for a while, or until it is turned off."""
import threading
import time

from . import clock, host
from .actions import clamp_int

MAX_MINUTES = 24 * 60


class Awake:
    def __init__(self):
        self.process = None
        self.until = None  # Unix time, or None for "until turned off"
        self.lock = threading.Lock()

    def status(self):
        with self.lock:
            on = self.process is not None and self.process.poll() is None
            return {'on': on, 'until': clock.hhmm(self.until) if on and self.until else None}

    def set(self, on, minutes=None):
        """Turn Keep Awake on for minutes (0 or None: until turned off), or off."""
        with self.lock:
            self._stop()
            if on:
                seconds = clamp_int(minutes or 0, 0, MAX_MINUTES) * 60 or None
                self.process = host.system.stay_awake(seconds)
                self.until = time.time() + seconds if seconds else None
        return self.status()

    def _stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            self.process.wait()
        self.process = None
        self.until = None
