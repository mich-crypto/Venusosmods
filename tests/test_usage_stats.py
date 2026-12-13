"""
usage_stats.py: the usage ledger (energy, water, grey, gas per day), the energy outlook and the statistics.
"""

import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import usage_stats as us  # noqa: E402
from test_web_ui import AppTestCase, body_of  # noqa: E402

# a fixed local midnight, so the hours of the day are known
T0 = int(time.mktime((2026, 6, 1, 0, 0, 0, 0, 0, -1)))


def feed(led, start, minutes, **s):
    for m in range(minutes):
        led.add(start + m * 60, dict({'soc': 50.0, 'w': 0.0, 'solar_w': 0.0, 'alt_w': 0.0}, **s))


class Sample(unittest.TestCase):
    def test_from_dashboard(self):
        d = {'battery': {'soc': 80, 'w': -50.5, 'ttg': 3600},
             'sources': [{'kind': 'solar', 'w': 120}, {'kind': 'alternator', 'w': 0}, {'kind': 'solar', 'w': 30}],
             'tanks': [{'fluid': 'fresh', 'litres': 40, 'capacity': 100, 'level': 40},
                       {'fluid': 'waste', 'litres': 10, 'capacity': 80, 'level': 12.5},
                       {'fluid': 'lpg', 'litres': 5, 'level': 45, 'connected': True}]}
        s = us.sample_from_dashboard(d)
        self.assertEqual(s['solar_w'], 150)
        self.assertEqual((s['fresh_l'], s['grey_l'], s['gas_pct']), (40, 10, 45))
        self.assertIsNone(us.sample_from_dashboard({'battery': None}))


class LedgerTests(unittest.TestCase):
    def test_energy_per_day_and_hour(self):
        led = us.Ledger()
        feed(led, T0 + 10 * 3600, 61, w=-100.0, solar_w=200.0)          # 1 h discharging 100 W, sun 200 W
        d = led.days[us.day_key(T0)]
        self.assertAlmostEqual(d['out_wh'], 100.0, places=3)
        self.assertAlmostEqual(d['solar_wh'], 200.0, places=3)
        self.assertAlmostEqual(d['h'][10][0], -100.0, places=3)
        self.assertEqual(d['in_wh'], 0)

    def test_a_gap_is_not_energy(self):
        led = us.Ledger()
        led.add(T0, {'soc': 50, 'w': -100, 'solar_w': 0})
        led.add(T0 + 3600, {'soc': 40, 'w': -100, 'solar_w': 0})        # the Pi was off for an hour
        self.assertEqual(led.days[us.day_key(T0)]['out_wh'], 0)

    def test_water_counts_real_use_only(self):
        led = us.Ledger()
        levels = [80, 79.6, 80.2, 79.5, 78.5, 78.9, 77.0, 95.0, 94.0, 93.5]   # sloshing, use, a fill-up, use
        for i, l in enumerate(levels):
            led.add(T0 + 3600 + i * 60, {'soc': 50, 'w': 0, 'solar_w': 0, 'fresh_l': l})
        self.assertAlmostEqual(led.days[us.day_key(T0)]['water_l'], 3.0 + 1.5, places=3)

    def test_grey_and_gas(self):
        led = us.Ledger()
        for i, (g, p) in enumerate([(10, 50), (10.5, 49.5), (12, 48.8), (3, 48), (5, 80)]):  # emptied, new bottle
            led.add(T0 + 3600 + i * 60, {'soc': 50, 'w': 0, 'solar_w': 0, 'grey_l': g, 'gas_pct': p})
        d = led.days[us.day_key(T0)]
        self.assertAlmostEqual(d['grey_l'], 2.0 + 2.0, places=3)
        self.assertAlmostEqual(d['gas_pct'], 1.2, places=3)                # 50 -> 48.8; 48 is under the step

    def test_old_days_go(self):
        led = us.Ledger()
        led.add(T0, {'soc': 50, 'w': 0, 'solar_w': 0})
        led.add(T0 + 100 * 86400, {'soc': 50, 'w': 0, 'solar_w': 0})
        self.assertEqual(list(led.days), [us.day_key(T0 + 100 * 86400)])

    def test_save_and_load(self):
        led = us.Ledger()
        feed(led, T0, 5, w=-10.0)
        path = os.path.join(tempfile.mkdtemp(), 'usage.json')
        led.save(path)
        again = us.Ledger.load(path)
        self.assertEqual(again.days, led.days)
        self.assertEqual(us.Ledger.load(path + '.missing').days, {})


class OutlookTests(unittest.TestCase):
    def test_capacity_from_time_to_go(self):
        # 50 % left, 100 W out, 10 h to go: 1000 Wh is half, so 2000 Wh in all
        self.assertAlmostEqual(us.capacity_wh(us.Ledger(), 50, -100, 36000), 2000)
        self.assertIsNone(us.capacity_wh(us.Ledger(), 50, 20, None))

    def test_steady_drain(self):
        led = us.Ledger()
        for day in range(3):                         # three days of a steady 50 W drain
            feed(led, T0 + day * 86400, 24 * 60, w=-50.0, soc=60.0)
        now = T0 + 3 * 86400 + 20 * 3600              # 20:00, 12 h before the morning
        o = us.outlook(led, now, 60.0, -50.0, 0.6 * 2000 / 50 * 3600)   # 2000 Wh battery
        self.assertEqual(o['basis'], 'pattern')
        self.assertEqual(o['soc_morning'], 30)        # 12 h x 50 W = 600 Wh = 30 %
        self.assertEqual(time.localtime(o['morning']).tm_hour, us.MORNING_HOUR)

    def test_no_capacity_no_forecast(self):
        o = us.outlook(us.Ledger(), T0, 60.0, 10.0)
        self.assertIsNone(o['soc_morning'])
        self.assertIsNone(us.outlook(us.Ledger(), T0, None, None))

    def test_days_left(self):
        led = us.Ledger()
        feed(led, T0, 24 * 60, w=-100.0)
        o = us.outlook(led, T0 + 86400, 70.0, -100.0, 0.7 * 2400 / 100 * 3600)   # 2400 Wh, 2.4 kWh a day
        self.assertAlmostEqual(o['days_left'], 0.5, places=1)                     # 50 % of 2400 Wh


class StatsTests(unittest.TestCase):
    def test_summary_and_days_left(self):
        led = us.Ledger()
        for day in range(3):
            feed(led, T0 + day * 86400, 24 * 60, w=-40.0, solar_w=100.0)
            led.days[us.day_key(T0 + day * 86400)]['water_l'] = 20.0
        st = us.stats(led, T0 + 3 * 86400 + 600, {'fresh_l': 50.0, 'grey_l': 30.0, 'grey_cap': 80.0, 'gas_pct': 40.0})
        self.assertEqual(st['summary']['days'], 3)
        self.assertAlmostEqual(st['summary']['used_kwh'], 0.96, places=2)
        self.assertEqual(st['summary']['water_days'], 2.5)
        self.assertIsNone(st['summary']['grey_days'])         # no grey water added: no estimate

    def test_demo_is_believable(self):
        now = T0 + 20 * 86400
        st = us.stats(us.demo_ledger(now), now, {'fresh_l': 57.0, 'gas_pct': 46.0})
        self.assertGreaterEqual(st['summary']['days'], 12)
        self.assertTrue(0.5 < st['summary']['used_kwh'] < 5)
        self.assertTrue(st['summary']['water_l'] > 0)


class Route(AppTestCase):
    def test_usage_route(self):
        r = body_of(self.get('/api/usage'))
        self.assertTrue(r['ok'])
        self.assertIn('summary', r)
        self.assertEqual(self.get('/api/usage', auth=False).status, 401)

    def test_demo_usage(self):
        self.app.demo = True
        r = body_of(self.get('/api/usage'))
        self.assertGreater(len(r['rows']), 10)
        self.assertIsNotNone(r['outlook'])


if __name__ == '__main__':
    unittest.main()
