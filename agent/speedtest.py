"""Internet speed, measured on the computer when the iPad asks: never on its own, since a test uses a lot of data."""
from . import host
from .errors import ActionError
from .runs import LastRuns

_runs = LastRuns()


def status():
    return _runs.status('speed')


def run():
    return _runs.run('speed', host.system.speed_test, ActionError('A speed test is already running'))
