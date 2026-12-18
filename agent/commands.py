"""Commands the owner lists in config.json ("commands": [{"name": ..., "run": ...}]), run on the computer when the iPad
asks. The iPad only names one: it can never add or change a command."""
import re
import subprocess
import threading
import time

from . import clock, host
from .errors import ActionError, CommandError

TIMEOUT = 30
MAX_OUTPUT = 8000  # characters kept from the end, where a log's result is
ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')


def configured(config):
    """The well-formed entries of config.json's "commands", in order, the first of each name."""
    found = {}
    for entry in config.get('commands') or []:
        if isinstance(entry, dict) and isinstance(entry.get('name'), str) and isinstance(entry.get('run'), str):
            name = entry['name'].strip()
            if name and entry['run'].strip():
                found.setdefault(name, entry['run'])
    return found


def tidy(output):
    """Output without terminal colour codes, cut to its last MAX_OUTPUT characters."""
    output = ANSI.sub('', output).rstrip()
    return output if len(output) <= MAX_OUTPUT else '…' + output[-MAX_OUTPUT:]


class Commands:
    def __init__(self, config):
        self.config = config
        self.results = {}  # name -> the last run's result
        self.running = set()
        self.lock = threading.Lock()

    def list(self):
        now = time.time()
        with self.lock:
            return {'commands': [dict(name=name, running=name in self.running, last=self._aged(self.results.get(name), now))
                                 for name in configured(self.config)]}

    @staticmethod
    def _aged(result, now):
        return dict(result, ago=int(now - result['time'])) if result else None

    def run(self, name):
        command = configured(self.config).get(name)
        if command is None:
            raise ActionError('No command named "{name}" in config.json', name=name or '')
        with self.lock:
            if name in self.running:
                raise ActionError('{name} is already running', name=name)
            self.running.add(name)
        started = time.time()
        stopped = False
        try:
            code, output = host.system.run_command(command, TIMEOUT)
        except subprocess.TimeoutExpired:
            code, output, stopped = None, '', True
        except (CommandError, OSError) as e:
            code, output = None, str(e)
        finally:
            with self.lock:
                self.running.discard(name)
        result = {'name': name, 'code': code, 'output': tidy(output), 'stopped': stopped, 'time': started,
                  'at': clock.hhmm(started), 'seconds': round(time.time() - started, 1)}
        with self.lock:
            self.results[name] = result
        return self._aged(result, time.time())
