"""
health.py: what needs attention, and when Telegram hears of it.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import health  # noqa: E402
from test_web_ui import AppTestCase, body_of  # noqa: E402


class Checks(unittest.TestCase):
    def test_all_good(self):
        self.assertEqual(health.checks([{'name': 'Fridge', 'kind': 'fridge', 'ok': True}],
                                       [{'name': 'fridge', 'enabled': True, 'state': 'up'}],
                                       {'disk': {'total_mb': 1000, 'used_mb': 100}, 'temp': 50}, {'now': False}), [])

    def test_each_problem(self):
        p = health.checks(
            devices=[{'name': 'Gas bottle', 'kind': 'gas', 'ok': False, 'ago': 900}],
            services=[{'name': 'fridge', 'enabled': True, 'state': 'down'}, {'name': 'web_ui', 'enabled': True, 'state': 'down'},
                      {'name': 'mopeka_standard', 'enabled': False, 'state': 'off'}],
            system={'disk': {'total_mb': 1000, 'used_mb': 980}, 'mem': {'total_mb': 100, 'used_mb': 95}, 'temp': 78.0},
            power={'now': False, 'since_boot': True}, restarts={'fridge': 4, 'gas': 1}, ms_rssi={'Van air': -85, 'Cab': -60})
        keys = [x['key'] for x in p]
        self.assertEqual(p[0]['level'], 'bad')                          # the worst first
        for k in ('dev:gas:Gas bottle', 'svc:fridge', 'rst:fridge', 'disk', 'mem', 'temp', 'rssi:Van air'):
            self.assertIn(k, keys)
        self.assertNotIn('volt', keys)                                  # the Pi's low voltage is not reported
        self.assertNotIn('svc:web_ui', keys)                            # this page answers, so it runs
        self.assertNotIn('rst:gas', keys)
        self.assertIn('15 min', next(x for x in p if x['key'].startswith('dev:'))['text'])

    def test_devices_get_time_after_a_start(self):
        dev = [{'name': 'Fridge', 'kind': 'fridge', 'ok': False}]
        self.assertEqual(health.checks(dev, uptime_s=30), [])
        self.assertEqual(len(health.checks(dev, uptime_s=600)), 1)


class TrackerTests(unittest.TestCase):
    def test_send_after_delay_once_then_all_clear(self):
        t = health.Tracker()
        p = [{'key': 'disk', 'level': 'warn', 'text': 'The SD card is 95 % full', 'fix': ''}]
        self.assertEqual(t.update(p, 0), ([], []))
        self.assertEqual(t.update(p, 200), ([], []))
        send, cleared = t.update(p, 301)
        self.assertEqual([x['key'] for x in send], ['disk'])
        self.assertEqual(t.update(p, 400), ([], []))                  # not again
        self.assertEqual(t.update([], 500), ([], ['The SD card is 95 % full']))
        self.assertEqual(t.update([], 600), ([], []))

    def test_a_short_problem_is_never_sent(self):
        t = health.Tracker()
        p = [{'key': 'temp', 'level': 'warn', 'text': 'hot', 'fix': ''}]
        t.update(p, 0)
        self.assertEqual(t.update([], 100), ([], []))
        self.assertEqual(t.update(p, 200), ([], []))                  # starts over

    def test_restarts_counted_by_pid(self):
        t = health.Tracker()
        for i, pid in enumerate([10, 10, 11, 12, 13]):
            r = t.note_services([{'name': 'fridge', 'pid': pid}], i * 60)
        self.assertEqual(r, {'fridge': 3})
        self.assertEqual(t.note_services([{'name': 'fridge', 'pid': 13}], 5000), {})


class Route(AppTestCase):
    def test_health_route(self):
        r = self.get('/api/health', query='fresh=1')
        self.assertEqual(r.status, 200)
        self.assertIsInstance(body_of(r)['problems'], list)
        self.assertEqual(self.get('/api/health', auth=False).status, 401)

    def test_tick_records_and_sends(self):
        sent = []
        self.app._notify_send = lambda key, text, cooldown: sent.append(text)
        self.app._notify_record = lambda text: None
        self.app.health_problems = lambda now=None: [{'key': 'temp', 'level': 'bad', 'text': 'The Pi is hot: 85 °C', 'fix': 'Air.'}]
        import time as _t
        real = _t.time
        try:
            now = [1000.0]
            _t.time = lambda: now[0]
            self.app.health_tick()
            now[0] += 400
            self.app.health_tick()
            self.app.health_problems = lambda now=None: []
            now[0] += 60
            self.app.health_tick()
        finally:
            _t.time = real
        self.assertEqual(len(sent), 2)
        self.assertIn('hot', sent[0])
        self.assertIn('Back to normal', sent[1])


if __name__ == '__main__':
    unittest.main()
