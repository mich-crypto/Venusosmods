"""
Parts set to "not used" on the I/O extension (firmware 5.26) and the micro sensors (1.0.21): the drivers leave
them out of Venus OS and restart when the set changes; names given on the board show in Venus OS. Runs on any PC.
"""

import configparser
import copy
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import io_board  # noqa: E402
import microsensor_link as ms  # noqa: E402
import venus_service  # noqa: E402
import web_ui  # noqa: E402
from io_board import IoBoardDriver  # noqa: E402
from test_io_board import IO, section  # noqa: E402


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = mock.patch.object(venus_service, 'UNUSED_DIR', self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)


class HelperTests(Folder):
    def test_unused_of(self):
        self.assertIsNone(venus_service.unused_of({'io': 1}))                 # older firmware: no list
        self.assertEqual(venus_service.unused_of({'unused': ['out2', 3]}), {'out2'})
        self.assertEqual(venus_service.unused_of({'io': {'unused': ['in3']}}), {'in3'})

    def test_saved_and_read_back(self):
        self.assertEqual(venus_service.read_unused('x'), frozenset())
        venus_service.save_unused('x', {'grey', 'truma'})
        self.assertEqual(venus_service.read_unused('x'), {'grey', 'truma'})

    def test_changed_only_on_a_new_set(self):
        self.assertFalse(venus_service.unused_changed('x', frozenset(), {'io': 1}))
        self.assertFalse(venus_service.unused_changed('x', frozenset(), {'unused': []}))
        self.assertTrue(venus_service.unused_changed('x', frozenset(), {'unused': ['in2']}))
        self.assertEqual(venus_service.read_unused('x'), {'in2'})

    def test_board_names(self):
        self.assertEqual(io_board.board_names(IO), {'out1': 'Light', 'out2': 'Output 2', 'in1': 'Gas alarm',
                                                    'in2': 'Door', 'in3': 'Input 3'})

    def test_micro_sensor_values_without_unused_parts(self):
        st = {'fw': '1.0.21', 'air': {'ok': True, 'co2': 700, 't': 21.0, 'rh': 50, 'level': 'good'}}
        t, extra = ms.drop_unused(ms.air_values(st), {'climate'})
        self.assertIsNone(t)
        self.assertIsNone(extra['/Humidity'])
        self.assertEqual(extra['/CO2'], 700)
        t, extra = ms.drop_unused(ms.air_values(st), {'co2'})
        self.assertEqual(t, 21.0)
        self.assertIsNone(extra['/CO2'])

    def test_pages_leave_out_an_unused_fresh_tank(self):
        self.assertTrue(web_ui.fresh_unused({'/Hydro/Unused': '["fresh"]'}))
        self.assertFalse(web_ui.fresh_unused({'/Hydro/Unused': '[]'}))
        self.assertFalse(web_ui.fresh_unused({}))


class IoBoardTests(Folder):
    def test_unused_parts_are_left_out_of_venus_os(self):
        venus_service.save_unused('io_board', {'out2', 'in2', 'tilt', 'climate'})
        d = IoBoardDriver('io_board', section('in2_mode = status\nmovement_alarm = yes\n'))
        s = d.switch.service
        self.assertIn('/SwitchableOutput/out1/State', s)
        self.assertNotIn('/SwitchableOutput/out2/State', s)              # not in the switch pane
        self.assertIsNone(d.inputs[1][2])                                # no input 2 service
        self.assertIsNone(d.move)
        self.assertIsNone(d.climate)
        self.assertIsNone(d.dew)
        io = dict(IO, unused=['out2', 'in2', 'tilt', 'climate'])
        with mock.patch.object(d, 'restart') as restart:
            d.apply(io)
        restart.assert_not_called()
        self.assertEqual(s['/SwitchableOutput/out1/State'], 1)

    def test_a_new_set_restarts_the_driver(self):
        d = IoBoardDriver('io_board', section())
        with mock.patch.object(d, 'restart') as restart:
            d.apply(dict(IO, unused=['usb']))
        restart.assert_called_once_with()
        self.assertEqual(venus_service.read_unused('io_board'), {'usb'})

    def test_names_from_the_board(self):
        d = IoBoardDriver('io_board', section('in2_mode = status\n'))
        d.apply(IO)
        s = d.switch.service
        self.assertEqual(s['/SwitchableOutput/out1/Settings/CustomName'], 'Light')        # named on the board
        self.assertEqual(s['/SwitchableOutput/out2/Settings/CustomName'], 'Output 2')
        self.assertEqual(d.inputs[1][2]['/CustomName'], 'Door')
        # a rename in the Venus OS GUI goes to the board and stays
        s['/SwitchableOutput/out1/Settings/CustomName'] = 'Awning'
        with mock.patch.object(d, 'request') as req:
            d.apply(IO)
        req.assert_called_once_with('out 1 name Awning')
        self.assertEqual(s['/SwitchableOutput/out1/Settings/CustomName'], 'Awning')
        io = copy.deepcopy(IO)
        io['out'][0]['name'] = 'Awning'                                   # the board took it
        d.apply(io)
        io = copy.deepcopy(IO)
        io['out'][0]['name'] = 'Awning light'
        d.apply(io)
        self.assertEqual(s['/SwitchableOutput/out1/Settings/CustomName'], 'Awning light')

    def test_the_board_default_name_keeps_the_config_name(self):
        d = IoBoardDriver('io_board', section('out2_name = Water pump\n'))
        with mock.patch.object(d, 'request') as req:
            d.apply(IO)
        req.assert_called_once_with('out 2 name Water pump')             # and the board gets it
        self.assertEqual(d.switch.service['/SwitchableOutput/out2/Settings/CustomName'], 'Water pump')

    def test_a_name_set_in_venus_os_mods_goes_to_the_board(self):
        d = IoBoardDriver('io_board', section())
        d.apply(IO)
        d2 = IoBoardDriver('io_board', section('out1_name = Awning\n'))   # saved in the mods page: the driver restarts
        with mock.patch.object(d2, 'request') as req:
            d2.apply(IO)
        req.assert_called_once_with('out 1 name Awning')
        self.assertEqual(d2.switch.service['/SwitchableOutput/out1/Settings/CustomName'], 'Awning')
        io = copy.deepcopy(IO)
        io['out'][0]['name'] = 'Porch'                                     # later renamed on the board: that wins
        d2.apply(io)
        self.assertEqual(d2.switch.service['/SwitchableOutput/out1/Settings/CustomName'], 'Porch')


if __name__ == '__main__':
    unittest.main()
