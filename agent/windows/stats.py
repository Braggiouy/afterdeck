"""System stats from the Windows API through ctypes. Sizes are in bytes."""
import ctypes
import os
import shutil
import socket
import time
from ctypes import wintypes

from . import mac_only


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [('dwLength', wintypes.DWORD), ('dwMemoryLoad', wintypes.DWORD)] + \
               [(name, ctypes.c_uint64) for name in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile',
                                                    'ullTotalVirtual', 'ullAvailVirtual', 'ullAvailExtendedVirtual')]


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [('ACLineStatus', ctypes.c_ubyte), ('BatteryFlag', ctypes.c_ubyte), ('BatteryLifePercent', ctypes.c_ubyte),
                ('SystemStatusFlag', ctypes.c_ubyte), ('BatteryLifeTime', wintypes.DWORD),
                ('BatteryFullLifeTime', wintypes.DWORD)]


class MIB_IFROW(ctypes.Structure):
    _fields_ = [('wszName', ctypes.c_uint16 * 256), ('dwIndex', wintypes.DWORD), ('dwType', wintypes.DWORD),
                ('dwMtu', wintypes.DWORD), ('dwSpeed', wintypes.DWORD), ('dwPhysAddrLen', wintypes.DWORD),
                ('bPhysAddr', ctypes.c_ubyte * 8), ('dwAdminStatus', wintypes.DWORD), ('dwOperStatus', wintypes.DWORD),
                ('dwLastChange', wintypes.DWORD), ('dwInOctets', wintypes.DWORD), ('dwInUcastPkts', wintypes.DWORD),
                ('dwInNUcastPkts', wintypes.DWORD), ('dwInDiscards', wintypes.DWORD), ('dwInErrors', wintypes.DWORD),
                ('dwInUnknownProtos', wintypes.DWORD), ('dwOutOctets', wintypes.DWORD), ('dwOutUcastPkts', wintypes.DWORD),
                ('dwOutNUcastPkts', wintypes.DWORD), ('dwOutDiscards', wintypes.DWORD), ('dwOutErrors', wintypes.DWORD),
                ('dwOutQLen', wintypes.DWORD), ('dwDescrLen', wintypes.DWORD), ('bDescr', ctypes.c_ubyte * 256)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.UINT), ('dwTime', wintypes.DWORD)]


def busy_percent(idle, total):
    return round(100.0 * (total - idle) / total, 1) if total else None


def parse_power_status(ac_line, flag, percent, seconds_left):
    """The battery in the Mac's terms (percent, state, 'h:mm' remaining), or None without one."""
    if flag & 128 or percent == 255:  # no system battery, or its state is unknown
        return None
    state = 'charging' if flag & 8 else 'discharging' if ac_line == 0 else 'charged'
    remaining = None
    if ac_line == 0 and seconds_left != 0xFFFFFFFF:
        remaining = '%d:%02d' % (seconds_left // 3600, seconds_left // 60 % 60)
    return {'percent': percent, 'state': state, 'remaining': remaining}


PHYSICAL_TYPES = (6, 71)  # Ethernet and Wi-Fi


def sum_interfaces(rows):
    """Total (rx, tx) over Ethernet and Wi-Fi from (hardware address, type, rx, tx) rows. Windows lists an adapter
    again for each filter driver on it, so each address counts once."""
    adapters = {}
    for address, kind, rx, tx in rows:
        if kind in PHYSICAL_TYPES and address:
            adapters[address] = max(adapters.get(address, (0, 0)), (rx, tx))
    return sum(rx for rx, _ in adapters.values()), sum(tx for _, tx in adapters.values())


def idle_minutes():
    """Whole minutes since the last keyboard or mouse input."""
    info = LASTINPUTINFO(cbSize=ctypes.sizeof(LASTINPUTINFO))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        raise OSError('GetLastInputInfo failed')
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) % 2 ** 32) // 60000


def computer_name():
    return os.environ.get('COMPUTERNAME') or socket.gethostname()


def _memory():
    status = MEMORYSTATUSEX(dwLength=ctypes.sizeof(MEMORYSTATUSEX))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError('GlobalMemoryStatusEx failed')
    return status


def memory_total():
    return _memory().ullTotalPhys


def memory_used():
    status = _memory()
    return status.ullTotalPhys - status.ullAvailPhys


def _cpu_times():
    """(idle, total) time; the kernel time Windows reports includes the idle time."""
    idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        raise OSError('GetSystemTimes failed')
    idle, kernel, user = ((t.dwHighDateTime << 32) | t.dwLowDateTime for t in (idle, kernel, user))
    return idle, kernel + user


def cpu_percent():
    """CPU busy % over one second, like the Mac's two `top` samples."""
    idle1, total1 = _cpu_times()
    time.sleep(1)
    idle2, total2 = _cpu_times()
    return busy_percent(idle2 - idle1, total2 - total1)


def load_average():
    return None  # Windows has no load average


def disk():
    du = shutil.disk_usage(os.environ.get('SystemDrive', 'C:') + '\\')
    return du.total, du.total - du.free


def battery():
    status = SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        raise OSError('GetSystemPowerStatus failed')
    return parse_power_status(status.ACLineStatus, status.BatteryFlag, status.BatteryLifePercent, status.BatteryLifeTime)


def network_bytes():
    iphlpapi = ctypes.windll.iphlpapi
    size = wintypes.DWORD(0)
    iphlpapi.GetIfTable(None, ctypes.byref(size), False)
    table = ctypes.create_string_buffer(size.value)
    error = iphlpapi.GetIfTable(table, ctypes.byref(size), False)
    if error:
        raise OSError(error, 'GetIfTable failed')
    count = wintypes.DWORD.from_buffer(table).value
    rows = (MIB_IFROW * count).from_buffer(table, ctypes.sizeof(wintypes.DWORD))
    return sum_interfaces((bytes(r.bPhysAddr[:r.dwPhysAddrLen]), r.dwType, r.dwInOctets, r.dwOutOctets) for r in rows)


def bluetooth_devices():
    """Windows has no simple way to read Bluetooth battery levels yet, so none are reported."""
    return []


volumes = mac_only
