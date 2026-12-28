"""The Mac's pointer and keyboard, driven from the iPad, through CoreGraphics events with ctypes.

macOS delivers these events only once the app running the agent is allowed under Privacy & Security › Accessibility.
"""
import ctypes
import functools

from ..errors import ActionError
from .system import privacy_pane

HID = 0  # kCGHIDEventTap: as if from the hardware
MOVED, LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP = 5, 1, 2, 3, 4
CLICK_STATE = 1  # kCGMouseEventClickState: 2 makes the click a double click
PIXELS = 0  # kCGScrollEventUnitPixel
UNICODE_CHUNK = 20  # the most UTF-16 units one key event carries
MAX_TEXT = 500
MAX_STEP = 2000  # pixels a single move or scroll may go
KEYS = {'return': 36, 'tab': 48, 'space': 49, 'delete': 51, 'escape': 53,
        'left': 123, 'right': 124, 'down': 125, 'up': 126}


class _Point(ctypes.Structure):
    _fields_ = [('x', ctypes.c_double), ('y', ctypes.c_double)]


class _Rect(ctypes.Structure):
    _fields_ = [('origin', _Point), ('width', ctypes.c_double), ('height', ctypes.c_double)]


@functools.lru_cache(maxsize=None)
def _frameworks():
    """CoreGraphics, ApplicationServices (for the Accessibility check) and CoreFoundation, loaded on first use."""
    cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    ax = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
    cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    p = ctypes.c_void_p
    cg.CGEventCreate.restype = p
    cg.CGEventCreate.argtypes = [p]
    cg.CGEventGetLocation.restype = _Point
    cg.CGEventGetLocation.argtypes = [p]
    cg.CGEventCreateMouseEvent.restype = p
    cg.CGEventCreateMouseEvent.argtypes = [p, ctypes.c_uint32, _Point, ctypes.c_uint32]
    cg.CGEventSetIntegerValueField.argtypes = [p, ctypes.c_uint32, ctypes.c_int64]
    cg.CGEventPost.argtypes = [ctypes.c_uint32, p]
    # The non-variadic form: ctypes can't pass variadic arguments reliably on Apple silicon.
    cg.CGEventCreateScrollWheelEvent2.restype = p
    cg.CGEventCreateScrollWheelEvent2.argtypes = [p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int32, ctypes.c_int32,
                                                  ctypes.c_int32]
    cg.CGEventCreateKeyboardEvent.restype = p
    cg.CGEventCreateKeyboardEvent.argtypes = [p, ctypes.c_uint16, ctypes.c_bool]
    cg.CGEventKeyboardSetUnicodeString.argtypes = [p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16)]
    cg.CGGetActiveDisplayList.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)]
    cg.CGDisplayBounds.restype = _Rect
    cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
    ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
    ax.AXIsProcessTrustedWithOptions.argtypes = [p]
    cf.CFDictionaryCreate.restype = p
    cf.CFDictionaryCreate.argtypes = [p, ctypes.POINTER(p), ctypes.POINTER(p), ctypes.c_long, p, p]
    cf.CFRelease.argtypes = [p]
    return cg, ax, cf


def _allowed():
    """Whether macOS lets the agent post events. The first time it doesn't, macOS offers to open the settings."""
    _, ax, cf = _frameworks()
    keys = (ctypes.c_void_p * 1)(ctypes.c_void_p.in_dll(ax, 'kAXTrustedCheckOptionPrompt').value)
    values = (ctypes.c_void_p * 1)(ctypes.c_void_p.in_dll(cf, 'kCFBooleanTrue').value)
    options = cf.CFDictionaryCreate(None, keys, values, 1,
                                    ctypes.addressof(ctypes.c_void_p.in_dll(cf, 'kCFTypeDictionaryKeyCallBacks')),
                                    ctypes.addressof(ctypes.c_void_p.in_dll(cf, 'kCFTypeDictionaryValueCallBacks')))
    try:
        return ax.AXIsProcessTrustedWithOptions(options)
    finally:
        cf.CFRelease(options)


def _post(event):
    cg, _, cf = _frameworks()
    cg.CGEventPost(HID, event)
    cf.CFRelease(event)


def _check():
    if not _allowed():
        raise ActionError('Allow the app that runs the agent (Terminal, or Python once installed) to control the Mac: {pane}',
                          pane=privacy_pane('Accessibility'))


def _step(value):
    """A move or scroll distance from the iPad, as a whole number of pixels within reason."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ActionError('Invalid distance')
    return int(max(-MAX_STEP, min(MAX_STEP, value)))


def _location():
    cg = _frameworks()[0]
    event = cg.CGEventCreate(None)
    try:
        return cg.CGEventGetLocation(event)
    finally:
        _frameworks()[2].CFRelease(event)


def _screens():
    """The box around every display, in the global coordinates the pointer moves in."""
    cg = _frameworks()[0]
    ids = (ctypes.c_uint32 * 16)()
    count = ctypes.c_uint32(0)
    cg.CGGetActiveDisplayList(16, ids, ctypes.byref(count))
    rects = [cg.CGDisplayBounds(ids[i]) for i in range(count.value)]
    return (min(r.origin.x for r in rects), min(r.origin.y for r in rects),
            max(r.origin.x + r.width for r in rects) - 1, max(r.origin.y + r.height for r in rects) - 1)


def move(dx, dy):
    _check()
    dx, dy = _step(dx), _step(dy)
    here = _location()
    left, top, right, bottom = _screens()
    to = _Point(max(left, min(right, here.x + dx)), max(top, min(bottom, here.y + dy)))
    _post(_frameworks()[0].CGEventCreateMouseEvent(None, MOVED, to, 0))


def click(button='left', count=1):
    """A click where the pointer is; count 2 is the second click of a double click."""
    if button not in ('left', 'right') or count not in (1, 2):
        raise ActionError('Unknown click')
    _check()
    cg = _frameworks()[0]
    down, up = (LEFT_DOWN, LEFT_UP) if button == 'left' else (RIGHT_DOWN, RIGHT_UP)
    here = _location()
    for kind in (down, up):
        event = cg.CGEventCreateMouseEvent(None, kind, here, 0 if button == 'left' else 1)
        cg.CGEventSetIntegerValueField(event, CLICK_STATE, count)
        _post(event)


def scroll(dx, dy):
    _check()
    _post(_frameworks()[0].CGEventCreateScrollWheelEvent2(None, PIXELS, 2, _step(dy), _step(dx), 0))


def _key_event(code, down, text=None):
    cg = _frameworks()[0]
    event = cg.CGEventCreateKeyboardEvent(None, code, down)
    if text:
        units = text.encode('utf-16-le')
        chars = (ctypes.c_uint16 * (len(units) // 2)).from_buffer_copy(units)
        cg.CGEventKeyboardSetUnicodeString(event, len(chars), chars)
    _post(event)


def _chunks(text):
    """The text in pieces of at most UNICODE_CHUNK UTF-16 units, never splitting a character."""
    piece = ''
    for char in text:
        if len((piece + char).encode('utf-16-le')) // 2 > UNICODE_CHUNK:
            yield piece
            piece = ''
        piece += char
    if piece:
        yield piece


def type_text(text):
    if not isinstance(text, str) or not text or len(text) > MAX_TEXT:
        raise ActionError('Invalid text')
    _check()
    for piece in _chunks(text):
        _key_event(0, True, piece)
        _key_event(0, False, piece)


def press(key):
    if key not in KEYS:
        raise ActionError('Unknown key')
    _check()
    _key_event(KEYS[key], True)
    _key_event(KEYS[key], False)
