"""The one-line installer is valid shell."""
import os
import subprocess
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), '..', 'install.sh')


class InstallScriptTest(unittest.TestCase):
    def test_is_valid_posix_shell(self):
        subprocess.run(['sh', '-n', SCRIPT], check=True)

    def test_refuses_to_run_anywhere_but_a_mac(self):
        if os.uname().sysname == 'Darwin':
            self.skipTest('this is a Mac')
        result = subprocess.run(['sh', SCRIPT], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('runs on a Mac', result.stderr)
