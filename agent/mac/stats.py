"""System stats from macOS's stock command-line tools. Sizes are in bytes."""
import json
import os
import re
import shutil
import socket

from ..errors import CommandError
from ..process import run


def parse_top_cpu(text):
    """CPU busy % from the last sample of `top -l 2 -n 0` (the first sample is since boot)."""
    found = re.findall(r'CPU usage: ([\d.]+)% user, ([\d.]+)% sys, ([\d.]+)% idle', text)
    if not found:
        return None
    return round(100.0 - float(found[-1][2]), 1)


def parse_vm_stat(text):
    """Bytes in use: active, wired and compressed pages."""
    m = re.search(r'page size of (\d+) bytes', text)
    page = int(m.group(1)) if m else 4096
    pages = {k.strip(): int(v) for k, v in re.findall(r'^([^:\n]+):\s+(\d+)\.?$', text, re.M)}
    used_pages = (pages.get('Pages active', 0) + pages.get('Pages wired down', 0)
                  + pages.get('Pages occupied by compressor', 0))
    return used_pages * page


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
    return parse_idle_minutes(run(['ioreg', '-c', 'IOHIDSystem', '-d', '4']))


def computer_name():
    try:
        return run(['scutil', '--get', 'ComputerName']).strip()
    except CommandError:
        return socket.gethostname()


def memory_total():
    try:
        return int(run(['sysctl', '-n', 'hw.memsize']).strip())
    except (CommandError, ValueError):
        return 0


def memory_used():
    return parse_vm_stat(run(['vm_stat']))


def cpu_percent():
    return parse_top_cpu(run(['top', '-l', '2', '-n', '0', '-s', '1']))


def load_average():
    return [round(x, 2) for x in os.getloadavg()]


def disk():
    # On APFS "/" is the read-only system volume; user data lives on the Data volume.
    path = '/System/Volumes/Data' if os.path.isdir('/System/Volumes/Data') else '/'
    du = shutil.disk_usage(path)
    return du.total, du.total - du.free


def volumes():
    """The startup disk, then each volume mounted in /Volumes (external disks, disk images, network shares), as
    {'name', 'path', 'total', 'free', 'ejectable'}."""
    total, used = disk()
    startup = {'name': 'Macintosh HD', 'path': '/', 'total': total, 'free': total - used, 'ejectable': False}
    found = []
    for name in sorted(os.listdir('/Volumes'), key=str.lower):
        path = os.path.join('/Volumes', name)
        if os.path.realpath(path) == '/':  # the startup disk's own name
            startup['name'] = name
        elif os.path.ismount(path):
            try:
                usage = shutil.disk_usage(path)
            except OSError:  # a share that just went away
                continue
            found.append({'name': name, 'path': path, 'total': usage.total, 'free': usage.free, 'ejectable': True})
    return [startup] + found


def battery():
    return parse_pmset(run(['pmset', '-g', 'batt']))


def network_bytes():
    return parse_netstat(run(['netstat', '-ibn']))


# Battery fields of Apple devices in system_profiler: one level, or one per earbud and the case for AirPods.
BATTERY_FIELDS = {'device_batteryLevelMain': 'main', 'device_batteryLevelLeft': 'left',
                  'device_batteryLevelRight': 'right', 'device_batteryLevelCase': 'case'}


def parse_bluetooth(text):
    """Connected Bluetooth devices as {'name', 'levels': {'main' or 'left', 'right', 'case': percent}}. Most
    non-Apple devices don't tell macOS their battery level, so their levels are empty."""
    devices = []
    for controller in json.loads(text).get('SPBluetoothDataType') or []:
        for entry in controller.get('device_connected') or []:
            for name, props in entry.items():
                levels = {}
                for field, part in BATTERY_FIELDS.items():
                    match = re.match(r'(\d+)%', str(props.get(field, '')))
                    if match:
                        levels[part] = int(match.group(1))
                devices.append({'name': name, 'levels': levels})
    return devices


def bluetooth_devices():
    return parse_bluetooth(run(['system_profiler', 'SPBluetoothDataType', '-json'], timeout=20))
