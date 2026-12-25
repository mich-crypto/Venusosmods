"""routes_updates.py: "Update all" always goes mods -> I/O extension -> sensors one by one, and stops when one fails."""

import os
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import microsensor_link as ms  # noqa: E402
import routes_updates as ru  # noqa: E402
from test_web_ui import AppTestCase, body_of  # noqa: E402
from web_core import jsonr  # noqa: E402


class OrderTests(unittest.TestCase):
    def test_newer(self):
        self.assertTrue(ru.newer('5.29', '5.9'))
        self.assertFalse(ru.newer('5.29', '5.29'))
        self.assertFalse(ru.newer(None, '5.29'))
        self.assertFalse(ru.newer('5.29', None))

    def test_the_order_of_the_buttons(self):
        self.assertIsNone(ru.blocked('mods', None, True, True))
        self.assertIn('mods first', ru.blocked('io', None, True, True))
        self.assertIn('mods first', ru.blocked('ms', None, True, False))
        self.assertIn('I/O extension first', ru.blocked('ms', None, False, True))
        self.assertIsNone(ru.blocked('io', None, False, True))
        self.assertIsNone(ru.blocked('ms', None, False, False))
        self.assertIn('one at a time', ru.blocked('mods', 'The I/O extension', True, False))


class JoinWithDevicesTests(AppTestCase):
    """A join that takes the devices along: they must be reachable on the new network, or everyone goes back."""
    def setUp(self):
        super(JoinWithDevicesTests, self).setUp()
        import routes_wifi
        p = mock.patch.object(routes_wifi.GLib, 'timeout_add', lambda *a: None, create=True)
        p.start()
        self.addCleanup(p.stop)
        app = self.app
        self.on, self.dev, self.told, self.connect, self.files = 'Van', {'io': 'Van', 'ms_a1': 'Van'}, [], [], []
        app.wifi_services = lambda: [{'name': n, 'state': 'online' if n == self.on else 'idle', 'security': ['psk'], 'id': n}
                                     for n in ('Van', 'Camp')]
        app.backup_devices = lambda: [{'key': k, 'name': n, 'kind': 'io' if k == 'io' else 'ms', 'ok': self.dev[k] is not None,
                                       'ssid': self.dev[k] or 'Van', 'known': ['Van'], 'add': True}
                                      for k, n in (('io', 'I/O extension'), ('ms_a1', 'Air'))]
        app.device_wifi = lambda d, word, ssid, pw: self.told.append((d['key'], word, ssid)) or True
        app.backup_connect = self.connect.append
        app.backup_scan = lambda: None
        app.net_join_file = self.files.append
        app.joined_networks = lambda: []
        app.join_start('Camp', 'secret-pw', False, False, True, now=1000)
        self.dev = {'io': None, 'ms_a1': None}
        app.join_tick(1006)
        self.on = 'Camp'
        app.join_tick(1010)
        self.connect[:] = []
        self.assertTrue(app.join_running())

    def test_all_there(self):
        self.dev = {'io': 'Camp', 'ms_a1': 'Camp'}
        self.app.join_tick(1040)
        self.assertEqual((self.app._join['st'], self.connect), ('ok', []))

    def test_a_network_that_keeps_devices_apart(self):
        self.app.join_tick(1100)
        self.assertEqual(self.connect, [])
        self.app.join_tick(1215)
        self.app.join_tick(1222)
        self.assertEqual((self.app._join['st'], self.connect, self.files[-1]), ('failed', ['Van'], None))
        self.assertIn('Back on', self.app._join['msg'])

    def test_without_the_io_extension_the_sensors_go_back_too(self):
        self.dev = {'io': None, 'ms_a1': 'Camp'}
        self.app.join_tick(1215)
        self.assertEqual(self.told[-1], ('ms_a1', 'try', 'Van'))
        self.assertEqual(self.connect, [])                 # the sensor hears it before the Pi leaves
        self.app.join_tick(1222)
        self.assertEqual(self.connect, ['Van'])

    def test_only_a_sensor_missing_stays(self):
        self.dev = {'io': 'Camp', 'ms_a1': None}
        self.app.join_tick(1215)
        self.assertEqual((self.app._join['st'], self.connect), ('ok', []))
        self.assertIn('Not reachable: Air', self.app._join['msg'])


class UpdateAllTests(AppTestCase):
    def setUp(self):
        super(UpdateAllTests, self).setUp()
        app = self.app
        self.started, self.now = [], time.time()
        for n in ('timeout_add_seconds', 'timeout_add'):
            p = mock.patch.object(ru.GLib, n, lambda *a: None, create=True)
            p.start()
            self.addCleanup(p.stop)
        self.busy = {'mods': False, 'io': False, 'ms': False}
        self.log = ''
        app.installed_version = lambda: 'a' * 40
        app.update_info = {'latest': 'b' * 40}
        app.update_running = lambda: self.busy['mods']
        app.sender_update_running = lambda: self.busy['io']
        app.ms_update_running = lambda: self.busy['ms']
        app.read_update_log = lambda: self.log
        self.io = ('5.28', '5.29', True)
        app.io_state = lambda: self.io
        app.ms_configured = lambda: {'a1': {'custom_name': 'Air'}, 'b2': {'custom_name': 'Radar'}}
        app.ms_fw_info = {'latest': '1.0.24'}
        self.near = ['a1', 'b2']

        def start(kind):
            def go(req):
                self.started.append(req.form.get('id') or kind)
                self.busy[kind] = True
                return jsonr({'ok': True})
            return go
        app.api_update_run, app.api_sender_update, app.api_microsensor_update = start('mods'), start('io'), start('ms')
        app.api_sender_fw = app.api_microsensor_fw = lambda req: None
        app.sender_fw_info = {'latest': '5.29'}

    def seen(self, nid, fw):
        ms.write_json(ms.state_path(self.app.state_dir, nid), {'ok_time': self.now, 'status': {'fw': fw}})

    def tick(self, seconds=3, n=1):
        for _ in range(n):
            self.now += seconds
            for nid in self.near:
                self.seen(nid, '1.0.22')
            self.app.update_all_tick(self.now)

    def through_mods(self):
        self.assertEqual(self.post('/api/update_all', {}).status, 200)
        self.tick()
        self.assertEqual(self.started, ['mods'])
        self.tick(n=5)
        self.assertEqual(self.started, ['mods'])                  # nothing else while the mods update runs
        # the server restarts: a new app reads the run from the file
        self.app._upd_all = None
        self.app.update_all_resume()
        self.assertTrue(self.app.update_all_running())
        self.busy['mods'], self.log = False, 'Restarted web_ui\nUpdate finished\n'
        self.app.installed_version = lambda: 'b' * 40
        self.tick(n=2)
        self.assertEqual(self.started, ['mods'])
        self.tick(31)
        self.tick()

    def test_one_after_the_other(self):
        self.through_mods()
        self.assertEqual(self.started, ['mods', 'io'])
        self.tick(n=20)
        self.assertEqual(self.started, ['mods', 'io'])            # the sensors wait until the board is back
        self.busy['io'], self.app.fw_job, self.io = False, {'state': 'done'}, ('5.29', '5.29', True)
        self.tick(n=2)
        self.assertEqual(self.started, ['mods', 'io', 'a1'])
        self.tick(n=5)
        self.assertEqual(self.started, ['mods', 'io', 'a1'])      # one sensor at a time
        self.busy['ms'], self.app.ms_fw = False, {'state': 'done'}
        self.tick(n=2)
        self.assertEqual(self.started, ['mods', 'io', 'a1', 'b2'])
        self.busy['ms'] = False
        self.tick()
        self.assertEqual(self.app.update_all_view(), {'state': 'done', 'msg': 'Everything is up to date.',
                                                      'done': ['Venus OS mods', 'I/O extension', 'Air', 'Radar']})

    def test_stops_when_one_fails(self):
        self.through_mods()
        self.busy['io'], self.app.fw_job = False, {'state': 'failed'}
        self.tick(n=5)
        self.assertEqual(self.started, ['mods', 'io'])
        self.assertEqual(self.app.update_all_view()['state'], 'failed')

    def test_an_unfinished_mods_update_leaves_the_devices_alone(self):
        self.post('/api/update_all', {})
        self.tick()
        self.busy['mods'], self.log = False, 'no space left'
        self.tick(100, 4)
        self.assertEqual((self.started, self.app.update_all_view()['state']), (['mods'], 'failed'))

    def test_a_device_that_is_away_is_skipped(self):
        self.io = ('5.28', '5.29', False)
        self.near = ['b2']
        self.through_mods()
        self.tick(30, 8)
        self.assertEqual(self.started, ['mods', 'b2'])

    def test_no_button_works_during_the_run_and_only_one_run(self):
        self.post('/api/update_all', {})
        self.assertEqual(self.app.update_blocked('io'), 'Update all is running.')
        self.assertEqual(self.post('/api/update_all', {}).status, 409)
        self.assertEqual(self.post('/api/update_all_stop', {}).status, 200)
        self.assertFalse(self.app.update_all_running())

    def test_an_unknown_mods_version_is_not_taken_for_up_to_date(self):
        self.app.update_info = None
        self.assertEqual(self.post('/api/update_all', {}).status, 409)

    def test_a_log_of_an_earlier_update_does_not_count(self):
        self.log = 'Update finished'
        self.post('/api/update_all', {})
        self.tick()
        self.busy['mods'] = False
        self.tick(100, 4)
        self.assertEqual((self.started, self.app.update_all_view()['state']), (['mods'], 'failed'))

    def test_an_old_run_is_not_picked_up(self):
        self.post('/api/update_all', {})
        self.app._upd_all['started'] -= 7200
        self.app._upd_save()
        self.app.update_all_resume()
        self.assertFalse(self.app.update_all_running())

    def test_not_while_the_wifi_changes_and_the_other_way_round(self):
        self.app._join = {'st': 'trying', 'ssid': 'Camp', 'start': self.now}
        self.assertIn('Wi-Fi', self.app.update_blocked('io'))
        self.assertEqual(self.post('/api/update_all', {}).status, 409)
        self.app._join = None
        self.busy['io'] = True
        self.assertEqual(self.post('/api/network', {'do': 'join', 'ssid': 'Camp', 'password': 'secret-pw'}).status, 409)

    def test_a_slow_download_does_not_count_as_a_failed_update(self):
        self.post('/api/update_all', {})
        self.tick()
        self.app._upd_all['at'] -= 1000                    # 17 minutes for the download
        self.app._upd_save()
        self.busy['mods'] = False
        self.app.update_all_resume()
        self.tick()
        self.assertTrue(self.app.update_all_running())

    def test_needs_the_pin(self):
        self.assertEqual(self.post('/api/update_all', {}, auth=False).status, 401)
        self.assertIsNone(body_of(self.get('/api/update_check'))['all'])
