"""macOS data collection using stock command-line tools (no third-party packages)."""
import os
import re
import shutil
import socket
import subprocess
import threading
import time


class CommandError(Exception):
    """A macOS command failed or could not run."""


def run(args, timeout=10, input=None):
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=input)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise CommandError(str(e))
    if proc.returncode != 0:
        raise CommandError((proc.stderr or proc.stdout).strip() or '%s failed' % args[0])
    return proc.stdout


def osascript(script, *args, timeout=10):
    """Run AppleScript. Pass untrusted text as args (read with `on run argv`), never inside the script."""
    return run(['osascript', '-e', script] + [str(a) for a in args], timeout).strip()


def usage(total, used):
    percent = round(used * 100.0 / total, 1) if total else 0
    return {'total': total, 'used': used, 'percent': percent}


def parse_top_cpu(text):
    """CPU busy % from the last sample of `top -l 2 -n 0` (the first sample is since boot)."""
    found = re.findall(r'CPU usage: ([\d.]+)% user, ([\d.]+)% sys, ([\d.]+)% idle', text)
    if not found:
        return None
    return round(100.0 - float(found[-1][2]), 1)


def parse_vm_stat(text, total):
    m = re.search(r'page size of (\d+) bytes', text)
    page = int(m.group(1)) if m else 4096
    pages = {k.strip(): int(v) for k, v in re.findall(r'^([^:\n]+):\s+(\d+)\.?$', text, re.M)}
    used_pages = (pages.get('Pages active', 0) + pages.get('Pages wired down', 0)
                  + pages.get('Pages occupied by compressor', 0))
    return usage(total, used_pages * page)


def parse_pmset(text):
    m = re.search(r'(\d+)%;\s*([^;]+);', text)
    if not m:
        return None  # Desktop Mac without a battery
    remaining = re.search(r'(\d+:\d+) remaining', text)
    return {
        'percent': int(m.group(1)),
        'state': m.group(2).strip(),
        'remaining': remaining.group(1) if remaining else None,
    }


# Virtual interfaces that would double count traffic or are just noise.
SKIP_INTERFACES = ('lo', 'gif', 'stf', 'utun', 'awdl', 'llw', 'bridge', 'anpi', 'ap')


def parse_netstat(text):
    """Total (rx, tx) bytes over physical interfaces from `netstat -ibn`."""
    rx = tx = 0
    seen = set()
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 10 or not parts[2].startswith('<Link#'):
            continue
        name = parts[0].rstrip('*')
        if name.startswith(SKIP_INTERFACES) or name in seen:
            continue
        seen.add(name)
        # The Address column is empty for some interfaces, which shifts the columns.
        ibytes, obytes = (parts[6], parts[9]) if len(parts) >= 11 else (parts[5], parts[8])
        rx += int(ibytes)
        tx += int(obytes)
    return rx, tx


def parse_idle_minutes(text):
    match = re.search(r'"HIDIdleTime" = (\d+)', text)
    if not match:
        raise ValueError('No HIDIdleTime')
    return int(match.group(1)) // (60 * 10 ** 9)  # nanoseconds


def idle_minutes():
    """Whole minutes since the last keyboard, mouse or trackpad input on the Mac."""
    return {'minutes': parse_idle_minutes(run(['ioreg', '-c', 'IOHIDSystem', '-d', '4']))}


def sysctl_int(name):
    try:
        return int(run(['sysctl', '-n', name]).strip())
    except (CommandError, ValueError):
        return 0


def computer_name():
    try:
        return run(['scutil', '--get', 'ComputerName']).strip()
    except CommandError:
        return socket.gethostname()


def disk_usage():
    # On APFS "/" is the read-only system volume; user data lives on the Data volume.
    path = '/System/Volumes/Data' if os.path.isdir('/System/Volumes/Data') else '/'
    du = shutil.disk_usage(path)
    return usage(du.total, du.total - du.free)


class StatsCollector:
    """Samples system stats in a background thread, only while someone is asking for them."""

    IDLE_AFTER = 30  # seconds without requests before sampling pauses

    def __init__(self, interval=2.0):
        self.interval = interval
        self.mem_total = sysctl_int('hw.memsize')
        self.host = computer_name()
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
        return self._safe(lambda: parse_pmset(run(['pmset', '-g', 'batt'])))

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
        rx, tx = parse_netstat(run(['netstat', '-ibn']))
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
            'load': [round(x, 2) for x in os.getloadavg()],
            'cpu': self._safe(lambda: parse_top_cpu(run(['top', '-l', '2', '-n', '0', '-s', '1']))),
            'memory': self._safe(lambda: parse_vm_stat(run(['vm_stat']), self.mem_total)),
            'disk': self._safe(disk_usage),
            'battery': self._safe(lambda: parse_pmset(run(['pmset', '-g', 'batt']))),
            'network': self._safe(self._network),
        }
        with self._lock:
            self._data = data
        return data
