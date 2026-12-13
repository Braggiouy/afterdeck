import unittest

from agent.mac import stats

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

class ParserTests(unittest.TestCase):
    def test_top_uses_last_sample(self):
        self.assertEqual(stats.parse_top_cpu(TOP), 20.0)
        self.assertIsNone(stats.parse_top_cpu('nothing'))

    def test_vm_stat_counts_active_wired_and_compressed(self):
        self.assertEqual(stats.parse_vm_stat(VM_STAT), 350000 * 16384)

    def test_pmset(self):
        self.assertEqual(stats.parse_pmset(PMSET_BATTERY),
                         {'percent': 85, 'state': 'discharging', 'remaining': '3:20'})
        self.assertIsNone(stats.parse_pmset(PMSET_DESKTOP))

    def test_netstat_sums_physical_interfaces_once(self):
        self.assertEqual(stats.parse_netstat(NETSTAT), (9001000, 1002000))



if __name__ == '__main__':
    unittest.main()


class RemindersParseTest(unittest.TestCase):
    def test_line_breaks_and_tabs_stay_inside_one_reminder(self):
        from agent.mac import reminders
        out = 'Groceries\x1ex-apple-reminder://A1\x1fMilk\nand eggs\x1ex-apple-reminder://B2\x1fCall\tMum'
        self.assertEqual(reminders.parse_list(out), {'list': 'Groceries', 'items': [
            {'id': 'x-apple-reminder://A1', 'text': 'Milk\nand eggs'},
            {'id': 'x-apple-reminder://B2', 'text': 'Call\tMum'},
        ]})

    def test_ids_are_read_again_so_they_pair_with_the_names(self):
        from agent.mac import reminders
        script = reminders.LIST_SCRIPT
        self.assertEqual(script.count('id of (reminders of l whose completed is false)'), 2)
        self.assertLess(script.index('set names to'), script.rindex('id of (reminders of l whose completed is false)'))

    def test_an_empty_list_has_no_items(self):
        from agent.mac import reminders
        self.assertEqual(reminders.parse_list('Groceries'), {'list': 'Groceries', 'items': []})
