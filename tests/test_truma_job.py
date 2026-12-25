"""The heater job (truma_job.py, routes_truma.py): taps collected into one command, followed step by step until the
heater shows it, the same on every page, and timed for the response-time tool."""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import fake_van  # noqa: E402
import test_web_ui as T  # noqa: E402
import truma_job as tj  # noqa: E402

HEATER = {'lin': 'ok', 'heat': 1, 'set': 21, 'fan': 'eco', 'water': 'off', 'pend': 0,
          'tr': {'id': 4, 'merged': 0, 'res': 'ok', 'st': [100, 200, 300, 400], 'age': 50000}}


class Pure(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(tj.clean({'heat': 'on', 'room': '22'}), {'heat': True, 'room': 22})
        self.assertEqual(tj.clean({'preset': 'warmup'}), {'heat': True, 'room': 23, 'fan': 'high'})
        self.assertEqual(tj.clean({'preset': 'off'}), {'heat': False, 'water': 'off'})
        for bad in ({}, {'room': '40'}, {'water': 'lava'}, {'preset': 'sauna'}, {'heat': 'maybe'}):
            with self.assertRaises(ValueError):
                tj.clean(bad)

    def test_taps_collected_into_one_command(self):
        j = tj.TrumaJob(0.0, HEATER)
        j.add({'room': 22}, 0.0)
        j.add({'room': 23}, 0.3)
        self.assertFalse(j.due(0.5))                         # still tapping
        self.assertTrue(j.due(0.95))
        self.assertEqual(j.command(), 'truma set heat=on room=23 fan=eco')   # heat, room, fan always together
        j.add({'water': 'eco'}, 1.0)
        self.assertEqual(j.command(), 'truma set heat=on room=23 fan=eco water=eco')

    def test_steps_until_the_heater_shows_it(self):
        j = tj.TrumaJob(0.0, HEATER)
        j.add({'room': 22}, 0.0)
        j.sent(1.0)
        self.assertEqual(j.stage, 'board')
        j.board_answer('ok truma heat=on room=22 fan=eco', 1.4)
        self.assertEqual(j.stage, 'cp_plus')
        self.assertIn('Waiting for the CP plus', j.text(5.0))
        # the board's trace of this change: CP plus asked after 1 s, fetched after 9 s, took it after 9.2 s
        d = dict(HEATER, pend=1, tr={'id': 5, 'merged': 0, 'res': 'ok', 'st': [1000, 9000, 9200, 0], 'age': 9300})
        j.heater(d, 10.7)
        self.assertEqual(j.stage, 'accepted')
        self.assertAlmostEqual(j.at['fetched'], 10.4, places=1)
        self.assertEqual(j.stage, 'accepted')
        j.heater(dict(d, set=22, pend=0), 12.0)
        self.assertEqual(j.stage, 'confirmed')
        self.assertEqual(j.at['shown'], 12.0)
        r = j.record(1000)
        self.assertEqual((r['result'], r['total'], r['cmd']), ('ok', 12.0, 'truma set heat=on room=22 fan=eco'))
        s = tj.summary([r])
        self.assertEqual(s['steps']['pi']['median'], 1.0)
        self.assertAlmostEqual(s['steps']['fetched']['median'], 10.4 - j.at['asked'], places=1)

    def test_no_fan_level_without_heating(self):
        self.assertTrue(tj.shows({'heat': False, 'fan': 'high'}, {'heat': 0, 'fan': 'eco'}))
        self.assertFalse(tj.shows({'heat': True, 'fan': 'high'}, {'heat': 1, 'fan': 'eco'}))

    def test_an_old_trace_is_not_this_change(self):
        j = tj.TrumaJob(0.0, HEATER)
        j.add({'room': 22}, 0.0)
        j.sent(1.0)
        j.board_answer('ok truma', 1.2)
        j.heater(HEATER, 2.0)                                 # trace 4: from before; set still 21
        self.assertEqual((j.stage, 'accepted' in j.at), ('cp_plus', False))

    def test_failures_name_the_step(self):
        j = tj.TrumaJob(0.0, HEATER)
        j.add({'room': 22}, 0.0)
        j.sent(1.0, False, 'the water driver did not answer')
        self.assertEqual((j.stage, j.why), ('failed', 'the water driver did not answer'))
        j = tj.TrumaJob(0.0, HEATER)
        j.add({'room': 22}, 0.0)
        j.sent(1.0)
        j.tick(30.0)
        self.assertEqual(j.why, 'no answer from the I/O extension')
        j = tj.TrumaJob(0.0, HEATER)
        j.add({'room': 22}, 0.0)
        j.sent(1.0)
        j.board_answer('ok truma', 1.1)
        j.heater(dict(HEATER, tr={'id': 5, 'res': 'refused', 'code': 2, 'st': [10, 20, 0, 0], 'age': 100}), 2.0)
        self.assertEqual(j.why, 'the CP plus refused it (code 2)')
        j = tj.TrumaJob(0.0, HEATER)
        j.add({'room': 22}, 0.0)
        j.sent(1.0)
        j.board_answer('ok truma', 1.1)
        j.tick(200.0)
        self.assertIn('never fetched', j.why)

    def test_old_firmware_without_trace(self):
        old = {k: v for k, v in HEATER.items() if k != 'tr'}
        j = tj.TrumaJob(0.0, old)
        j.add({'heat': False}, 0.0)
        j.sent(1.0)
        j.board_answer('ok truma', 1.1)
        j.heater(dict(old, heat=0, pend=1), 5.0)             # still on its way
        self.assertEqual(j.stage, 'cp_plus')
        j.heater(dict(old, heat=0), 9.0)
        self.assertEqual(j.stage, 'confirmed')


class OnThePageServer(T.AppTestCase):
    """POST /api/truma on the test van, whose CP plus takes its time."""

    def setUp(self):
        T.AppTestCase.setUp(self)
        self.van = fake_van.seed(self.app)
        self.t = [1000.0]
        self.van.clock = lambda: self.t[0]
        self.van.cp_delay = 20.0
        self.app.poll_dumps()

    def step(self, s):
        self.t[0] += s
        self.app._dumps.clear()
        self.app.poll_dumps()
        self.app.truma_job_tick(now=self.t[0])

    def test_one_command_and_every_page_sees_the_same(self):
        sent = []
        real = self.app.send_sender_command
        self.app.send_sender_command = lambda c: (sent.append(c), real(c))[1]
        self.app.truma_change({'room': 22}, now=self.t[0])
        self.app.truma_change({'room': 23}, now=self.t[0] + 0.2)
        self.assertEqual(sent, [])
        self.step(1.0)
        self.assertEqual(sent, ['truma set heat=on room=23 fan=eco'])
        want = T.body_of(self.get('/api/dashboard'))['truma']['want']
        other = T.body_of(self.get('/api/state'))['truma_want']                  # the dashboard and the mods page
        self.assertEqual(dict(want, since=None, text=None), dict(other, since=None, text=None))
        self.assertEqual(want['values'], {'room': 23})
        self.step(0.5)
        self.assertEqual(self.app._tjob.stage, 'cp_plus')
        for _ in range(8):
            self.step(2.0)
        self.assertEqual(self.app._tjob.stage, 'cp_plus')     # 17 s: the CP plus has not fetched it yet
        for _ in range(4):
            self.step(2.0)
        self.assertEqual(self.app._tjob.stage, 'confirmed')
        self.assertEqual(self.van.heat['set'], 23)
        rows = T.body_of(self.get('/api/truma_timing'))
        self.assertEqual(rows['rows'][0]['result'], 'ok')
        self.assertGreater(rows['rows'][0]['steps']['fetched'], 10)
        self.assertIn('fetched', rows['summary']['steps'])
        self.assertEqual(rows['poll']['avg'], 950)

    def test_route(self):
        self.assertEqual(self.post('/api/truma', {'room': '99'}).status, 400)
        self.assertEqual(self.post('/api/truma', {'room': '22'}, auth=False).status, 401)
        self.assertEqual(self.post('/api/truma', {'room': '22'}, csrf=False).status, 403)
        r = T.body_of(self.post('/api/truma', {'preset': 'night'}))
        self.assertEqual(r['want']['values'], {'heat': True, 'room': 17, 'fan': 'eco'})
        self.assertEqual(r['want']['stage'], 'sending')
        ui = T.body_of(self.get('/api/dashboard'))['truma']['ui']
        self.assertEqual([p['key'] for p in ui['presets']], [p['key'] for p in tj.PRESETS])

    def test_measure_now_sends_what_the_heater_has(self):
        sent = []
        real = self.app.send_sender_command
        self.app.send_sender_command = lambda c: (sent.append(c), real(c))[1]
        self.assertTrue(T.body_of(self.post('/api/truma', {'test': '1'}))['ok'])
        self.assertEqual(sent, ['truma set heat=on room=21 fan=eco'])

    def test_refused(self):
        self.van.cp_refuse = True
        self.van.cp_delay = 2.0
        self.app.truma_change({'room': 22}, send_now=True, now=self.t[0])
        for _ in range(4):
            self.step(1.0)
        self.assertEqual(self.app._tjob.why, 'the CP plus refused it (code 2)')
        self.assertEqual(self.app.truma_timing()[0]['result'], 'failed')


class LinGaps(unittest.TestCase):
    """Heater off: the CP plus talks every ~15 s; firmware 5.20 says "LIN silent" after 10 s. Not a loss."""

    def test_a_short_gap_stays_live(self):
        d, ok = tj.ride_gap({'lin': 'ok', 'room': 9.5}, 100.0, None)
        self.assertEqual(ok, 100.0)
        d, ok = tj.ride_gap({'lin': 'LIN silent', 'room': 9.5}, 115.0, ok)
        self.assertEqual((d['lin'], d['lin_board'], ok), ('ok', 'LIN silent', 100.0))
        d, ok = tj.ride_gap({'lin': 'LIN silent'}, 161.0, ok)
        self.assertEqual(d['lin'], 'LIN silent')                    # a minute without the CP plus: lost

    def test_other_states_and_no_history_pass_through(self):
        self.assertEqual(tj.ride_gap({'lin': 'LIN silent'}, 5.0, None)[0]['lin'], 'LIN silent')
        self.assertEqual(tj.ride_gap({'lin': 'no LIN data yet'}, 5.0, 4.0)[0]['lin'], 'no LIN data yet')

    def test_the_water_driver_publishes_a_gap_as_live(self):
        import esp32_hydro_tank as eh
        drv = eh.Esp32HydroDriver.__new__(eh.Esp32HydroDriver)
        drv.tank, drv.heater, drv._truma_last, drv._truma_ok_at = {}, None, (None, 0.0), None
        drv.truma_log = type('L', (), {'write': lambda *a: None})()
        drv.WIFI_RAW_EVERY_S = 60
        drv._truma_seen({'lin': 'ok', 'room': 9.5})
        drv._truma_seen({'lin': 'LIN silent', 'room': 9.5})
        self.assertEqual(json.loads(drv.tank['/Hydro/Truma'])['lin'], 'ok')


class SameOnTheBoardPage(unittest.TestCase):
    def test_board_page_offers_the_same_rows_and_labels(self):
        with open(os.path.join(HERE, '..', 'firmware', 'io_board', 'web_page.h'), encoding='utf-8') as f:
            page = f.read()
        self.assertIn('const THS=[%s];' % ','.join(str(n) for n in tj.HEAT_STEPS), page)
        for _, label in tj.WATER_LABELS + tj.FAN_LABELS:
            self.assertTrue("'%s'" % label in page, 'board page lacks ' + label)
        for name in ('dashboard.html', 'index.html'):
            with open(os.path.join(HERE, '..', 'data', 'shared_drivers', 'web', name), encoding='utf-8') as f:
                text = f.read()
            self.assertFalse('Comfort 21°' in text)     # the pages take the rows from the Pi
            self.assertIn('heat_steps', text)

if __name__ == '__main__':
    unittest.main()
