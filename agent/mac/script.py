"""AppleScript and JavaScript for Automation. Pass untrusted text as arguments (read with `on run argv`), never
inside the script."""
from ..process import run


def osascript(script, *args, timeout=10):
    return run(['osascript', '-e', script] + [str(a) for a in args], timeout).strip()


def jxa(script, *args, timeout=10):
    return run(['osascript', '-l', 'JavaScript', '-e', script] + [str(a) for a in args], timeout).strip()
