"""The Mac's sound outputs (speakers, headphones, AirPlay...) and which one plays, through CoreAudio with ctypes."""
import ctypes
import functools
import struct

from ..errors import CommandError, NotFound

SYSTEM = 1  # kAudioObjectSystemObject
UTF8 = 0x08000100  # kCFStringEncodingUTF8
# What the Sound settings show for each kind of connection, as an icon name the iPad knows.
KINDS = {'blue': 'headphones', 'blea': 'headphones', 'airp': 'airplay', 'hdmi': 'display', 'dprt': 'display',
         'thun': 'display'}


@functools.lru_cache(maxsize=None)
def _frameworks():
    """CoreAudio and CoreFoundation, loaded on first use."""
    audio = ctypes.CDLL('/System/Library/Frameworks/CoreAudio.framework/CoreAudio')
    cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    return audio, cf


def _code(text):
    return struct.unpack('>I', text.encode())[0]


class _Address(ctypes.Structure):
    _fields_ = [('selector', ctypes.c_uint32), ('scope', ctypes.c_uint32), ('element', ctypes.c_uint32)]


def _address(selector, scope='glob'):
    return ctypes.byref(_Address(_code(selector), _code(scope), 0))


def _size(obj, selector, scope='glob'):
    size = ctypes.c_uint32(0)
    if _frameworks()[0].AudioObjectGetPropertyDataSize(obj, _address(selector, scope), 0, None, ctypes.byref(size)):
        return 0
    return size.value


def _get(obj, selector, ctype, scope='glob'):
    value = ctype()
    size = ctypes.c_uint32(ctypes.sizeof(value))
    if _frameworks()[0].AudioObjectGetPropertyData(obj, _address(selector, scope), 0, None, ctypes.byref(size), ctypes.byref(value)):
        return None
    return value


def _string(obj, selector):
    ref = _get(obj, selector, ctypes.c_void_p)
    if ref is None or not ref.value:
        return None
    buf = ctypes.create_string_buffer(1024)
    ok = _frameworks()[1].CFStringGetCString(ref.value, buf, len(buf), UTF8)
    _frameworks()[1].CFRelease(ref.value)
    return buf.value.decode() if ok else None


def _devices():
    count = _size(SYSTEM, 'dev#') // 4
    ids = (ctypes.c_uint32 * count)()
    size = ctypes.c_uint32(ctypes.sizeof(ids))
    _frameworks()[0].AudioObjectGetPropertyData(SYSTEM, _address('dev#'), 0, None, ctypes.byref(size), ids)
    return list(ids)[:size.value // 4]


def _default():
    found = _get(SYSTEM, 'dOut', ctypes.c_uint32)
    return found.value if found else None


def _is_output(device):
    """Plays sound and may be chosen for it, as in the Sound settings: apps' virtual devices (Zoom, Teams) may not."""
    chosen = _get(device, 'dflt', ctypes.c_uint32, 'outp')
    return _size(device, 'stm#', 'outp') > 0 and bool(chosen and chosen.value)


def outputs():
    """Every device that can play sound: its name, uid (stays the same across restarts), kind and whether it plays now."""
    current = _default()
    found = []
    for device in _devices():
        if not _is_output(device):
            continue
        transport = _get(device, 'tran', ctypes.c_uint32)
        kind = struct.pack('>I', transport.value).decode('latin-1') if transport else ''
        found.append({'name': _string(device, 'lnam') or '?', 'uid': _string(device, 'uid '),
                      'kind': KINDS.get(kind, 'speaker'), 'current': device == current})
    return {'outputs': found}


def set_output(uid):
    """Plays the Mac's sound on the output with this uid."""
    for device in _devices():
        if _is_output(device) and _string(device, 'uid ') == uid:
            value = ctypes.c_uint32(device)
            failed = _frameworks()[0].AudioObjectSetPropertyData(SYSTEM, _address('dOut'), 0, None, ctypes.sizeof(value),
                                                                 ctypes.byref(value))
            if failed or _default() != device:  # macOS can refuse without an error
                raise CommandError('The Mac could not switch its sound output')
            return
    raise NotFound('That sound output is no longer connected')
