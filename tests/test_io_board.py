"""
Tests of the I/O board driver (data/shared_drivers/io_board.py): parsing the board's "io" answer,
the switch pane commands, inputs, climate and the exchange with the board. Runs on any PC.
"""

import configparser
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401  (replaces dbus, gi, vedbus)
import io_board  # noqa: E402
import esp32_wifi_link as wifilink  # noqa: E402
from io_board import IoBoardDriver  # noqa: E402

# what firmware 5.0 answers to "io" (cmd.cpp ioJson)
IO = {
    'io': 1, 'fw': '5.0',
    'power': {'v': 12.74, 'low': False, 'low_v': 11.8, 'cal': 1.0},
    'ebl': {'on': True, 'mains': True, 'busy': False, 'result': 'on'},
    'fresh': {'mm': 412, 'l': 28.9, 'cap': 100, 'pct': 28.9},
    'water': {'present': True, 'c': 9.4, 'name': 'Water temperature'},
    'grey': {'rods': 4, 'mask': 3, 'wet': 2, 'fault': False},
    'out': [{'n': 1, 'name': 'Light', 'on': True, 'relay': False, 'load': True, 'mode': 'twoway'},
            {'n': 2, 'name': 'Output 2', 'on': False, 'relay': False, 'load': False, 'mode': 'direct'}],
    'in': [{'n': 1, 'name': 'Gas alarm', 'v': True, 'active': True, 'when': 'high'},
           {'n': 2, 'name': 'Door', 'v': True, 'active': True, 'when': 'high'},
           {'n': 3, 'name': 'Input 3', 'v': False, 'active': False, 'when': 'high'}],
    'usb': {'on': False},
    'tilt': {'ok': True, 'pitch': 1.2, 'roll': -0.6, 'moving': True, 'raise': 91, 'wheels': [0, 28, 72, 91]},
    'climate': {'ok': True, 'c': 14.0, 'rh': 85, 'dew': 12.5, 'off': 0, 'name': 'Living area'},
    'truma': {}, 'lin': {},
}


def section(text=''):
    cp = configparser.ConfigParser()
    cp.read_string('[io_board]\nsensor_host = 192.168.0.110\n' + text)
    return cp['io_board']


class FakeClient(object):
    """WifiClient stand-in: answers each command frame, records them."""
    def __init__(self, on_notify, answers):
        self.on_notify, self.answers, self.sent, self.busy = on_notify, answers, [], False
        self.host = ""

    def exchange(self, frames, done):
        for f in frames:
            cmd = f[1:].decode()
            self.sent.append(cmd)
            if not cmd.startswith('auth '):
                self.on_notify((self.answers.get(cmd, 'ok') + '\x04').encode())
        done(True, None)

    def finish(self):
        pass


class HelperTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(io_board.parse('io ' + json.dumps(IO))['fw'], '5.0')
        self.assertEqual(io_board.parse(json.dumps(IO))['power']['v'], 12.74)
        self.assertIsNone(io_board.parse('truma {"en":1}'))
        self.assertIsNone(io_board.parse('{"fw":"5.0"}'))        # not an io answer
        self.assertIsNone(io_board.parse('io {broken'))
        self.assertIsNone(io_board.parse(''))

    def test_input_level(self):
        self.assertEqual(io_board.input_level('alarm', True), 2)
        self.assertEqual(io_board.input_level('warning', True), 1)
        self.assertEqual(io_board.input_level('status', True), 0)
        self.assertEqual(io_board.input_level('alarm', False), 0)

    def test_switch_command(self):
        self.assertEqual(io_board.switch_command('ebl', True), 'ebl on')
        self.assertEqual(io_board.switch_command('out2', False), 'out 2 off')
        self.assertEqual(io_board.switch_command('usb', True), 'usb on')

    def test_usb_text(self):
        self.assertEqual(io_board.usb_text({'on': True, 'state': 'charging', 'v': 9.04}), 'charging 9.0 V')
        self.assertEqual(io_board.usb_text({'on': True, 'state': 'idle'}), 'on, nothing charging')
        self.assertEqual(io_board.usb_text({'on': True, 'state': 'blocked', 'block': 'low battery'}), 'off: low battery')
        self.assertEqual(io_board.usb_text({'on': False, 'state': 'off'}), 'off')
        self.assertEqual(io_board.usb_text({'on': False}), '')
        with self.assertRaises(ValueError):
            io_board.switch_command('x', True)

    def test_output_loads(self):
        d = {'out': [{'n': 1, 'on': True, 'load': True}, {'n': 2, 'on': False, 'load': False}]}
        self.assertEqual(io_board.output_loads(d), {'out1': 1, 'out2': 0})
        self.assertEqual(io_board.output_loads({'io': 1}), {'out1': None, 'out2': None})

    def test_channel_states(self):
        self.assertEqual(io_board.channel_states(IO), {'ebl': 1, 'out1': 1, 'out2': 0, 'usb': 0})
        self.assertEqual(io_board.channel_states({'io': 1}), {'ebl': None, 'out1': None, 'out2': None, 'usb': None})

    def test_dew_risk(self):
        self.assertTrue(io_board.dew_risk(14.0, 12.5, 2))
        self.assertFalse(io_board.dew_risk(20.0, 10.0, 2))
        self.assertTrue(io_board.dew_risk(14.3, 12.0, 2, was=True))     # hysteresis
        self.assertFalse(io_board.dew_risk(None, 10.0, 2))


class DriverTests(unittest.TestCase):
    def test_reads_faster_while_the_van_level_page_is_open(self):
        d = IoBoardDriver('io_board', section(''))
        ticks, timers, clock = [], [], [100.0]
        d._tick = lambda: ticks.append(1)
        with mock.patch.object(io_board.GLib, 'timeout_add', lambda ms, f: timers.append((ms, f))), \
                mock.patch.object(io_board.time, 'monotonic', lambda: clock[0]):
            self.assertTrue(d.live('/IoBoard/Live', 1))
            d.live('/IoBoard/Live', 2)
            self.assertEqual([ms for ms, _ in timers], [d.LIVE_MS])           # one timer, however often it is asked
            self.assertTrue(timers[0][1]())
            clock[0] += d.LIVE_S + 1                                           # the page is closed
            self.assertFalse(timers[0][1]())
            self.assertEqual(len(ticks), 1)
            d.live('/IoBoard/Live', 3)                                         # and opened again
            self.assertEqual(len(timers), 2)

    def test_publishes_everything(self):
        d = IoBoardDriver('io_board', section('in2_mode = status\nin2_name = Door\nmovement_alarm = yes\n'))
        with mock.patch.object(io_board, 'read_armed', return_value=True):
            d.apply(IO)
        s = d.switch.service
        self.assertEqual(s['/SwitchableOutput/ebl/State'], 1)
        self.assertEqual(s['/SwitchableOutput/out1/State'], 1)
        self.assertEqual(s['/SwitchableOutput/usb/State'], 0)
        self.assertEqual(s['/SwitchableOutput/usb/Status'], 0x00)
        self.assertEqual(s['/IoBoard/BatteryVoltage'], 12.74)
        self.assertEqual(s['/IoBoard/Mains'], 1)
        self.assertEqual(s['/IoBoard/RaiseMm'], 91)
        self.assertEqual(json.loads(s['/IoBoard/Wheels']), [0, 28, 72, 91])
        self.assertEqual(s['/IoBoard/UsbCharger'], '')                 # firmware before 5.8: no state
        self.assertEqual(s['/Connected'], 1)
        n1, n2, n3 = d.inputs
        self.assertEqual(n1[2].service['/Alarm'], 2)                  # gas alarm active
        self.assertEqual(n2[2].service['/Alarm'], 0)                  # status only
        self.assertEqual(n2[2].service['/State'], io_board.STATE_ON)
        self.assertIsNone(n3[2])                                      # input 3 off by default
        self.assertFalse(hasattr(d, 'mains'))                          # Venus OS knows shore power from the MultiPlus
        self.assertEqual(d.move.service['/Alarm'], 2)
        self.assertEqual(d.climate.service['/Temperature'], 14.0)
        self.assertEqual(d.climate.service['/Humidity'], 85)
        self.assertEqual(d.dew.service['/Alarm'], 1)                  # 14.0 - 12.5 < 2

    def test_van_moving_only_while_the_alarm_is_armed(self):
        # the tilt sensor also feels people inside the van: no alarm in Venus OS while the van alarm is not armed
        d = IoBoardDriver('io_board', section('movement_alarm = yes\n'))
        with mock.patch.object(io_board, 'read_armed', return_value=False):
            d.apply(IO)
        self.assertEqual(d.move.service['/Alarm'], 0)
        with mock.patch.object(io_board, 'read_armed', return_value=True):
            d.apply(IO)
        self.assertEqual(d.move.service['/Alarm'], 2)

    def test_not_available_before_an_answer(self):
        d = IoBoardDriver('io_board', section())
        self.assertEqual(d.switch.service['/SwitchableOutput/ebl/Status'], 0x20)
        self.assertIsNone(d.move)

    def test_output_names_from_the_config(self):
        d = IoBoardDriver('io_board', section('out1_name = Water pump\n'))
        self.assertEqual(d.switch.service['/SwitchableOutput/out1/Settings/CustomName'], 'Water pump')
        self.assertEqual(d.switch.service['/SwitchableOutput/out2/Settings/CustomName'], 'Output 2')
        self.assertEqual(d.switch.service['/SwitchableOutput/out1/Name'], 'Output 1')

    def test_switch_pane_change_goes_to_the_board(self):
        d = IoBoardDriver('io_board', section())
        d._client = FakeClient(d._on_notify, {'io': 'io ' + json.dumps(IO), 'out 2 on': 'ok out 2 on'})
        d.request(io_board.switch_command('out2', True))
        d._tick()
        self.assertEqual(d._client.sent, ['out 2 on', 'io'])
        self.assertEqual(d.last_result, 'out 2 on: ok out 2 on')
        self.assertEqual(d.switch.service['/SwitchableOutput/ebl/State'], 1)
        self.assertEqual(d._queue, [])

    def test_failed_exchange_keeps_the_command(self):
        d = IoBoardDriver('io_board', section())

        class Failing(FakeClient):
            def exchange(self, frames, done):
                done(False, 'no answer')
        d._client = Failing(d._on_notify, {})
        d.request('usb off')
        d._tick()
        self.assertEqual([q[:2] for q in d._queue], [('usb off', None)])

    def test_command_during_a_poll_is_not_overwritten_and_goes_right_after(self):
        """The video: off, then the running poll's old answer put it back on until the next poll."""
        d = IoBoardDriver('io_board', section())
        d._client = FakeClient(d._on_notify, {})
        st = '/SwitchableOutput/out1/State'
        d.apply(io_board.parse('io ' + json.dumps(IO)))
        self.assertEqual(d.switch.service[st], 1)
        # a poll is running
        d._busy, d._sent, d._collector = True, [], io_board.proto.ReplyCollector()
        d.switch.service[st] = 0                                          # the switch pane: off
        with mock.patch.object(io_board.GLib, 'idle_add') as idle:
            d.request(io_board.switch_command('out1', False), 'out1')
            d._tick()                                                     # busy: waits
            d._on_notify(('io ' + json.dumps(IO) + '\x04').encode())       # the old answer: still on
            d._on_done(True, None)
        self.assertEqual(d.switch.service[st], 0)                         # held, no flip-back
        self.assertTrue(idle.called)                                      # and the command goes at once
        d._tick()
        self.assertEqual(d._client.sent, ['out 1 off', 'io'])

    def test_a_second_tap_replaces_the_first(self):
        d = IoBoardDriver('io_board', section())
        with mock.patch.object(io_board.GLib, 'idle_add'):
            d.request(io_board.switch_command('out1', False), 'out1')
            d.request(io_board.switch_command('out1', True), 'out1')
            d.request('usb off')
        self.assertEqual([q[:2] for q in d._queue], [('out 1 on', 'out1'), ('usb off', None)])
        self.assertEqual(d.held(), {'out1'})

    def test_a_command_that_cannot_reach_the_board_is_dropped_after_15_s(self):
        d = IoBoardDriver('io_board', section())

        class Failing(FakeClient):
            def exchange(self, frames, done):
                self.sent.extend(f[1:].decode() for f in frames)
                done(False, 'no answer')
        d._client = Failing(d._on_notify, {})
        with mock.patch.object(io_board.GLib, 'idle_add'):
            d.request(io_board.switch_command('ebl', True), 'ebl')
        d._tick()
        self.assertEqual(d.held(), {'ebl'})                               # kept while it is fresh
        with mock.patch.object(io_board.time, 'monotonic', return_value=io_board.time.monotonic() + 16):
            d._client.sent = []
            d._tick()
        self.assertEqual(d._client.sent, ['io'])                          # not sent minutes later
        self.assertEqual(d.held(), set())
        self.assertIn('not sent', d.last_result)

    def test_board_notice_reads_at_once(self):
        d = IoBoardDriver('io_board', section())
        d._client = FakeClient(d._on_notify, {'io': 'io ' + json.dumps(IO)})
        with mock.patch.object(io_board.GLib, 'idle_add', side_effect=lambda f: f()):
            d.on_notice()
        self.assertEqual(d._client.sent, ['io'])
        # during an exchange: once more right after it
        d._busy, d._sent, d._collector = True, [], io_board.proto.ReplyCollector()
        with mock.patch.object(io_board.GLib, 'idle_add') as idle:
            d.on_notice()
            self.assertFalse(idle.called)
            d._on_notify(('io ' + json.dumps(IO) + '\x04').encode())
            d._on_done(True, None)
            self.assertTrue(idle.called)


    def test_an_old_bluetooth_setting_reads_over_wifi(self):
        d = IoBoardDriver('io_board', section('connection = ble\nmac = AA:BB:CC:DD:EE:FF\nsender_password = secret1\n'))
        self.assertEqual((d.transport, d.USES_SCANNER), ('wifi', False))
        d._client = FakeClient(d._on_notify, {'io': 'io ' + json.dumps(IO)})
        d._tick()
        self.assertEqual(d._client.sent, ['io'])

    def test_host_from_the_water_driver(self):
        cp = configparser.ConfigParser()
        cp.read_string('[io_board]\nwater_service = does_not_exist\n')
        self.assertEqual(IoBoardDriver('io_board', cp['io_board']).host, 'watertank.local')


class NoticeListenerTests(unittest.TestCase):
    """Firmware 5.19 tells the Pi over UDP that something changed (docs/protocols/io-board.md)."""

    def test_only_the_board_and_the_right_text(self):
        L = wifilink.NoticeListener(0, 'io', lambda: '192.168.0.110', lambda: None)
        self.assertTrue(L.accept(b'vom-io io', ('192.168.0.110', 5000)))
        self.assertFalse(L.accept(b'vom-io io', ('192.168.0.99', 5000)))
        self.assertFalse(L.accept(b'vom-io water', ('192.168.0.110', 5000)))
        self.assertFalse(L.accept(b'hello', ('192.168.0.110', 5000)))
        named = wifilink.NoticeListener(0, 'io', lambda: 'watertank.local', lambda: None)
        self.assertTrue(named.accept(b'vom-io io', ('192.168.0.99', 5000)))   # address not known yet

    def test_a_packet_over_a_socket(self):
        import socket
        got = []

        class Glib(object):
            IO_IN = 1

            def io_add_watch(self, fd, cond, cb):
                self.cb = cb

        g = Glib()
        L = wifilink.NoticeListener(0, 'io', lambda: '127.0.0.1', lambda: got.append(1))
        self.assertTrue(L.start(g))
        port = L.sock.getsockname()[1]
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.sendto(b'vom-io io', ('127.0.0.1', port))
            s.sendto(b'vom-io io', ('127.0.0.1', port))
            import select
            select.select([L.sock], [], [], 1)
            self.assertTrue(g.cb(L.sock.fileno(), 1))
        finally:
            s.close()
            L.sock.close()
        self.assertEqual(got, [1])                                        # two packets, one read

if __name__ == '__main__':
    unittest.main()
