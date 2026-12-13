"""
rules.py: "when ... then ..." rules: checks, the margin against flicker, the timing and the sentences.
"""

import json
import os
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import rules as rl  # noqa: E402
from test_web_ui import AppTestCase, body_of  # noqa: E402

LOW = {'id': 'a1', 'when': {'what': 'soc', 'op': '<', 'value': 30}, 'for_min': 5,
       'then': {'do': 'switch', 'target': 'io:out2', 'value': 'off'}, 'undo': True}


class Validate(unittest.TestCase):
    def test_good(self):
        r, err = rl.validate(LOW)
        self.assertIsNone(err)
        self.assertEqual(r['when'], {'what': 'soc', 'op': '<', 'value': 30.0})
        self.assertTrue(r['undo'])

    def test_bad(self):
        for change, why in [({'when': {'what': 'nope'}}, 'unknown condition'),
                            ({'when': {'what': 'soc', 'op': '=', 'value': 3}}, 'below or above'),
                            ({'when': {'what': 'soc', 'op': '<', 'value': 'x'}}, 'number'),
                            ({'when': {'what': 'time', 'value': '25:00'}}, 'HH:MM'),
                            ({'then': {'do': 'switch', 'target': 'io:../x', 'value': 'on'}}, 'choose a switch'),
                            ({'then': {'do': 'switch', 'target': 'io:out2', 'value': 'maybe'}}, 'on or off'),
                            ({'then': {'do': 'heater', 'value': '45'}}, '5 - 30'),
                            ({'then': {'do': 'telegram', 'value': ''}}, 'message'),
                            ({'then': {'do': 'reboot'}}, 'unknown action'),
                            ({'for_min': 5000}, '1440')]:
            r, err = rl.validate(dict(LOW, **change))
            self.assertIsNone(r)
            self.assertIn(why, err)

    def test_telegram_has_no_undo_and_time_no_wait(self):
        r, _ = rl.validate({'when': {'what': 'time', 'value': '07:30'}, 'for_min': 9, 'undo': True,
                            'then': {'do': 'telegram', 'value': 'Good morning'}})
        self.assertEqual((r['for_min'], r['undo']), (0, False))

    def test_ids_are_unique(self):
        rules, err = rl.validate_all([LOW, LOW])
        self.assertEqual(len({r['id'] for r in rules}), 2)
        self.assertIn('up to', rl.validate_all([LOW] * 31)[1])


class Step(unittest.TestCase):
    def setUp(self):
        self.rules = rl.validate_all([LOW])[0]
        self.state = {}

    def run_at(self, t, soc):
        return [(r['id'], a['value'], why) for r, a, why in rl.step(self.rules, self.state, {'soc': soc}, t)]

    def test_waits_fires_once_and_undoes_past_the_margin(self):
        self.assertEqual(self.run_at(0, 29), [])
        self.assertEqual(self.run_at(200, 28), [])                    # not 5 minutes yet
        self.assertEqual(self.run_at(300, 28), [('a1', 'off', 'start')])
        self.assertEqual(self.run_at(400, 25), [])                    # once
        self.assertEqual(self.run_at(500, 31), [])                    # 31 is within the 3 % margin: still on
        self.assertEqual(self.run_at(600, 34), [('a1', 'on', 'undo')])
        self.assertEqual(self.run_at(700, 34), [])

    def test_a_short_dip_does_nothing(self):
        self.run_at(0, 29)
        self.run_at(100, 35)
        self.assertEqual(self.run_at(400, 29), [])                     # the clock started again at 400

    def test_unknown_values_keep_the_state(self):
        self.run_at(0, 29)
        self.assertEqual([x for x in rl.step(self.rules, self.state, {'soc': None}, 200)], [])
        self.assertEqual(self.run_at(300, 29), [('a1', 'off', 'start')])

    def test_disabled_and_removed(self):
        self.rules[0]['enabled'] = False
        self.assertEqual(self.run_at(0, 10), [])
        self.assertEqual(self.run_at(1000, 10), [])
        rl.step([], self.state, {}, 0)
        self.assertEqual(self.state, {})

    def test_inputs_time_and_moving(self):
        rules = rl.validate_all([{'when': {'what': 'input', 'value': 'Door', 'op': 'is'}, 'then': {'do': 'telegram', 'value': 'Door open'}},
                                 {'when': {'what': 'time', 'value': '07:30'}, 'then': {'do': 'heater', 'value': '20'}},
                                 {'when': {'what': 'moving', 'op': 'is'}, 'then': {'do': 'heater', 'value': 'off'}}])[0]
        st = {}
        got = rl.step(rules, st, {'inputs': {'Door': True}, 'time': '07:30', 'moving': True}, 0)
        self.assertEqual([a['value'] for _, a, _ in got], ['Door open', '20', 'off'])


class Values(unittest.TestCase):
    def test_from_dashboard(self):
        d = {'battery': {'soc': 55, 'v': 13.1}, 'air': [{'co2': 900, 'c': 21, 'connected': True}, {'co2': 1200, 'connected': True}],
             'tanks': [{'fluid': 'fresh', 'level': 40}, {'fluid': 'waste', 'level': 70}], 'level': {'moving': False},
             'inputs': [{'name': 'Door', 'on': True}], 'sources': [{'kind': 'solar', 'pv_w': 120}],
             'switches': [{'output': 'out1', 'name': 'Light'}],
             'vswitches': [{'service': 'com.victronenergy.switch.x', 'output': '1', 'name': 'Pump'}]}
        v = rl.values_from_dashboard(d, 0)
        self.assertEqual((v['soc'], v['co2'], v['grey_pct'], v['moving'], v['solar_w']), (55, 1200, 70, False, 120))
        self.assertEqual(v['inputs'], {'Door': True})
        self.assertEqual([t['id'] for t in rl.targets_from_dashboard(d)], ['io:out1', 'vs:com.victronenergy.switch.x|1'])

    def test_describe(self):
        r = rl.validate_all([LOW])[0][0]
        self.assertEqual(rl.describe(r, {'io:out2': 'Water pump'}),
                         'When battery below 30 % for 5 min → switch Water pump off (and back when it is over)')


class Routes(AppTestCase):
    def test_save_list_and_run(self):
        r = self.post('/api/rules', {'rules': urllib.parse.quote(json.dumps([LOW]))})
        self.assertEqual(r.status, 200, r.body)
        got = body_of(self.get('/api/rules'))
        self.assertEqual(len(got['rules']), 1)
        self.assertIn('battery below 30 %', got['rules'][0]['text'])
        self.assertIn('conditions', got['choices'])
        self.assertEqual(self.post('/api/rules', {'rules': '[{"when": {}}]'}).status, 400)
        self.assertEqual(self.post('/api/rules', {'rules': '[]'}, auth=False).status, 401)
        # the timer runs the action through the same checks as the page
        ran = []
        self.app.rule_run = lambda action: (ran.append(action), (True, ''))[1]
        self.app.usage_now = lambda: {'battery': {'soc': 10}}
        self.app.rules_tick(now=1000)
        self.app.rules_tick(now=1400)
        self.assertEqual(ran, [{'do': 'switch', 'target': 'io:out2', 'value': 'off'}])
        self.assertEqual(body_of(self.get('/api/rules'))['log'][0]['id'], 'a1')
        # rules survive a restart of the page
        self.app._rules = None
        self.assertEqual(len(self.app.rules_data()['rules']), 1)


if __name__ == '__main__':
    unittest.main()
