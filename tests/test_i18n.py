"""Every English string the iPad shows has a Spanish translation."""
import glob
import os
import re
import unittest

from agent import weather

WEB = os.path.join(os.path.dirname(__file__), '..', 'web', 'js')
AGENT = os.path.join(os.path.dirname(__file__), '..', 'agent')
# A quoted string literal, quotes included: single or double.
STRING = r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
MARKED = re.compile(r'\bLD\.N\(' + STRING + r'\)')
# Settings labels and widget names are English source text that the form builder and widget lists translate.
SOURCE_FIELD = re.compile(r"\b(?:name|label|placeholder|footer): " + STRING)
# Fixed sets the iPad translates by value: weekday and month names, the Mac's battery states, ...
BY_VALUE = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday',
            'Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat',
            'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
            'November', 'December',
            'charging', 'discharging', 'charged', 'finishing charge', 'AC attached']
# The same in Spanish, so they need no entry.
SAME = {'Afterdeck', 'GitHub', 'WhatsApp', 'Mac', 'CPU', 'OK', '\u00B0C', '\u00B0F'}


def unquote(literal):
    """The text of a string literal matched by STRING."""
    text = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), literal[1:-1])
    return re.sub(r'\\(.)', r'\1', text)


def first_argument(source, start):
    """Source text of the first argument of the call whose '(' is at start."""
    depth, i, quote = 0, start, None
    while i < len(source):
        c = source[i]
        if quote:
            if c == '\\':
                i += 1
            elif c == quote:
                quote = None
        elif c in '\'"':
            quote = c
        elif c in '([{':
            depth += 1
        elif c in ')]}':
            depth -= 1
            if depth == 0:
                return source[start + 1:i]
        elif c == ',' and depth == 1:
            return source[start + 1:i]
        i += 1
    raise ValueError('Unclosed call')


def used_strings():
    found = set()
    for path in glob.glob(os.path.join(WEB, '*.js')) + glob.glob(os.path.join(WEB, 'widgets', '*.js')):
        if path.endswith('i18n.js'):
            continue
        with open(path, encoding='utf-8') as f:
            source = f.read()
        for call in re.finditer(r'\bLD\.t\(', source):
            found.update(unquote(s) for s in re.findall(STRING, first_argument(source, call.end() - 1)))
        found.update(unquote(s) for s in SOURCE_FIELD.findall(source) + MARKED.findall(source))
    return found


def agent_messages():
    """The English of every ActionError and NotFound the agent raises: the iPad words them with LD.errorText."""
    found = set()
    for path in glob.glob(os.path.join(AGENT, '**', '*.py'), recursive=True):
        with open(path, encoding='utf-8') as f:
            found.update(unquote(m) for m in re.findall(r'\b(?:ActionError|NotFound)\(\s*' + STRING, f.read()))
    return found


def privacy_panes():
    """Where to allow access, which the agent's errors pass as a value to translate."""
    from unittest import mock
    from agent.mac import system
    panes = set()
    for version in ('12.7', '15.1'):
        with mock.patch('platform.mac_ver', return_value=(version, '', '')):
            panes.update(system.privacy_pane(section) for section in ('Calendars', 'Files and Folders', 'Accessibility'))
    return panes


def spanish():
    with open(os.path.join(WEB, 'i18n', 'es.js'), encoding='utf-8') as f:
        source = f.read()
    return {unquote(k): unquote(v) for k, v in re.findall(STRING + r'\s*:\s*' + STRING, source)}


class SpanishTest(unittest.TestCase):
    def test_agent_messages_are_found(self):
        self.assertIn('No team called "{team}" in this league', agent_messages())
        self.assertIn("The Mac's clipboard is empty", agent_messages())

    def test_every_string_is_translated(self):
        wanted = used_strings() | set(BY_VALUE) | set(weather.WMO.values()) | {name for _, name in weather.AIR_BANDS} | agent_messages() | privacy_panes()
        missing = sorted(s for s in wanted - set(spanish()) - SAME if re.search('[A-Za-z]', s))
        self.assertEqual(missing, [], 'Add these to web/js/i18n/es.js')

    def test_placeholders_match(self):
        for english, translated in spanish().items():
            self.assertEqual(sorted(re.findall(r'\{\w+\}', english)), sorted(re.findall(r'\{\w+\}', translated)), english)


if __name__ == '__main__':
    unittest.main()
