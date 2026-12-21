"""
Micro sensors: the helpers in microsensor_link.py, config_tools.remove_section, and the web_ui routes
(hello -> "found", add, events from the node, the arm state, remove), with the requests faked.
"""
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import config_tools as ct  # noqa: E402
import microsensor_link as ms  # noqa: E402
import security  # noqa: E402
import web_ui  # noqa: E402
from test_web_ui import AppTestCase, body_of  # noqa: E402

def load(path):
    with open(path) as f:
        return json.load(f)


HELLO = {'microsensor': 1, 'id': 'a1b2c3', 'type': 'air', 'name': 'Air quality', 'fw': '1.0.0',
         'ip': '192.168.1.50', 'paired': False}


class HelperTests(unittest.TestCase):
    def test_parse_hello(self):
        h = ms.parse_hello(json.dumps(HELLO).encode(), '192.168.1.77')
        self.assertEqual(h, {'id': 'a1b2c3', 'type': 'air', 'name': 'Air quality', 'fw': '1.0.0',
                             'ip': '192.168.1.77', 'paired': False})       # the sender's address wins
        self.assertEqual(ms.parse_hello(json.dumps(HELLO).encode())['ip'], '192.168.1.50')
        for bad in (b'', b'not json', b'[1]', json.dumps(dict(HELLO, microsensor=2)).encode(),
                    json.dumps(dict(HELLO, id='A1B2C3X')).encode(), json.dumps(dict(HELLO, type='heater')).encode(),
                    json.dumps(dict(HELLO, ip='999.1.1.1')).encode(), b'x' * 2000):
            self.assertIsNone(ms.parse_hello(bad), bad[:40])
        self.assertEqual(ms.parse_hello(json.dumps(dict(HELLO, name='')).encode())['name'], ms.TYPE_LABEL['air'])

    def test_seen(self):
        now = [1000.0]
        s = ms.Seen(clock=lambda: now[0])
        self.assertTrue(s.add(ms.parse_hello(json.dumps(HELLO).encode())))
        self.assertFalse(s.add(ms.parse_hello(json.dumps(HELLO).encode())))
        self.assertEqual([n['id'] for n in s.new_ones({})], ['a1b2c3'])
        self.assertEqual(s.new_ones({'a1b2c3': {}}), [])
        self.assertEqual(s.new_ones({}, ignored=['a1b2c3']), [])
        now[0] += ms.SEEN_TTL_S + 1
        self.assertEqual(s.new_ones({}), [])
        self.assertIsNone(s.get('a1b2c3'))

    def test_sections(self):
        self.assertEqual(ms.id_of_section('microsensor_a1b2c3'), 'a1b2c3')
        self.assertIsNone(ms.id_of_section('microsensor_zz'))
        self.assertIsNone(ms.id_of_section('io_board'))
        self.assertEqual(ct.kind_of('microsensor_a1b2c3'), 'microsensor')

    def test_image_check(self):
        img = bytearray(200000)
        img[0] = 0xE9
        img[12] = 5
        self.assertEqual(ms.check_image(bytes(img)), '')
        img[12] = 9                                                    # an ESP32-S3 image (the I/O board)
        self.assertIn('another chip', ms.check_image(bytes(img)))
        self.assertIn('small', ms.check_image(b'\xe9' * 100))
        self.assertTrue(ms.newer('1.0.10', '1.0.9'))
        self.assertFalse(ms.newer('1.0.0', '1.0.0'))
        self.assertFalse(ms.newer(None, '1.0.0'))

    def test_dbus_values(self):
        air = {'type': 'air', 'fw': '1.0.0', 'air': {'ok': True, 'co2': 1350, 't': 21.4, 'rh': 48, 'level': 'bad'}}
        t, extra = ms.air_values(air)
        self.assertEqual(t, 21.4)
        self.assertEqual(extra['/CO2'], 1350)
        self.assertEqual(extra['/Humidity'], 48)
        self.assertEqual(ms.co2_alarm_level(air, 'warning'), 1)
        self.assertEqual(ms.co2_alarm_level(air, 'alarm'), 2)
        self.assertEqual(ms.co2_alarm_level(air, 'off'), 0)
        self.assertEqual(ms.co2_alarm_level({'air': dict(air['air'], level='warn')}, 'alarm'), 0)
        self.assertIsNone(ms.air_values({'air': {'ok': False}}))
        self.assertEqual(ms.node_summary(air), '1350 ppm · 21.4 °C · 48 %')

        pres = {'type': 'presence', 'fw': '1.0.0',
                'radar': {'ok': True, 'present': True, 'moving': True, 'still': False, 'mv_cm': 230, 'st_cm': 0},
                'alarm': {'state': 'intrusion', 'armed': True, 'intrusion': True}}
        v = ms.presence_values(pres)
        self.assertEqual(v['/State'], ms.STATE_ON)
        self.assertEqual(v['/Microsensor/Distance'], 2.3)
        self.assertEqual((v['/Microsensor/Armed'], v['/Microsensor/Intrusion']), (1, 1))
        self.assertEqual(ms.node_summary(pres), 'someone there · INTRUSION')
        self.assertIsNone(ms.presence_values({'radar': {'ok': False}}))

    def test_answers(self):
        self.assertEqual(ms.parse_answer(0, b'{"a":1}\n200'), (200, '{"a":1}'))
        self.assertEqual(ms.parse_answer(0, b'already belongs\n409'), (409, 'already belongs'))
        self.assertEqual(ms.parse_answer(None, b''), (0, 'no answer (is the sensor on the Wi-Fi?)'))
        self.assertEqual(ms.parse_answer(7, b'curl: (7) Failed to connect'), (0, 'curl: (7) Failed to connect'))
        self.assertEqual(ms.form({'c': 'fwget http://x/y', 'n': 'Ä'}), 'c=fwget%20http%3A%2F%2Fx%2Fy&n=%C3%84')
        argv = ms.request_argv('http://1.2.3.4/api/status', token='abc')
        self.assertEqual(argv[-1], 'X-Token: abc')                     # the key is an argument, never in the script

    def test_remove_section(self):
        text = '[a]\nx = 1\n\n[microsensor_a1b2c3]\ntype = air\ntoken = 00\n\n[b]\ny = 2\n'
        out = ct.remove_section(text, 'microsensor_a1b2c3')
        self.assertEqual(ct.parse_ini(out), {'a': {'x': '1'}, 'b': {'y': '2'}})
        self.assertNotIn('\n\n\n', out)
        self.assertEqual(ct.remove_section(text, 'nothing'), text)
        self.assertEqual(ct.parse_ini(ct.remove_section(text, 'b')), {'a': {'x': '1'}, 'microsensor_a1b2c3': {'type': 'air', 'token': '00'}})

    def test_history(self):
        pts = []
        t = 1_000_000 * ms.HIST_STEP_S
        ms.hist_add(pts, t + 10, ms.hist_sample({'air': {'ok': True, 'co2': 800, 't': 20.0, 'rh': 50}}), 'air')
        ms.hist_add(pts, t + 20, ms.hist_sample({'air': {'ok': True, 'co2': 1000, 't': 22.0, 'rh': None}}), 'air')
        self.assertEqual(pts, [[t, 900.0, 21.0, 50.0, 2]])               # averaged within 15 min
        ms.hist_add(pts, t + 10, ms.hist_sample({'air': {'ok': False}}), 'air')
        self.assertEqual(pts[0][-1], 2)                                  # no reading: nothing added
        ms.hist_add(pts, t + ms.HIST_STEP_S, ms.hist_sample({'air': {'ok': True, 'co2': 500, 't': 19, 'rh': 40}}), 'air')
        self.assertEqual(len(pts), 2)
        ms.hist_add(pts, t + 8 * 86400, ms.hist_sample({'air': {'ok': True, 'co2': 450, 't': 19, 'rh': 40}}), 'air')
        self.assertEqual(len(pts), 1)                                    # older than 7 days: dropped
        pp = []
        ms.hist_add(pp, t, ms.hist_sample({'radar': {'ok': True, 'present': True}, 'alarm': {}}), 'presence')
        ms.hist_add(pp, t + 5, ms.hist_sample({'radar': {'ok': True, 'present': False}, 'alarm': {'intrusion': True}}), 'presence')
        self.assertEqual(pp, [[t, 1.0, 1.0, 2]])                         # presence: anything in the 15 min

    def test_clock_arg(self):
        self.assertEqual(ms.clock_arg(1766300000.7), '&t=1766300000')
        self.assertEqual(ms.clock_arg(1600000000), '')               # the Pi's clock is not set yet

    def test_activity_log(self):
        ev, st = [], {'present': False, 'intrusion': False}
        seen = lambda p, i=False: ms.hist_sample({'radar': {'ok': True, 'present': p}, 'alarm': {'intrusion': i}})
        self.assertFalse(ms.activity_add(ev, st, 100, seen(False)))           # nobody, as before: nothing
        self.assertTrue(ms.activity_add(ev, st, 110, seen(True)))
        self.assertFalse(ms.activity_add(ev, st, 115, seen(True)))            # still there: no new event
        self.assertFalse(ms.activity_add(ev, st, 118, None))                  # no reading: no change
        self.assertTrue(ms.activity_add(ev, st, 120, seen(True, True)))
        self.assertFalse(ms.activity_add(ev, st, 125, seen(True, True)))      # the same alarm: once
        self.assertTrue(ms.activity_add(ev, st, 130, seen(False)))
        self.assertEqual(ev, [[110, 'seen'], [120, 'intrusion'], [130, 'empty']])
        ms.activity_add(ev, st, 130 + 8 * 86400, seen(True))
        self.assertEqual(ev, [[130 + 8 * 86400, 'seen']])                     # older than 7 days: dropped

    def test_presence_trigger(self):
        self.assertIn('presence', security.TRIGGERS)
        self.assertIn('presence', security.REASON_TEXT)


class RouteTests(AppTestCase):
    def setUp(self):
        super(RouteTests, self).setUp()
        os.makedirs(os.path.join(self.init, 'microsensor'))
        self.requests = []
        self.saved = web_ui.starlink_hub.run_async
        web_ui.starlink_hub.run_async = lambda argv, cb, input_bytes=None, timeout=10, with_errors=False: self.requests.append((argv, cb))
        self.addCleanup(lambda: setattr(web_ui.starlink_hub, 'run_async', self.saved))

    def hello(self, **kw):
        self.app.on_microsensor_hello(ms.parse_hello(json.dumps(dict(HELLO, **kw)).encode(), kw.get('ip', '192.168.1.50')))

    def answer(self, i, code, body=''):
        argv, cb = self.requests[i]
        cb(0, ('%s\n%d' % (body, code)).encode())

    def add(self, nid='a1b2c3', name='Kitchen'):
        r = self.post('/api/microsensor_add', {'id': nid, 'name': name})
        self.assertEqual(r.status, 200, r.body)
        return body_of(r)['job']

    def test_found_and_added(self):
        self.assertEqual(body_of(self.get('/api/state', auth=False))['microsensors_new'], [])
        self.hello()
        found = body_of(self.get('/api/state', auth=False))['microsensors_new']
        self.assertEqual([n['id'] for n in found], ['a1b2c3'])
        seen = load(os.path.join(self.tmp, 'state', 'microsensors_seen.json'))
        self.assertEqual(seen['a1b2c3']['ip'], '192.168.1.50')

        job = self.add()
        argv, _ = self.requests[-1]
        self.assertEqual(argv[4], 'http://192.168.1.50/api/pair')
        self.assertIn('token=', argv[5])
        token = argv[5].split('token=')[1].split('&')[0]
        self.assertEqual(len(token), 32)
        self.assertFalse(body_of(self.get('/api/microsensor_job', query='job=' + job))['done'])
        self.answer(-1, 200, '{"id":"a1b2c3"}')
        j = body_of(self.get('/api/microsensor_job', query='job=' + job))
        self.assertTrue(j['done'] and j['success'], j)
        sec = ct.parse_ini(self.config_text())['microsensor_a1b2c3']
        self.assertEqual((sec['type'], sec['token'], sec['custom_name'], sec['co2_notify']), ('air', token, 'Kitchen', 'warning'))
        self.assertTrue(os.path.lexists(os.path.join(self.svc, 'microsensor')))
        self.assertEqual(body_of(self.get('/api/state', auth=False))['microsensors_new'], [])
        nodes = body_of(self.get('/api/microsensors'))['nodes']
        self.assertEqual([(n['id'], n['name'], n['address']) for n in nodes], [('a1b2c3', 'Kitchen', '192.168.1.50')])

    def test_add_refused_by_the_node(self):
        self.hello(paired=True)
        job = self.add()
        self.answer(-1, 409, 'This sensor already belongs to another Venus Mods.')
        j = body_of(self.get('/api/microsensor_job', query='job=' + job))
        self.assertFalse(j['success'])
        self.assertIn('already belongs', j['text'])
        self.assertNotIn('microsensor_a1b2c3', self.config_text())

    def test_add_checks(self):
        self.assertEqual(self.post('/api/microsensor_add', {'id': 'a1b2c3'}).status, 409)      # not heard
        self.assertEqual(self.post('/api/microsensor_add', {'id': '../x'}).status, 400)
        self.hello(type='unknown')
        self.assertEqual(self.post('/api/microsensor_add', {'id': 'a1b2c3'}).status, 409)      # no sensor on it
        self.hello()
        self.assertEqual(self.post('/api/microsensor_add', {'id': 'a1b2c3', 'name': 'a"b'}).status, 400)
        self.assertEqual(self.post('/api/microsensor_add', {'id': 'a1b2c3'}, auth=False).status, 401)

    def paired(self, typ='presence'):
        self.hello(type=typ, id='d4e5f6')
        self.add('d4e5f6', 'Radar')
        token = self.requests[-1][0][5].split('token=')[1].split('&')[0]
        self.answer(-1, 200, '{}')
        return token

    def event(self, form):
        return self.call('POST', '/api/microsensor', form, {})

    def test_intrusion_raises_the_alarm(self):
        token = self.paired()
        self.assertEqual(self.event({'id': 'd4e5f6', 'token': 'f' * 32, 'event': 'intrusion'}).status, 403)
        self.assertEqual(self.event({'id': 'zzzzzz', 'token': token, 'event': 'intrusion'}).status, 403)
        self.assertEqual(self.event({'id': 'd4e5f6', 'token': token, 'event': 'intrusion'}).status, 200)
        self.assertIsNone(self.app.security.alarm)                     # not armed: nothing
        self.app.security.set_mode('on')
        self.assertEqual(self.event({'id': 'd4e5f6', 'token': token, 'event': 'intrusion'}).status, 200)
        self.assertEqual(self.app.security.alarm['reason'], 'presence')
        self.assertEqual(self.event({'id': 'd4e5f6', 'token': token, 'event': 'dance'}).status, 400)

    def test_presence_trigger_switched_off(self):
        token = self.paired()
        self.app.security.configure({'trigger_presence': 'no'})
        self.app.security.set_mode('on')
        self.event({'id': 'd4e5f6', 'token': token, 'event': 'intrusion'})
        self.assertIsNone(self.app.security.alarm)

    def test_arm_state_goes_to_the_nodes(self):
        self.paired()
        n = len(self.requests)
        self.app.ms_sync_arm()
        arm = load(os.path.join(self.tmp, 'state', ms.ARM_FILE))
        self.assertFalse(arm['armed'])
        self.assertEqual(self.requests[n][0][5], 'c=disarm')
        self.assertEqual(self.requests[n][0][-1].split(': ')[0], 'X-Token')
        self.app.ms_sync_arm()
        self.assertEqual(len(self.requests), n + 1)                    # only when it changes
        self.app.security.set_mode('on')
        self.app.ms_sync_arm()
        self.assertEqual(self.requests[-1][0][5], 'c=arm')
        self.assertTrue(load(os.path.join(self.tmp, 'state', ms.ARM_FILE))['armed'])
        self.app.notifier.last['gps'] = {'lat': 46.5, 'lon': 8.0, 'alt': 1420.0}
        self.app.ms_sync_arm()
        self.assertEqual(load(os.path.join(self.tmp, 'state', ms.ARM_FILE))['alt'], 1420.0)

    def test_co2_event(self):
        self.hello(type='air', id='aaaaaa')
        self.add('aaaaaa', 'Air')
        token = self.requests[-1][0][5].split('token=')[1].split('&')[0]
        self.answer(-1, 200, '{}')
        sent = []
        self.app.starlink.alert = lambda key, text, cooldown=0: sent.append(text)
        self.assertEqual(self.event({'id': 'aaaaaa', 'token': token, 'event': 'co2', 'value': 'bad', 'co2': '1400'}).status, 200)
        self.event({'id': 'aaaaaa', 'token': token, 'event': 'co2', 'value': 'bad', 'co2': '1500'})
        self.assertEqual(len(sent), 1)                                 # at most once an hour
        self.assertIn('1400 ppm', sent[0])

    def test_history_and_update_flag(self):
        self.paired()
        pts = [[900, 1.0, 0.0, 3]]
        ms.write_json(ms.hist_path(os.path.join(self.tmp, 'state'), 'd4e5f6'), pts)
        d = body_of(self.get('/api/microsensor_history', query='id=d4e5f6'))
        self.assertEqual((d['type'], d['points'], d['step']), ('presence', pts, ms.HIST_STEP_S))
        self.assertEqual(self.get('/api/microsensor_history', query='id=ffffff').status, 404)
        ms.write_json(ms.state_path(os.path.join(self.tmp, 'state'), 'd4e5f6'), {'ok_time': time.time(), 'status': {'fw': '1.0.0'}})
        self.app.ms_fw_info = {'latest': '1.0.1', 'checked': time.time()}
        node = body_of(self.get('/api/microsensors'))['nodes'][0]
        self.assertTrue(node['update'])
        self.app.ms_fw_info = {'latest': '1.0.0', 'checked': time.time()}
        self.assertFalse(body_of(self.get('/api/microsensors'))['nodes'][0]['update'])

    def test_commands_settings_remove(self):
        self.paired()
        self.assertEqual(self.post('/api/microsensor_cmd', {'id': 'd4e5f6', 'c': 'rm -rf'}).status, 400)
        r = body_of(self.post('/api/microsensor_cmd', {'id': 'd4e5f6', 'c': 'calibrate 60'}))
        self.assertEqual(self.requests[-1][0][5], 'c=calibrate%2060')
        self.answer(-1, 200, 'Calibrating for 60 s')
        self.assertEqual(body_of(self.get('/api/microsensor_job', query='job=' + r['job']))['text'], 'Calibrating for 60 s')
        body_of(self.post('/api/microsensor_cmd', {'id': 'd4e5f6', 'what': 'config_set', 'exit_delay': '45'}))
        self.assertEqual(self.requests[-1][0][4], 'http://192.168.1.50/api/config')
        self.assertEqual(self.requests[-1][0][5], 'exit_delay=45')
        self.assertTrue(body_of(self.post('/api/microsensor_cmd', {'id': 'd4e5f6', 'what': 'local', 'intrusion_alarm': 'yes'}))['ok'])
        self.assertEqual(ct.parse_ini(self.config_text())['microsensor_d4e5f6']['intrusion_alarm'], 'yes')
        self.assertTrue(body_of(self.post('/api/microsensor_remove', {'id': 'd4e5f6'}))['ok'])
        self.assertEqual(self.requests[-1][0][5], 'c=unpair')
        self.assertNotIn('microsensor_d4e5f6', self.config_text())
        self.assertFalse(os.path.lexists(os.path.join(self.svc, 'microsensor')))
        self.assertEqual(self.post('/api/microsensor_remove', {'id': 'd4e5f6'}).status, 404)

    def test_firmware_served_once_offered(self):
        self.paired()
        self.app.own_ip = lambda: '192.168.1.2'
        self.assertTrue(body_of(self.post('/api/microsensor_update', {'id': 'all'}))['ok'])
        argv, cb = self.requests[-1]
        img = bytearray(200000)
        img[0], img[12] = 0xE9, 5
        with open(argv[5], 'wb') as f:
            f.write(bytes(img))
        cb(0, b'')
        job = self.app.ms_fw
        self.assertEqual(job['state'], 'offered')
        self.assertIn('fwget http', self.requests[-1][0][5].replace('%20', ' ').replace('%3A', ':'))
        self.assertEqual(self.call('GET', '/fw/%s.bin' % job['token']).status, 200)
        self.assertEqual(self.call('GET', '/fw/wrong.bin').status, 404)


class UpdateFollowTests(unittest.TestCase):
    """Following a micro sensor firmware update: what the log says and when it ends."""

    def st(self, fw, state='idle', err=''):
        return {'fw': fw, 'ota': {'state': state, 'err': err}}

    def test_progress_restart_and_new_version(self):
        tr = ms.update_track('1.0.15', 0)
        self.assertEqual(ms.update_step(tr, 200, self.st('1.0.15', 'downloading'), 3), (['downloading'], None))
        self.assertEqual(ms.update_step(tr, 200, self.st('1.0.15', 'installing 40 %'), 6), (['installing 40 %'], None))
        self.assertEqual(ms.update_step(tr, 200, self.st('1.0.15', 'installing 40 %'), 9), ([], None))
        self.assertEqual(ms.update_step(tr, 0, None, 12), (['restarting ...'], None))
        self.assertEqual(ms.update_step(tr, 0, None, 15), ([], None))     # said once
        self.assertEqual(ms.update_step(tr, 200, self.st('1.0.16'), 30), (['now on firmware 1.0.16'], 'done'))

    def test_a_stalled_download_is_asked_again_then_given_up(self):
        tr = ms.update_track('1.0.15', 0)
        for n in range(ms.UPDATE_TRIES - 1):
            ms.update_step(tr, 200, self.st('1.0.15', 'downloading'), 3)
            lines, out = ms.update_step(tr, 200, self.st('1.0.15', 'failed', 'the download stalled'), 6)
            self.assertEqual(out, 'retry')
        ms.update_step(tr, 200, self.st('1.0.15', 'downloading'), 9)
        lines, out = ms.update_step(tr, 200, self.st('1.0.15', 'failed', 'the download stalled'), 12)
        self.assertEqual((lines, out), (['failed: the download stalled'], 'failed'))

    def test_back_on_the_old_version(self):
        tr = ms.update_track('1.0.15', 0)
        ms.update_step(tr, 200, self.st('1.0.15', 'installing 90 %'), 3)
        ms.update_step(tr, 0, None, 6)
        lines, out = ms.update_step(tr, 200, self.st('1.0.15'), 40)
        self.assertEqual(out, 'failed')
        self.assertIn('still on firmware 1.0.15', lines[0])

    def test_timeouts_before_it_starts_are_not_a_restart(self):
        tr = ms.update_track('1.0.15', 0)
        self.assertEqual(ms.update_step(tr, 0, None, 3), ([], None))

    def test_silent_too_long_and_no_result(self):
        tr = ms.update_track('1.0.15', 0)
        ms.update_step(tr, 200, self.st('1.0.15', 'installing 10 %'), 3)
        ms.update_step(tr, 0, None, 6)
        self.assertEqual(ms.update_step(tr, 0, None, 3 + ms.UPDATE_SILENT_S + 1)[1], 'failed')
        tr = ms.update_track('1.0.15', 0)
        self.assertEqual(ms.update_step(tr, 0, None, ms.UPDATE_GIVE_UP_S + 1)[1], 'failed')


if __name__ == '__main__':
    unittest.main()


class DriverTests(unittest.TestCase):
    """microsensor.py with the fake D-Bus: what a node's answer turns into."""

    def node(self, text):
        import configparser
        import tempfile
        import microsensor
        self.mod = microsensor
        self.sent = []
        self.saved = microsensor.run_async
        microsensor.run_async = lambda argv, cb, timeout=10, **k: self.sent.append((argv, cb))
        self.addCleanup(lambda: setattr(microsensor, 'run_async', self.saved))
        cp = configparser.ConfigParser()
        cp.read_string(text)
        sec = cp.sections()[0]
        self.state = tempfile.mkdtemp()
        return microsensor.Node(fakes.sys.modules['dbus'].SystemBus(), sec, cp[sec], 8088, state_dir=self.state)

    def test_air(self):
        n = self.node('[microsensor_a1b2c3]\ntype = air\ntoken = abc\nhost = 192.168.1.50\ncustom_name = Kitchen\n')
        self.assertEqual(len(n.devices), 2)                            # temperature + CO2 alarm input
        n.poll()
        argv, cb = self.sent[-1]
        self.assertEqual(argv[4].split('&t=')[0], 'http://192.168.1.50/api/status?pi=1')
        status = {'id': 'a1b2c3', 'type': 'air', 'fw': '1.0.0', 'link': {'paired': True},
                  'air': {'ok': True, 'co2': 1400, 't': 22.5, 'rh': 51, 'level': 'bad'}}
        cb(0, (json.dumps(status) + '\n200').encode())
        self.assertEqual(n.temp['/Temperature'], 22.5)
        self.assertEqual(n.temp['/CO2'], 1400)
        self.assertEqual(n.temp['/Humidity'], 51)
        self.assertEqual(n.co2['/Alarm'], 1)
        self.assertEqual(n.co2['/Type'], 8)
        saved = load(ms.state_path(self.state, 'a1b2c3'))
        self.assertEqual(saved['status']['air']['co2'], 1400)
        self.assertEqual(saved['error'], '')
        self.assertEqual(n.hist[-1][1], 1400.0)
        n.record(status, now=time.time() + 400)                          # written every 5 min
        self.assertEqual(load(ms.hist_path(self.state, 'a1b2c3'))[-1][1:3], [1400.0, 22.5])
        ms.write_json(os.path.join(self.state, ms.ARM_FILE), {'armed': False, 'alt': 1234.4})
        n.poll()
        self.assertEqual(self.sent[-1][0][4].split('&t=')[0], 'http://192.168.1.50/api/status?pi=1&alt=1234')

    def test_presence_and_intrusion(self):
        n = self.node('[microsensor_d4e5f6]\ntype = presence\ntoken = abc\nhost = 10.0.0.9\n')
        ms.write_json(os.path.join(self.state, ms.ARM_FILE), {'armed': True})
        n.poll()
        argv, cb = self.sent[-1]
        self.assertEqual(argv[4].split('&t=')[0], 'http://10.0.0.9/api/status?pi=1&armed=1')
        self.assertRegex(argv[4], r'&t=\d{10}$')
        status = {'id': 'd4e5f6', 'type': 'presence', 'fw': '1.0.0', 'link': {'paired': True},
                  'radar': {'ok': True, 'present': True, 'moving': True, 'mv_cm': 150},
                  'alarm': {'state': 'intrusion', 'armed': True, 'intrusion': True}}
        cb(0, (json.dumps(status) + '\n200').encode())
        p = n.presence
        self.assertEqual((p['/State'], p['/Alarm'], p['/Microsensor/Intrusion']), (ms.STATE_ON, 0, 1))
        fwd = [a for a, _ in self.sent if a[4].endswith('/api/microsensor')]
        self.assertEqual(len(fwd), 1)                                  # forwarded once, on the change
        self.assertIn('event=intrusion', fwd[0][5])
        n.poll()
        self.sent[-1][1](0, (json.dumps(status) + '\n200').encode())
        self.assertEqual(len([a for a, _ in self.sent if a[4].endswith('/api/microsensor')]), 1)

    def test_wrong_sensor_and_errors(self):
        n = self.node('[microsensor_d4e5f6]\ntype = presence\ntoken = abc\nhost = 10.0.0.9\n')
        n.poll()
        self.sent[-1][1](0, b'{"id":"ffffff"}\n200')
        self.assertIn('another sensor', n.error)
        n.poll()
        self.sent[-1][1](None, b'')
        self.assertIn('no answer', n.error)
        n.poll()
        self.sent[-1][1](0, b'{"id":"d4e5f6","link":{"paired":false},"radar":{"ok":false}}\n200')
        self.assertIn('factory reset', n.error)
