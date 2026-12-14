"""The backup Wi-Fi (phone hotspot) logic of the Pi: data/shared_drivers/backup_wifi.py."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'shared_drivers'))

import backup_wifi as bw  # noqa: E402


class ConnmanFileTests(unittest.TestCase):
    def test_file(self):
        text = bw.connman_config('Van phone', 'secret123')
        self.assertIn('[service_vanmods_backup]\n', text)
        self.assertIn('Type = wifi\n', text)
        self.assertIn('Name = Van phone\n', text)
        self.assertIn('Passphrase = secret123\n', text)

    def test_open_hotspot_has_no_passphrase(self):
        self.assertNotIn('Passphrase', bw.connman_config('Van phone', ''))

    def test_nothing_or_bad(self):
        self.assertIsNone(bw.connman_config('', 'secret123'))
        self.assertIsNone(bw.connman_config('Van\nphone', 'secret123'))
        self.assertIsNone(bw.connman_config('Van phone', 'short'))
        self.assertIsNone(bw.connman_config('x' * 33, 'secret123'))


class PiStepTests(unittest.TestCase):
    def test_gone_and_back_report(self):
        s = bw.new_state()
        self.assertEqual(bw.pi_step(s, 0, 'Starlink', 'Starlink', 'Phone', ['Starlink']), [])
        self.assertEqual(bw.pi_step(s, 30, None, 'Starlink', 'Phone', []), [])
        self.assertEqual(bw.pi_step(s, 200, 'Phone', 'Starlink', 'Phone', ['Phone']), ['gone'])
        self.assertTrue(bw.report(s, 200)['on'])
        self.assertFalse(bw.report(s, 200)['van_seen'])
        # the van Wi-Fi comes back: reported after REPORT_S, not before
        bw.pi_step(s, 300, 'Phone', 'Starlink', 'Phone', ['Phone', 'Starlink'])
        self.assertFalse(bw.report(s, 300 + bw.REPORT_S - 1)['van_seen'])
        self.assertTrue(bw.report(s, 300 + bw.REPORT_S)['van_seen'])
        # out of sight again: the count starts over
        bw.pi_step(s, 330, 'Phone', 'Starlink', 'Phone', ['Phone'])
        self.assertFalse(bw.report(s, 400)['van_seen'])
        # the phone switches the hotspot off: the Pi is back on the van Wi-Fi
        self.assertEqual(bw.pi_step(s, 500, 'Starlink', 'Starlink', 'Phone', ['Starlink']), ['back'])
        self.assertFalse(bw.report(s, 500)['on'])

    def test_moves_back_itself_after_back_s(self):
        s = bw.new_state()
        bw.pi_step(s, 0, 'Phone', 'Starlink', 'Phone', ['Phone'])
        self.assertEqual(bw.pi_step(s, 100, 'Phone', 'Starlink', 'Phone', ['Phone', 'Starlink']), [])
        self.assertEqual(bw.pi_step(s, 100 + bw.BACK_S - 30, 'Phone', 'Starlink', 'Phone', ['Phone', 'Starlink']), [])
        self.assertEqual(bw.pi_step(s, 100 + bw.BACK_S, 'Phone', 'Starlink', 'Phone', ['Phone', 'Starlink']), ['connect_van'])
        # not again at once when it did not work
        self.assertEqual(bw.pi_step(s, 130 + bw.BACK_S, 'Phone', 'Starlink', 'Phone', ['Phone', 'Starlink']), [])
        self.assertEqual(bw.pi_step(s, 100 + 2 * bw.BACK_S, 'Phone', 'Starlink', 'Phone', ['Phone', 'Starlink']), ['connect_van'])

    def test_no_backup_set(self):
        s = bw.new_state()
        self.assertEqual(bw.pi_step(s, 0, 'Phone', 'Starlink', '', ['Phone']), [])
        self.assertFalse(bw.report(s, 0)['on'])

    def test_learn_van(self):
        self.assertEqual(bw.learn_van('Starlink', 'Phone', None), 'Starlink')
        self.assertEqual(bw.learn_van('Phone', 'Phone', 'Starlink'), 'Starlink')
        self.assertEqual(bw.learn_van(None, 'Phone', 'Starlink'), 'Starlink')
        self.assertEqual(bw.learn_van('Campsite', 'Phone', 'Starlink'), 'Campsite')

    def test_current_network(self):
        self.assertEqual(bw.current_network([{'name': 'A', 'state': 'idle'}, {'name': 'B', 'state': 'online'}]), 'B')
        self.assertIsNone(bw.current_network([{'name': 'A', 'state': 'idle'}]))
        self.assertIsNone(bw.current_network(None))


class DeviceTests(unittest.TestCase):
    def test_needs_push(self):
        self.assertFalse(bw.needs_push(None, 'Phone', None, 0))          # old firmware: nothing to send
        self.assertFalse(bw.needs_push('Phone', 'Phone', None, 0))
        self.assertTrue(bw.needs_push('', 'Phone', None, 0))
        self.assertTrue(bw.needs_push('Old', 'Phone', None, 0))
        self.assertFalse(bw.needs_push('', 'Phone', 100, 100 + bw.PUSH_EVERY_S - 1))
        self.assertTrue(bw.needs_push('', 'Phone', 100, 100 + bw.PUSH_EVERY_S))
        self.assertTrue(bw.needs_push('Phone', '', None, 0))             # removed on the page
        self.assertFalse(bw.needs_push('', '', None, 0))

    def test_io_command(self):
        self.assertEqual(bw.io_command('Phone', 'secret123'), 'wifi backup Phone\tsecret123')
        self.assertEqual(bw.io_command('Phone', ''), 'wifi backup Phone')
        self.assertEqual(bw.io_command('', 'x'), 'wifi backup -')

    def test_device_status(self):
        self.assertEqual(bw.device_status(None, 'Phone'), 'old')
        self.assertEqual(bw.device_status('', 'Phone'), 'wait')
        self.assertEqual(bw.device_status('Phone', 'Phone'), 'ready')
        self.assertEqual(bw.device_status('Phone', 'Phone', True), 'on')
        self.assertEqual(bw.device_status('Phone', ''), 'off')


if __name__ == '__main__':
    unittest.main()
