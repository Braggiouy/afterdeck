import unittest

from agent import macos

TOP = """Processes: 512 total
CPU usage: 3.10% user, 5.20% sys, 91.70% idle
Processes: 512 total
CPU usage: 12.50% user, 7.50% sys, 80.00% idle
"""

VM_STAT = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               10000.
Pages active:                            200000.
Pages inactive:                          150000.
Pages wired down:                        100000.
Pages occupied by compressor:             50000.
"""

PMSET_BATTERY = """Now drawing from 'Battery Power'
 -InternalBattery-0 (id=1234)	85%; discharging; 3:20 remaining present: true
"""

PMSET_DESKTOP = "Now drawing from 'AC Power'\n"

NETSTAT = """Name       Mtu   Network       Address            Ipkts Ierrs     Ibytes    Opkts Oerrs     Obytes  Coll
lo0        16384 <Link#1>                         1000     0     500000     1000     0     500000     0
en0        1500  <Link#6>    aa:bb:cc:dd:ee:ff    5000     0    9000000     4000     0    1000000     0
en0        1500  192.168.1/24 192.168.1.5         5000     -    9000000     4000     -    1000000     -
utun0      1380  <Link#15>                         100     0      70000      100     0      70000     0
en1        1500  <Link#7>                           10     0       1000       20     0       2000     0
"""

PS = """  PID  %CPU %MEM COMM
    1   0.1  0.1 launchd
  321  25,5  2.0 Google Chrome Helper
  400   3.0  1.5 Spotify
  bad   x    y   junk
"""


class ParserTests(unittest.TestCase):
    def test_top_uses_last_sample(self):
        self.assertEqual(macos.parse_top_cpu(TOP), 20.0)
        self.assertIsNone(macos.parse_top_cpu('nothing'))

    def test_vm_stat_counts_active_wired_and_compressed(self):
        total = 16 * 1024 ** 3
        mem = macos.parse_vm_stat(VM_STAT, total)
        self.assertEqual(mem['used'], 350000 * 16384)
        self.assertEqual(mem['percent'], round(350000 * 16384 * 100.0 / total, 1))

    def test_pmset(self):
        self.assertEqual(macos.parse_pmset(PMSET_BATTERY),
                         {'percent': 85, 'state': 'discharging', 'remaining': '3:20'})
        self.assertIsNone(macos.parse_pmset(PMSET_DESKTOP))

    def test_netstat_sums_physical_interfaces_once(self):
        self.assertEqual(macos.parse_netstat(NETSTAT), (9001000, 1002000))

    def test_ps_sorts_by_cpu_and_handles_comma_decimals(self):
        rows = macos.parse_ps(PS, 2)
        self.assertEqual([r['name'] for r in rows], ['Google Chrome Helper', 'Spotify'])
        self.assertEqual(rows[0]['cpu'], 25.5)


if __name__ == '__main__':
    unittest.main()
