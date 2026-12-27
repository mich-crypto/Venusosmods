"""The alarm (security.py): modes, triggers, the iPhone, Telegram commands, the ARP frames."""
import os
import socket
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import security  # noqa: E402


class Clock(object):
    def __init__(self):
        self.t = 1000000.0

    def __call__(self):
        return self.t


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.file = os.path.join(tempfile.mkdtemp(), 'security.json')
        self.clock = Clock()

    def make(self, **cfg):
        return security.Security(self.file, cfg, clock=self.clock)

    def test_off_never_alarms(self):
        s = self.make()
        self.assertEqual(s.mode, 'off')
        self.assertFalse(s.armed())
        self.assertFalse(s.trigger('movement'))

    def test_on_alarms_until_disarmed_and_survives_a_restart(self):
        s = self.make()
        s.set_mode('on')
        self.assertTrue(s.trigger('engine'))
        self.assertFalse(s.trigger('movement'))             # already running
        self.assertEqual(self.make().alarm['reason'], 'engine')
        self.assertTrue(s.report_due())
        self.assertFalse(s.report_due())
        self.clock.t += 30
        self.assertTrue(s.report_due())
        self.assertTrue(s.disarm())
        self.assertEqual((s.mode, s.alarm), ('off', None))
        self.assertEqual(self.make().mode, 'off')

    def test_triggers_can_be_switched_off(self):
        s = self.make(trigger_engine='no')
        s.set_mode('on')
        self.assertFalse(s.trigger('engine'))
        self.assertTrue(s.trigger('movement'))

    def test_auto_arms_when_the_iphone_is_away(self):
        s = self.make(phone_mac='AA-BB-CC-DD-EE-FF', phone_away_min='10')
        s.set_mode('auto')
        self.assertEqual(s.phone_mac, 'aa:bb:cc:dd:ee:ff')
        self.assertIsNone(s.phone_away())                   # not searched yet: not armed
        self.assertFalse(s.armed())
        s.scanned(True, '192.168.1.40')
        self.assertFalse(s.armed())
        self.assertTrue(s.view()['phone_here'])
        self.clock.t += 9 * 60
        s.scanned(False)
        self.assertFalse(s.armed())                         # away for 9 minutes
        self.assertEqual((s.view()['phone_here'], s.view()['phone_away']), (False, False))
        self.assertIn('left the Wi-Fi', s.status_text())
        self.clock.t += 60
        self.assertTrue(s.armed())
        self.assertTrue(s.trigger('movement'))
        self.assertEqual(s.scanned(True), 'back')           # owner back: the alarm stops, auto stays
        self.assertEqual((s.mode, s.alarm, s.armed()), ('auto', None, False))

    def test_auto_with_bluetooth_only(self):
        s = self.make()                                     # no Wi-Fi address: the I/O extension knows the iPhone
        s.set_mode('auto')
        s.phone_ble = True
        s.scanned(True, how='bluetooth')
        self.assertEqual((s.armed(), s.view()['phone_how']), (False, 'bluetooth'))
        self.clock.t += 600
        s.scanned(False)
        self.assertTrue(s.armed())

    def test_position_from_owntracks(self):
        now = 1700000000
        p = security.parse_position({'_type': 'location', 'lat': 52.1, 'lon': 5.2, 'tst': now - 60, 'acc': 12, 'batt': 63}, now)
        self.assertEqual(p, {'lat': 52.1, 'lon': 5.2, 'time': now - 60, 'acc': 12, 'batt': 63})
        self.assertIsNone(security.parse_position({'_type': 'transition', 'lat': 1, 'lon': 2}, now))
        self.assertIsNone(security.parse_position([1], now))
        self.assertEqual(security.parse_position({'lat': '52.1', 'lon': '5.2'}, now)['time'], now)          # a Shortcut
        self.assertEqual(security.parse_position({'lat': 1, 'lon': 2, 'tst': now + 9999}, now)['time'], now)
        for bad in ({'lat': 91, 'lon': 1}, {'lat': 'nan', 'lon': 1}, {'lat': 1}, {'lat': None, 'lon': 2}):
            with self.assertRaises(ValueError):
                security.parse_position(dict(bad, _type='location'), now)
        f = os.path.join(os.path.dirname(self.file), 'pos.json')
        store = security.PhonePosition(f)
        self.assertTrue(store.put(p, now))
        self.assertFalse(store.put(dict(p, time=now - 600, lat=1), now))        # a late old one
        self.assertEqual(security.PhonePosition(f).pos, p)                      # after a restart
        self.assertTrue(store.put(dict(p, time=now - 9000), now - 9000))        # the clock was wrong before
        store.clear()
        self.assertIsNone(security.PhonePosition(f).pos)

    def test_log_of_coming_and_going(self):
        s = self.make()
        self.assertFalse(s.phone_track())                       # not set up
        s.phone_ble = True
        self.assertFalse(s.phone_track())                       # no search yet
        t0 = self.clock.t
        s.scanned(True, how='bluetooth')
        self.assertTrue(s.phone_track())
        self.assertFalse(s.phone_track())                       # still here: one entry
        self.clock.t += 60
        s.scanned(False)
        self.assertFalse(s.phone_track())                       # not seen for a moment: nothing
        self.clock.t += s.away_s
        self.assertTrue(s.phone_track())
        self.assertEqual(s.view()['phone_log'], [[int(t0), 'away'], [int(t0), 'here']])     # left = last seen
        again = self.make()                                      # the Pi restarted while it is away
        again.phone_ble = True
        again.scanned(False)
        self.assertFalse(again.phone_track())                   # not "came" because of the restart
        again.scanned(True)
        self.assertTrue(again.phone_track())
        self.assertEqual([w for _, w in again.view()['phone_log']], ['here', 'away', 'here'])

    def test_shortcuts_arrive_holds_until_leave(self):
        s = self.make(webhook_token='abc', webhook_hold_h='12', phone_away_min='10')
        s.set_mode('auto')
        self.assertTrue(s.phone_set())                      # Shortcuts alone is enough for Auto
        self.assertIsNone(s.phone_away())                   # nothing heard yet: not armed
        self.assertIsNone(s.webhook('arrive'))
        self.clock.t += 3 * 3600
        s.scanned(False)                                    # the iPhone sleeps: the Wi-Fi search misses it
        self.assertFalse(s.armed())
        v = s.view()
        self.assertEqual((v['phone_here'], v['webhook'], v['webhook_last']['event']), (True, True, 'arrive'))
        self.assertIn('in the van', s.status_text())
        self.assertFalse(self.make(webhook_token='abc').armed())   # the hold survives a restart of the page
        s.webhook('leave')
        self.assertFalse(s.armed())                         # the away time counts from "leave"
        self.clock.t += 600
        self.assertTrue(s.armed())
        self.assertTrue(s.trigger('movement'))
        self.assertEqual(s.webhook('arrive'), 'back')       # back: the alarm stops, auto stays
        self.assertEqual((s.mode, s.alarm, s.armed()), ('auto', None, False))
        self.assertRaises(ValueError, s.webhook, 'maybe')

    def test_shortcuts_hold_runs_out(self):
        s = self.make(webhook_token='abc', webhook_hold_h='1', phone_away_min='10')
        s.set_mode('auto')
        s.webhook('arrive')
        self.clock.t += 3600 + 9 * 60                       # the hold ran out 9 minutes ago
        self.assertFalse(s.armed())
        self.clock.t += 60
        self.assertTrue(s.armed())
        s = self.make(webhook_token='abc', webhook_hold_h='0', phone_away_min='10')
        s.webhook('arrive')                                 # 0 h: only the moment counts
        self.assertIsNone(s.hook_until)
        self.clock.t += 600
        self.assertTrue(s.phone_away())
        self.assertIsNone(self.make(webhook_hold_h='5').hook_until)   # no token: an old hold is ignored
        self.assertFalse(self.make(webhook_hold_h='5').phone_held())

    def test_auto_after_a_restart_counts_from_the_first_search(self):
        s = self.make(phone_mac='aa:bb:cc:dd:ee:ff')
        s.set_mode('auto')
        s.scanned(False)
        self.assertFalse(s.armed())
        self.clock.t += 600
        self.assertTrue(s.armed())

    def test_auto_without_a_phone_is_never_armed(self):
        s = self.make()
        s.set_mode('auto')
        s.scanned(False)
        self.assertFalse(s.armed())
        self.assertIn('iPhone not set up', s.status_text())

    def test_test_alarm_and_status(self):
        s = self.make()
        self.assertTrue(s.start('test'))
        self.assertIn('ALARM', s.status_text())
        self.assertEqual(s.view()['reason_text'], 'test')
        with self.assertRaises(ValueError):
            s.set_mode('maybe')

    def test_settings_are_clamped(self):
        s = self.make(phone_mac='nonsense', phone_away_min='1', interval_s='5000')
        self.assertEqual((s.phone_mac, s.away_s, s.interval_s), ('', 120, 600))
        s = self.make(interval_s='abc')
        self.assertEqual(s.interval_s, 30)

    def test_engine_started(self):
        prev, started = security.engine_started({}, [{'name': 'Orion', 'state': 0, 'mode': 1}])
        self.assertFalse(started)                           # the first look is not a start
        prev, started = security.engine_started(prev, [{'name': 'Orion', 'state': 3, 'mode': 1}])
        self.assertTrue(started)
        prev, started = security.engine_started(prev, [{'name': 'Orion', 'state': 4, 'mode': 1}])
        self.assertFalse(started)                           # still charging
        prev, started = security.engine_started({'Orion': (0, 4)}, [{'name': 'Orion', 'state': 3, 'mode': 4}])
        self.assertFalse(started)                           # switched off by the user


class CodeAndFenceTests(unittest.TestCase):
    def test_code(self):
        s = security.Security(os.path.join(tempfile.mkdtemp(), 's.json'), {})
        self.assertTrue(s.code_ok('123456'))
        self.assertFalse(s.code_ok('1234'))
        self.assertFalse(s.code_ok(None))
        self.assertTrue(s.code_ok(' 123456 '))
        self.assertTrue(s.view()['code_default'])
        s.configure({'disarm_code': '4711'})
        self.assertTrue(s.code_ok('4711'))
        self.assertFalse(s.code_ok('123456'))
        self.assertFalse(s.view()['code_default'])

    def test_van_moved(self):
        clock = Clock()
        s = security.Security(os.path.join(tempfile.mkdtemp(), 's.json'), {'fence_m': '300'}, clock=clock)
        self.assertFalse(s.moved({'lat': 52.0, 'lon': 5.0}))             # not armed
        s.set_mode('on')
        self.assertFalse(s.moved(None))
        self.assertFalse(s.moved({'lat': 52.0, 'lon': 5.0}))             # the spot is taken
        self.assertEqual(s.view()['arm_pos'], {'lat': 52.0, 'lon': 5.0})
        self.assertFalse(s.moved({'lat': 52.002, 'lon': 5.0}))           # 222 m
        self.assertTrue(s.moved({'lat': 52.003, 'lon': 5.0}))            # 334 m
        s.set_mode('off')
        self.assertIsNone(s.arm_pos)


class TelegramCommandTests(unittest.TestCase):
    def update(self, uid, text, chat=42, date=2000):
        return {'update_id': uid, 'message': {'chat': {'id': chat}, 'text': text, 'date': date}}

    def test_only_the_owner(self):
        updates = [self.update(5, 'disarm', chat=99), self.update(6, ' Disarm '), self.update(7, '/status@VanBot'), self.update(7, 'code'),
                   self.update(8, 'hello'), self.update(9, 'arm', date=10)]
        self.assertEqual(security.telegram_commands(updates, '42', newer_than=1000), (10, ['disarm', 'status', 'code']))
        self.assertEqual(security.telegram_commands([], '42'), (None, []))
        self.assertEqual(security.telegram_commands(None, '42'), (None, []))


class ArpTests(unittest.TestCase):
    def test_request_and_reply(self):
        me = bytes([2, 0, 0, 0, 0, 1])
        frame = security.arp_request(me, '192.168.1.2', '192.168.1.40')
        self.assertEqual(len(frame), 42)
        self.assertEqual(frame[:6], b'\xff' * 6)
        self.assertIsNone(security.parse_arp_reply(frame))  # a request, not a reply
        phone = bytes([0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff])
        reply = me + phone + b'\x08\x06' + b'\x00\x01\x08\x00\x06\x04\x00\x02' + phone + socket.inet_aton('192.168.1.40') \
            + me + socket.inet_aton('192.168.1.2')
        self.assertEqual(security.parse_arp_reply(reply), ('aa:bb:cc:dd:ee:ff', '192.168.1.40'))
        self.assertIsNone(security.parse_arp_reply(b'short'))

    def test_hosts(self):
        h = security.hosts('192.168.1.20', '255.255.255.0')
        self.assertEqual((len(h), h[0], h[-1]), (253, '192.168.1.1', '192.168.1.254'))
        self.assertNotIn('192.168.1.20', h)
        self.assertEqual(len(security.hosts('10.0.5.7', '255.0.0.0')), 253)   # big networks: only the /24

    def test_routes(self):
        text = ('Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n'
                'wlan0\t00000000\t0101A8C0\t0003\t0\t0\t0\t00000000\t0\t0\t0\n'
                'wlan0\t0001A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n')
        self.assertEqual(security._routes(text), [('wlan0', '192.168.1.0', '255.255.255.0')])



class ArmedFileTests(unittest.TestCase):
    def test_written_and_read(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'state', 'van_armed')
            self.assertFalse(security.read_armed(path))              # nothing written yet: not armed
            self.assertTrue(security.write_armed(True, path))
            self.assertTrue(security.read_armed(path))
            security.write_armed(False, path)
            self.assertFalse(security.read_armed(path))


if __name__ == '__main__':
    unittest.main()
