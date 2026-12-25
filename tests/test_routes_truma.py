"""
Heater schedules (routes_truma.py): checking what the page sends, which schedule runs when, and the
heater commands at a schedule's start and end.
"""

import json
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import routes_truma as rt  # noqa: E402

WEEKDAYS = {'days': [0, 1, 2, 3, 4], 'start': '06:30', 'end': '08:30', 'room': 21, 'on': True}
NIGHT = {'days': [5], 'start': '22:00', 'end': '02:00', 'room': 18, 'on': True}


class Helpers(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(rt.clean_schedules([dict(WEEKDAYS, days=[4, 0, 0], room=20.6)])[0]['days'], [0, 4])
        self.assertEqual(rt.clean_schedules([dict(WEEKDAYS, room=20.6)])[0]['room'], 21)
        self.assertTrue(rt.clean_schedules([dict(WEEKDAYS, on=None)])[0]['on'])
        for bad in ([dict(WEEKDAYS, days=[])], [dict(WEEKDAYS, days=[7])], [dict(WEEKDAYS, days=[True])],
                    [dict(WEEKDAYS, start='6:30')], [dict(WEEKDAYS, end='06:30')], [dict(WEEKDAYS, room=31)],
                    [dict(WEEKDAYS, room='21')], ['x'], [WEEKDAYS] * 9, {}):
            with self.assertRaises(ValueError):
                rt.clean_schedules(bad)

    def test_active(self):
        sc = rt.clean_schedules([WEEKDAYS, NIGHT, dict(WEEKDAYS, days=[6], on=False)])
        m = lambda hhmm: rt.minutes(hhmm)
        self.assertIs(rt.active_schedule(sc, 0, m('06:30')), sc[0])
        self.assertIsNone(rt.active_schedule(sc, 0, m('08:30')))
        self.assertIsNone(rt.active_schedule(sc, 5, m('07:00')))           # Saturday: not a weekday schedule
        self.assertIs(rt.active_schedule(sc, 5, m('23:00')), sc[1])        # Saturday night ...
        self.assertIs(rt.active_schedule(sc, 6, m('01:59')), sc[1])        # ... into Sunday morning
        self.assertIsNone(rt.active_schedule(sc, 6, m('02:00')))
        self.assertIsNone(rt.active_schedule(sc, 4, m('01:00')))           # Friday 01:00: Thursday has no night
        self.assertIsNone(rt.active_schedule(sc, 6, m('07:00')))           # Sunday's schedule is off


class Ticks(unittest.TestCase):
    def setUp(self):
        self.app = rt.TrumaRoutes()
        self.app.state_dir = tempfile.mkdtemp()
        self.sent = []
        self.app.send_sender_command = lambda c: (self.sent.append(c), (True, None, 200))[1]
        self.app.sender_section = lambda: {}
        self.app.dbus_dump = lambda name: {'/Hydro/Truma': '{"lin": "ok", "set": 19, "heat": 0, "fan": "eco"}'}
        self.app.notify_change = lambda name: None

    def test_start_and_end(self):
        with open(self.app.truma_sched_file(), 'w') as f:
            json.dump([WEEKDAYS], f)
        monday = time.mktime((2026, 12, 7, 7, 0, 0, 0, 0, -1))           # Monday 07:00
        real = self.app.truma_sched_active
        self.app.truma_sched_active = lambda now=None: real(monday)
        self.app.truma_sched_tick()
        self.app.truma_sched_tick()                                          # once per start, not every tick
        self.assertEqual(self.sent, ['truma set heat=on room=21 fan=eco'])   # through the heater job: heat, room, fan together
        self.assertEqual(self.app.truma_sched_view(), {'active': 1, 'until': '08:30', 'set': 21})
        self.app.truma_sched_active = lambda now=None: real(monday + 2 * 3600)
        self.app.truma_sched_tick()
        self.assertEqual(self.sent[-1], 'truma set heat=off room=19 fan=eco')
        self.app.truma_sched_tick()
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.app.truma_sched_view(), {'active': 0})

    def test_end_is_sent_again_when_the_heater_did_not_take_it(self):
        self.app._sch_running = 'x'
        self.app.truma_sched_active = lambda now=None: None
        self.app.truma_sched_tick()
        self.assertEqual(len(self.sent), 1)
        for n in (2, 3, 4, 5, 6):
            self.app._tjob.fail(0, 'no answer')
            self.app.truma_sched_tick()
            self.assertEqual(self.sent[-1], 'truma set heat=off room=19 fan=eco')
            self.assertEqual(len(self.sent), n)
        self.app._tjob.fail(0, 'no answer')
        self.app.truma_sched_tick()                                          # not for ever
        self.assertEqual(len(self.sent), 6)

    def test_no_retry_over_a_change_by_hand(self):
        self.app._sch_running = 'x'
        self.app.truma_sched_active = lambda now=None: None
        self.app.truma_sched_tick()
        self.app._tjob.fail(0, 'no answer')
        self.app.truma_change({'heat': True}, send_now=True)
        self.app.truma_sched_tick()
        self.assertEqual(self.sent[-1], 'truma set heat=on room=19 fan=eco')
        self.assertEqual(len(self.sent), 2)


if __name__ == '__main__':
    unittest.main()
