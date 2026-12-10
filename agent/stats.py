"""System stats, sampled in the background while someone is looking at them."""
import os
import threading
import time

from . import host
from .errors import CommandError


def usage(total, used):
    percent = round(used * 100.0 / total, 1) if total else 0
    return {'total': total, 'used': used, 'percent': percent}


class StatsCollector:
    """Samples system stats in a background thread, only while someone is asking for them."""

    IDLE_AFTER = 30  # seconds without requests before sampling pauses

    def __init__(self, interval=2.0):
        self.interval = interval
        self.mem_total = host.stats.memory_total()
        self.host = host.stats.computer_name()
        self._data = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._last_access = 0.0
        self._net_prev = None

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def get(self):
        self._last_access = time.time()
        self._wake.set()
        with self._lock:
            data = self._data
        return data if data is not None else self.sample()

    def battery(self):
        """Battery alone, without get(): that would keep the sampler busy whenever notifications are on."""
        return self._safe(host.stats.battery)

    def _loop(self):
        while True:
            if time.time() - self._last_access > self.IDLE_AFTER:
                self._wake.wait()
                self._wake.clear()
            self.sample()
            time.sleep(self.interval)

    @staticmethod
    def _safe(fn):
        try:
            return fn()
        except (CommandError, ValueError, OSError):
            return None

    def _network(self):
        rx, tx = host.stats.network_bytes()
        now = time.monotonic()
        rates = {'rx': 0, 'tx': 0}
        if self._net_prev:
            prx, ptx, pnow = self._net_prev
            elapsed = max(now - pnow, 0.001)
            rates = {'rx': max(0, int((rx - prx) / elapsed)), 'tx': max(0, int((tx - ptx) / elapsed))}
        self._net_prev = (rx, tx, now)
        return rates

    def sample(self):
        data = {
            'host': self.host,
            'cores': os.cpu_count(),
            'load': self._safe(host.stats.load_average),
            'cpu': self._safe(host.stats.cpu_percent),
            'memory': self._safe(lambda: usage(self.mem_total, host.stats.memory_used())),
            'disk': self._safe(lambda: usage(*host.stats.disk())),
            'battery': self._safe(host.stats.battery),
            'network': self._safe(self._network),
        }
        with self._lock:
            self._data = data
        return data
