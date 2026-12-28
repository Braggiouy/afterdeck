"""Running the computer's own command-line tools."""
import subprocess

from .errors import CommandError


def run(args, timeout=10, input=None, encoding=None):
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=input, encoding=encoding)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise CommandError(str(e))
    if proc.returncode != 0:
        raise CommandError((proc.stderr or proc.stdout).strip() or '%s failed' % args[0])
    return proc.stdout
