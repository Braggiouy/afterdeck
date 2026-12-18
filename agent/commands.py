"""Commands the owner lists in config.json ("commands": [{"name": ..., "run": ...}]), run on the computer when the iPad
asks. The iPad only names one: it can never add or change a command."""
import re
import subprocess

from . import host
from .errors import ActionError, CommandError
from .runs import LastRuns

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
        self.runs = LastRuns()

    def list(self):
        return {'commands': [dict(self.runs.status(name), name=name) for name in configured(self.config)]}

    def run(self, name):
        command = configured(self.config).get(name)
        if command is None:
            raise ActionError('No command named "{name}" in config.json', name=name or '')
        return self.runs.run(name, lambda: dict(execute(command), name=name),
                             ActionError('{name} is already running', name=name))


def execute(command):
    """A command's exit code and tidied output; a timeout or a failure to start leaves the code None."""
    try:
        code, output = host.system.run_command(command, TIMEOUT)
    except subprocess.TimeoutExpired:
        return {'code': None, 'output': '', 'stopped': True}
    except (CommandError, OSError) as e:
        return {'code': None, 'output': str(e), 'stopped': False}
    return {'code': code, 'output': tidy(output), 'stopped': False}
