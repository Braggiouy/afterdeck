"""The PC itself: sound, clipboard, power, opening links and apps, its network, and starting at login."""
import contextlib
import ctypes
import os
import shutil
import socket
import struct
import sys
import uuid
from ctypes import wintypes

from ..errors import CommandError
from ..process import run
from . import mac_only
from .script import powershell

# --- Sound: Core Audio's IAudioEndpointVolume, called through its COM vtable ---------------------------------------


class GUID(ctypes.Structure):
    _fields_ = [('Data1', ctypes.c_uint32), ('Data2', ctypes.c_uint16), ('Data3', ctypes.c_uint16), ('Data4', ctypes.c_ubyte * 8)]


def _guid(text):
    return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


CLSID_DEVICE_ENUMERATOR = _guid('BCDE0395-E52F-467C-8E3D-C4579291692E')
IID_DEVICE_ENUMERATOR = _guid('A95664D2-9614-4F35-A746-DE8DB63617E6')
IID_ENDPOINT_VOLUME = _guid('5CDF2C82-841E-4546-9722-0CF74078229A')
CLSCTX_ALL = 23
SPEAKERS, MICROPHONE = 0, 1  # eRender, eCapture


def _method(obj, index, *argtypes, restype=None):
    """Method `index` of a COM object's vtable. With the default HRESULT result, a failure raises OSError."""
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype or ctypes.HRESULT, ctypes.c_void_p, *argtypes)(vtable[index])


def _release(obj):
    if obj:
        _method(obj, 2, restype=ctypes.c_ulong)(obj)


@contextlib.contextmanager
def _endpoint(flow):
    """The default speakers' or microphone's volume control."""
    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx(None, 0)  # every request has its own thread; a second call on one thread is harmless
    enumerator, device, volume = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    try:
        hr = ole32.CoCreateInstance(ctypes.byref(CLSID_DEVICE_ENUMERATOR), None, CLSCTX_ALL,
                                    ctypes.byref(IID_DEVICE_ENUMERATOR), ctypes.byref(enumerator))
        if hr < 0:
            raise OSError(hr, 'No audio devices')
        _method(enumerator, 4, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(
            enumerator, flow, 0, ctypes.byref(device))  # GetDefaultAudioEndpoint(flow, eConsole)
        _method(device, 3, ctypes.POINTER(GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            device, ctypes.byref(IID_ENDPOINT_VOLUME), CLSCTX_ALL, None, ctypes.byref(volume))  # Activate
        yield volume
    finally:
        for obj in (volume, device, enumerator):
            _release(obj)


def _read(flow):
    """(level 0-100, muted) of the speakers or microphone."""
    with _endpoint(flow) as volume:
        level, muted = ctypes.c_float(), wintypes.BOOL()
        _method(volume, 9, ctypes.POINTER(ctypes.c_float))(volume, ctypes.byref(level))  # GetMasterVolumeLevelScalar
        _method(volume, 15, ctypes.POINTER(wintypes.BOOL))(volume, ctypes.byref(muted))  # GetMute
        return int(round(level.value * 100)), bool(muted.value)


def _set_mute(flow, muted):
    with _endpoint(flow) as volume:
        _method(volume, 14, wintypes.BOOL, ctypes.c_void_p)(volume, bool(muted), None)  # SetMute


def get_volume():
    level, muted = _read(SPEAKERS)
    try:
        mic, mic_muted = _read(MICROPHONE)
    except OSError:  # no microphone
        mic, mic_muted = None, False
    return {'level': level, 'muted': muted, 'mic': mic, 'micMuted': mic_muted}


def set_volume(level=None, muted=None):
    if level is not None:
        with _endpoint(SPEAKERS) as volume:
            _method(volume, 7, ctypes.c_float, ctypes.c_void_p)(volume, level / 100.0, None)  # SetMasterVolumeLevelScalar
    if muted is not None:
        _set_mute(SPEAKERS, muted)


def set_mic(muted):
    """Windows has a real microphone mute, so the level is left alone."""
    _set_mute(MICROPHONE, muted)


def clipboard_text():
    return powershell('Get-Clipboard -Raw')


def set_clipboard_text(text):
    powershell('Set-Clipboard -Value $argv[0]', text)


# --- Power -----------------------------------------------------------------

def lock_screen():
    ctypes.windll.user32.LockWorkStation()


def display_sleep():
    HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, OFF = 0xFFFF, 0x0112, 0xF170, 2
    ctypes.windll.user32.PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, OFF)


def system_sleep():
    # Hibernates instead when hibernation is turned on: that is how Windows reads this call.
    ctypes.windll.powrprof.SetSuspendState(False, False, False)


# --- Opening links and apps (already checked by the caller) ----------------

def open_url(url):
    os.startfile(url)


# Start menu names ("Spotify", "Microsoft Teams") cover Store apps too, which have no .exe to start.
OPEN_APP = '''
$app = Get-StartApps | Where-Object { $_.Name -eq $argv[0] } | Select-Object -First 1
if (-not $app) { [Console]::Error.WriteLine('No app named ' + $argv[0] + ' in the Start menu'); exit 1 }
Start-Process ('shell:AppsFolder\\' + $app.AppID)
'''


def open_app(name):
    powershell(OPEN_APP, name)


def open_whatsapp(digits=None):
    os.startfile('whatsapp://send?phone=' + digits if digits else 'whatsapp:')


# --- Network and name ------------------------------------------------------

def format_mac(address):
    return ':'.join('%02x' % b for b in address)


def router_address():
    """The router's MAC address, e.g. '12:34:56:78:9a:bc', or None when offline. The router is the next hop on the
    route to a public address."""
    iphlpapi = ctypes.windll.iphlpapi
    route = (ctypes.c_uint32 * 14)()  # MIB_IPFORWARDROW; the next hop is its 4th field
    public = struct.unpack('<I', socket.inet_aton('8.8.8.8'))[0]
    if iphlpapi.GetBestRoute(public, 0, route) or not route[3]:
        return None
    address, length = (ctypes.c_ubyte * 8)(), wintypes.ULONG(8)
    if iphlpapi.SendARP(route[3], 0, address, ctypes.byref(length)):
        return None
    return format_mac(address[:length.value])


# Windows has no OpenSSL of its own; Git for Windows brings one (mingw64's is a plain Windows program).
GIT_FOLDERS = [os.path.join(os.environ.get('ProgramFiles', ''), 'Git'),
               os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Git')]  # installed for everyone, or just you
OPENSSL_PATHS = [os.path.join(git, sub, 'bin', 'openssl.exe') for git in GIT_FOLDERS for sub in ('mingw64', 'usr')]


def openssl():
    found = shutil.which('openssl') or next((p for p in OPENSSL_PATHS if os.path.isfile(p)), None)
    if not found:
        raise CommandError('HTTPS needs OpenSSL: install Git for Windows (git-scm.com), which includes it')
    return found


def local_name():
    # Windows doesn't reliably answer for its .local name, so the iPad uses the IP address.
    return None


# --- Starting at login: a Task Scheduler task that runs a hidden Python ----

TASK = 'Afterdeck'
LAUNCHER = '''import os, runpy, sys
os.chdir(%(root)r)
sys.path.insert(0, %(root)r)
os.environ['AFTERDECK_HOME'] = %(home)r
sys.stdout = sys.stderr = open(%(log)r, 'a', buffering=1, encoding='utf-8')
runpy.run_module('agent', run_name='__main__')
'''


def install(home, root):
    os.makedirs(home, exist_ok=True)
    log = os.path.join(home, 'agent.log')
    launcher = os.path.join(home, 'start-agent.pyw')
    with open(launcher, 'w', encoding='utf-8') as f:
        f.write(LAUNCHER % {'root': root, 'home': home, 'log': log})
    pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    try:
        run(['schtasks', '/Create', '/F', '/TN', TASK, '/SC', 'ONLOGON', '/RL', 'LIMITED',
             '/TR', '"%s" "%s"' % (pythonw, launcher)])
        run(['schtasks', '/Run', '/TN', TASK])
    except CommandError as e:
        sys.exit('Could not add the login task: %s' % e)
    print('Installed: the agent now starts when you sign in to Windows. Log: %s' % log)


def uninstall():
    try:
        run(['schtasks', '/Delete', '/F', '/TN', TASK])
    except CommandError:
        pass
    print('Uninstalled the login task.')


# --- Not on Windows yet (their permissions are in UNSUPPORTED) ---------------

stay_awake = run_command = speed_test = dark_mode = set_dark_mode = backup_status = start_backup = screenshot = mac_only
open_file = reveal = eject = resize_photo = privacy_pane = mac_only
