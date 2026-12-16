"""Dates and times on the Mac's own clock: the iPad's clock and time zone may be off, so it shows these as they are."""
import time
from datetime import datetime


def day(ts=None):
    """'2026-12-13' for a timestamp, or for now."""
    return datetime.fromtimestamp(time.time() if ts is None else ts).strftime('%Y-%m-%d')


def hhmm(ts=None):
    """'21:05' for a timestamp, or for now."""
    return datetime.fromtimestamp(time.time() if ts is None else ts).strftime('%H:%M')
