"""
Settings web page: helpers and every API route, against temporary folders.
D-Bus/GLib are fakes (tests/fakes.py); `svc` and `svstat` are small shell
scripts that record how they were called. The real sockets and the real D-Bus
are exercised by tests/integration_dbus.py.
"""

import json
import os
import socket
import stat
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import config_tools as ct  # noqa: E402
import web_ui  # noqa: E402

with open(os.path.join(HERE, 'data', 'serialbattery_config.default.ini')) as f:
    SB_DEFAULT = f.read()
with open(os.path.join(HERE, '..', 'data', 'shared_drivers', 'config.ini.example')) as f:
    EXAMPLE = f.read()

CSRF = {'x-requested-with': 'venussettings'}


def basic(password, user='x'):
    import base64
    return {'authorization': 'Basic ' + base64.b64encode(('%s:%s' % (user, password)).encode()).decode()}


def body_of(resp):
    import json
    return json.loads(resp.body.decode())


class WheelsTests(unittest.TestCase):
    def test_wheels(self):
        self.assertEqual(web_ui.wheels_mm('[0, 28, 72, 91]'), [0, 28, 72, 91])
        for bad in (None, '', '[]', '[1, 2, null, 4]', '5'):
            self.assertIsNone(web_ui.wheels_mm(bad))


class HelperTests(unittest.TestCase):
    def test_hang_watchdog_restarts_a_stuck_page(self):
        calls, timers = [], []

        class FH(object):
            def register(self, sig, all_threads=False):
                calls.append(('register', sig))

            def dump_traceback_later(self, timeout, exit=False):
                calls.append(('later', timeout, exit))

        class Loop(object):
            def timeout_add_seconds(self, s, fn):
                timers.append((s, fn))
        self.assertTrue(web_ui.start_hang_watchdog(Loop(), FH()))
        self.assertIn(('register', web_ui.signal.SIGUSR1), calls)               # svc -1: the stack at any moment
        self.assertIn(('later', web_ui.HANG_START_S, True), calls)              # a start that never ends
        (every, rearm), = timers
        self.assertLess(every, web_ui.HANG_EXIT_S)
        self.assertTrue(rearm())                                                # the loop runs: armed again
        self.assertEqual(calls[-1], ('later', web_ui.HANG_EXIT_S, True))
        import faulthandler                                                     # the real one has these
        self.assertTrue(callable(faulthandler.dump_traceback_later) and callable(faulthandler.register))

    def test_to_json(self):
        import json
        obj = {'a': [1, 2.5, None, True, False, 'x"y\\z\n\té '], 'n': float('nan'),
               'nested': {'k': (1, 2)}, 3: 'int key'}
        out = json.loads(web_ui.to_json(obj))
        self.assertEqual(out['a'], [1, 2.5, None, True, False, 'x"y\\z\n\té '])
        self.assertIsNone(out['n'])
        self.assertEqual(out['nested'], {'k': [1, 2]})
        self.assertEqual(out['3'], 'int key')
        self.assertEqual(web_ui.to_json(True), 'true')               # bool is not printed as 1

    def test_forms(self):
        self.assertEqual(web_ui.parse_form('a=1&b=x%20y&c=%E2%82%AC&d=a+b&e&f=%4'),
                         {'a': '1', 'b': 'x y', 'c': '€', 'd': 'a b', 'e': '', 'f': '%4'})
        self.assertEqual(web_ui.parse_form(b'k=v%26w'), {'k': 'v&w'})

    def test_base64(self):
        self.assertEqual(web_ui.b64decode('dXNlcjpwYXNz'), b'user:pass')
        self.assertEqual(web_ui.b64decode('YTpi'), b'a:b')
        self.assertEqual(web_ui.b64decode('YTpiYw=='), b'a:bc')
        self.assertEqual(web_ui.b64decode('YTpi\n'), b'a:b')
        with self.assertRaises(ValueError):
            web_ui.b64decode('not*base64')

    def test_log_decoding(self):
        os.environ['TZ'] = 'UTC'
        time.tzset()
        stamp = '@40000000%08x%08x' % (1760932036 + 10, 0)
        self.assertEqual(web_ui.tai64n_to_epoch(stamp), 1760932036)
        lines = web_ui.decode_log('%s INFO hello\nplain line\n' % stamp)
        self.assertEqual(lines, [time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(1760932036)) + ' INFO hello',
                                 'plain line'])
        many = '\n'.join('line %d' % i for i in range(300))
        self.assertEqual(len(web_ui.decode_log(many, limit=80)), 80)

    def test_svstat(self):
        out = ('/service/fridge: up (pid 123) 45 seconds\n'
               '/service/jk: down 7 seconds, normally up\n'
               'svstat: warning: unable to open /service/x/supervise/ok: file does not exist\n')
        self.assertEqual(web_ui.parse_svstat(out), {
            '/service/fridge': {'state': 'up', 'pid': 123, 'seconds': 45},
            '/service/jk': {'state': 'down', 'pid': None, 'seconds': 7}})

    def test_unwrap(self):
        d = fakes.sys.modules['dbus']
        value = d.Dictionary({'a': d.Int32(5), 'b': d.Array([], signature='i'), 'c': d.Boolean(1),
                              'd': d.Array([d.Double(1.5), d.String('x')]), 'e': d.Byte(7)})
        self.assertEqual(web_ui.unwrap(value), {'a': 5, 'b': None, 'c': True, 'd': [1.5, 'x'], 'e': 7})
        self.assertIs(web_ui.unwrap(d.Boolean(0)), False)


class UpdateCheckStaleTests(unittest.TestCase):
    def test_updates_page_asks_again_after_10_minutes_others_after_6_hours(self):
        stale = web_ui.App.update_check_stale
        self.assertTrue(stale(None, 1.7e9, False))
        self.assertFalse(stale(1000.0, 1000.0 + 599, True))
        self.assertTrue(stale(1000.0, 1000.0 + 601, True))
        self.assertFalse(stale(1000.0, 1000.0 + 601, False))
        self.assertTrue(stale(1000.0, 1000.0 + 6 * 3600 + 1, False))


class HttpParserTests(unittest.TestCase):
    def client(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        return web_ui.Client(a, ('1.2.3.4', 5), None)

    def test_get_with_query(self):
        c = self.client()
        c.buf = b'GET /api/log?service=fridge&x=a%20b HTTP/1.1\r\nHost: x\r\nX-Requested-With: venussettings\r\n\r\n'
        r = c.parse()
        self.assertEqual((r.method, r.path, r.query), ('GET', '/api/log', {'service': 'fridge', 'x': 'a b'}))
        self.assertEqual(r.headers['x-requested-with'], 'venussettings')
        self.assertEqual(r.peer, ('1.2.3.4', 5))

    def test_post_waits_for_the_whole_body(self):
        c = self.client()
        c.buf = b'POST /api/x HTTP/1.1\r\nContent-Length: 9\r\n\r\na=1&b'
        self.assertIsNone(c.parse())
        c.buf += b'=2&cJUNK'
        r = c.parse()
        self.assertEqual(r.form, {'a': '1', 'b': '2', 'c': ''})     # body cut at Content-Length

    def test_incomplete_and_bad(self):
        c = self.client()
        c.buf = b'GET / HTTP/1.1\r\nHost'
        self.assertIsNone(c.parse())
        c.buf = b'x' * 20000
        self.assertEqual(c.parse().status, 413)
        c.buf = b'NONSENSE\r\n\r\n'
        self.assertEqual(c.parse().status, 400)
        c.buf = b'POST / HTTP/1.1\r\nContent-Length: 99999999\r\n\r\n'
        self.assertEqual(c.parse().status, 413)
        c.buf = b'POST / HTTP/1.1\r\nContent-Length: abc\r\n\r\n'
        self.assertEqual(c.parse().status, 400)

    def test_response_bytes(self):
        raw = web_ui.build_response(web_ui.Response(200, 'hé', 'text/plain', {'X-A': 'b'}))
        head, _, body = raw.partition(b'\r\n\r\n')
        self.assertTrue(head.startswith(b'HTTP/1.1 200 OK'))
        self.assertIn(b'Content-Length: 3', head)                   # UTF-8 bytes, not characters
        self.assertIn(b'X-A: b', head)
        self.assertIn(b'frame-ancestors', head)
        self.assertEqual(body, 'hé'.encode())


class AppTestCase(unittest.TestCase):
    PASSWORD = 'pw-XYZ-123'

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        t = self.tmp
        self.init = os.path.join(t, 'init.d')
        self.svc = os.path.join(t, 'service')
        self.logs = os.path.join(t, 'log')
        self.sb = os.path.join(t, 'serialbattery')
        for d in (self.init, self.svc, self.logs, self.sb, os.path.join(t, 'bin')):
            os.makedirs(d)
        for name in ('fridge', 'mopeka_standard', 'esp32_hydro', 'web_ui'):
            os.makedirs(os.path.join(self.init, name))
        os.symlink(os.path.join(self.init, 'fridge'), os.path.join(self.svc, 'fridge'))
        os.symlink(os.path.join(self.init, 'web_ui'), os.path.join(self.svc, 'web_ui'))
        self.calls = os.path.join(t, 'calls.log')
        self.script('svc', 'echo "svc $@" >> %s' % self.calls)
        self.script('svstat', 'for a in "$@"; do echo "$a: up (pid 99) 12 seconds"; done')
        self.old_path = os.environ['PATH']
        os.environ['PATH'] = os.path.join(t, 'bin') + os.pathsep + self.old_path
        self.addCleanup(lambda: os.environ.__setitem__('PATH', self.old_path))
        self.config = os.path.join(t, 'config.ini')
        with open(self.config, 'w') as f:
            f.write(EXAMPLE.split('\n[web]')[0].replace('mac = 11:22:33:44:55:77', 'mac = ED:67:39:CB:69:6C')
                    + '\n[web]\nport = 8088\npassword = %s\n' % self.PASSWORD)
        with open(os.path.join(self.sb, 'config.default.ini'), 'w') as f:
            f.write(SB_DEFAULT)
        with open(os.path.join(self.sb, 'restart.sh'), 'w') as f:
            f.write('echo restarted > %s\n' % os.path.join(t, 'sb_restarted'))
        self.rc = os.path.join(t, 'rc.local')
        self.app = self.make_app(self.PASSWORD)

    def make_app(self, password):
        return web_ui.App({'driver_config': self.config, 'init_dir': self.init, 'service_dir': self.svc,
                           'log_dir': self.logs, 'rc_local': self.rc, 'password': password,
                           'serialbattery_dir': self.sb,
                           'state_dir': os.path.join(self.tmp, 'state'),
                           'html': os.path.join(HERE, '..', 'data', 'shared_drivers', 'web', 'index.html'),
                           'dashboard_html': os.path.join(HERE, '..', 'data', 'shared_drivers', 'web', 'dashboard.html')})

    def script(self, name, body):
        path = os.path.join(self.tmp, 'bin', name)
        with open(path, 'w') as f:
            f.write('#!/bin/sh\n%s\n' % body)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def call(self, method, path, form=None, headers=None, query='', app=None):
        h = dict(headers or {})
        from_form = '&'.join('%s=%s' % (k, v) for k, v in (form or {}).items())
        req = web_ui.Request(method, path, web_ui.parse_form(query), h, from_form.encode(), ('9.9.9.9', 1))
        return (app or self.app).handle(req)

    def post(self, path, form, auth=True, csrf=True, app=None):
        h = {}
        if csrf:
            h.update(CSRF)
        if auth:
            h.update(basic(self.PASSWORD))
        return self.call('POST', path, form, h, app=app)

    def get(self, path, auth=True, query='', app=None):
        return self.call('GET', path, None, basic(self.PASSWORD) if auth else {}, query, app)

    def svc_calls(self):
        try:
            with open(self.calls) as f:
                return f.read().split('\n')[:-1]
        except OSError:
            return []

    def config_text(self):
        with open(self.config) as f:
            return f.read()


class LoginTests(AppTestCase):
    """[web] login and pin, read the way the page's start-up reads config.ini."""
    def options(self, text):
        import configparser
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string('[web]\n' + text)
        return web_ui.login_options(lambda k, d='': cp['web'].get(k, d))

    def test_the_pin_reaches_the_page(self):
        # the bug of 2.8.0 - 2.11.6: only "password" was read, so a PIN was never accepted
        opts = self.options('pin = 123456\nlogin = yes\n')
        self.assertEqual(opts, {'pin': '123456', 'password': '', 'login': True})
        app = self.make_app_with(**opts)
        self.assertTrue(body_of(self.call('GET', '/api/state', None, basic('123456'), app=app))['authed'])
        self.assertEqual(self.call('GET', '/api/dashboard', None, basic('000000'), app=app).status, 401)

    def test_login_off_by_default(self):
        # off again since 2.35.0: only login = yes turns it on
        self.assertFalse(self.options('pin = 123456\n')['login'])
        self.assertFalse(self.options('')['login'])
        self.assertTrue(self.options('pin = 123456\nlogin = yes\n')['login'])

    def test_first_pin_on_the_page(self):
        # no PIN yet: the page is read-only and offers to choose one, once
        with open(self.config, 'w') as f:
            f.write(self.config_text().replace('password = %s\n' % self.PASSWORD, ''))
        app = self.make_app_with(**self.options('login = yes\n'))
        st = body_of(self.call('GET', '/api/state', None, {}, app=app))
        self.assertFalse(st['password_set'])
        self.assertEqual(self.call('POST', '/api/camera_arm', {'armed': '1'}, dict(CSRF), app=app).status, 403)
        self.assertEqual(self.call('POST', '/api/pin_setup', {'pin': '123456'}, {}, app=app).status, 403)   # header
        self.assertEqual(self.call('POST', '/api/pin_setup', {'pin': '12345'}, dict(CSRF), app=app).status, 400)
        r = self.call('POST', '/api/pin_setup', {'pin': '123456'}, dict(CSRF), app=app)
        self.assertEqual(r.status, 200)
        self.assertIn('pin = 123456', self.config_text())
        self.assertIn('login = yes', self.config_text())
        self.assertTrue(body_of(self.call('GET', '/api/state', None, basic('123456'), app=app))['authed'])
        self.assertFalse(body_of(self.call('GET', '/api/state', None, {}, app=app))['authed'])
        # a second "first" PIN is refused: changing it needs the old one
        self.assertEqual(self.call('POST', '/api/pin_setup', {'pin': '999999'}, dict(CSRF), app=app).status, 409)
        self.assertIn('pin = 123456', self.config_text())

    def test_login_off_when_asked(self):
        opts = self.options('pin = 123456\nlogin = no\n')
        self.assertFalse(opts['login'])
        app = self.make_app_with(**opts)
        r = self.call('GET', '/api/dashboard', None, {}, app=app)
        self.assertEqual(r.status, 200)
        self.assertTrue(body_of(r)['authed'])
        self.assertFalse(body_of(r)['login'])
        ok = self.call('POST', '/api/camera_arm', {'armed': '1'}, dict(CSRF), app=app)
        self.assertEqual(ok.status, 200)                                   # no PIN needed
        self.assertEqual(self.call('POST', '/api/camera_arm', {'armed': '0'}, {}, app=app).status, 403)   # still no cross-site posts
        self.assertEqual(body_of(self.call('GET', '/api/state', None, {}, app=app))['login'], False)

    def make_app_with(self, **opts):
        return web_ui.App({'driver_config': self.config, 'init_dir': self.init, 'service_dir': self.svc,
                           'log_dir': self.logs, 'rc_local': self.rc, 'serialbattery_dir': self.sb,
                           'state_dir': os.path.join(self.tmp, 'state2'), **opts})


class AccessTests(AppTestCase):
    def test_page_is_public(self):
        r = self.get('/', auth=False)
        self.assertEqual(r.status, 200)
        self.assertIn(b'<title>', r.body)

    def test_dashboard_page_is_public(self):
        for path in ('/dashboard', '/d'):
            r = self.get(path, auth=False)
            self.assertEqual(r.status, 200)
            self.assertIn(b'<title>Van Dashboard</title>', r.body)
        self.assertEqual(self.get('/api/dashboard', auth=False).status, 401)

    def test_home_screen_icon_is_public(self):
        # the iPhone fetches the home-screen icon without the PIN; both pages point to it
        for path in ('/icon-180.png', '/apple-touch-icon.png'):
            r = self.get(path, auth=False)
            self.assertEqual(r.status, 200)
            self.assertEqual(r.ctype, 'image/png')
            self.assertTrue(r.body.startswith(b'\x89PNG'))
        for path in ('/', '/dashboard'):
            body = self.get(path, auth=False).body
            self.assertIn(b'apple-touch-icon', body)
            self.assertIn(b'apple-mobile-web-app-capable', body)

    def test_unlock_flow(self):
        r = self.call('GET', '/unlock')
        self.assertEqual(r.status, 401)
        self.assertIn('Basic', r.headers['WWW-Authenticate'])
        self.assertEqual(self.call('GET', '/unlock', headers=basic(self.PASSWORD)).status, 302)
        self.assertEqual(self.call('GET', '/unlock', headers=basic('wrong')).status, 401)

    def test_locked_without_password(self):
        r = self.get('/api/driver_config', auth=False)
        self.assertEqual(r.status, 401)
        self.assertTrue(body_of(r)['locked'])
        self.assertEqual(self.get('/api/driver_config', auth=True).status, 200)
        self.assertEqual(self.get('/api/driver_config', app=self.app).status, 200)

    def test_post_needs_csrf_header_and_password(self):
        form = {'section': 'fridge', 'f.poll_interval': '300'}
        self.assertEqual(self.post('/api/driver_config', form, csrf=False).status, 403)
        r = self.post('/api/driver_config', form, auth=False)
        self.assertEqual(r.status, 401)
        r = self.call('POST', '/api/driver_config', form, dict(CSRF, **basic('wrong')))
        self.assertEqual(r.status, 401)
        self.assertEqual(self.post('/api/driver_config', form).status, 200)

    def test_wrong_passwords_are_throttled(self):
        for i in range(5):
            self.call('POST', '/api/restart', {'target': 'fridge'}, dict(CSRF, **basic('nope%d' % i)))
        r = self.call('POST', '/api/restart', {'target': 'fridge'}, dict(CSRF, **basic(self.PASSWORD)))
        self.assertEqual(r.status, 429)
        self.assertEqual(self.svc_calls(), [])

    def test_guesses_on_any_route_count(self):
        # the page's own login checks the password with GET /api/state: guesses there count too
        for i in range(5):
            r = self.call('GET', '/api/state', headers=basic('guess%d' % i))
            self.assertFalse(body_of(r)['authed'])
        r = self.call('GET', '/api/state', headers=basic(self.PASSWORD))
        self.assertEqual(r.status, 429)
        self.assertEqual(self.call('GET', '/api/state').status, 200)        # without a password: still readable

    def test_the_pin_is_the_login(self):
        self.app.pin = self.app.password = '123456'
        self.assertTrue(body_of(self.call('GET', '/api/state', headers=basic('123456')))['authed'])
        self.assertTrue(body_of(self.call('GET', '/api/state', headers=basic('123456')))['pin_login'])
        self.assertFalse(body_of(self.call('GET', '/api/state', headers=basic('654321')))['authed'])

    def test_changing_the_pin_keeps_the_old_one_for_the_extension(self):
        with open(self.config, 'a') as f:
            f.write('\n[web]\npin = 111111\n') if '[web]' not in self.config_text() else None
        text = self.config_text()
        if 'pin = ' not in text:
            text = text.replace('[web]\n', '[web]\npin = 111111\n', 1)
            with open(self.config, 'w') as f:
                f.write(text)
        self.assertEqual(self.post('/api/driver_config', {'section': 'web', 'f.pin': '12345'}).status, 400)   # 6 digits
        self.assertEqual(self.post('/api/driver_config', {'section': 'web', 'f.pin': '222222'}).status, 200)
        web = ct.parse_ini(self.config_text())['web']
        self.assertEqual((web['pin'], web['pin_old']), ('222222', '111111'))

    def test_a_resent_wrong_password_is_one_guess(self):
        # a browser that keeps sending an old saved password must not lock the user out
        for _ in range(30):
            self.call('GET', '/api/state', headers=basic('old-password'))
        r = self.call('GET', '/api/state', headers=basic(self.PASSWORD))
        self.assertEqual(r.status, 200)
        self.assertTrue(body_of(r)['authed'])

    def test_read_only_without_a_password(self):
        app = self.make_app('')
        r = self.get('/api/driver_config', auth=False, app=app)
        self.assertEqual(r.status, 200)                          # may look, not touch
        r = self.post('/api/driver_config', {'section': 'fridge'}, auth=False, app=app)
        self.assertEqual(r.status, 403)
        self.assertIn('read-only', body_of(r)['error'])
        self.assertFalse(web_ui.App.authed(app, web_ui.Request('GET', '/', {}, basic(''), b'', None)))

    def test_unknown_routes(self):
        self.assertEqual(self.get('/api/nothing').status, 404)
        self.assertEqual(self.get('/elsewhere', auth=False).status, 404)
        self.assertEqual(self.call('DELETE', '/api/state').status, 405)


class DriverConfigTests(AppTestCase):
    def test_get_lists_sections_and_hides_secrets(self):
        d = body_of(self.get('/api/driver_config'))
        by = dict((s['section'], s) for s in d['sections'])
        self.assertEqual(sorted(by), ['esp32_hydro', 'fridge', 'io_board', 'mopeka_standard', 'web'])
        self.assertEqual(by['fridge']['values']['mac'], 'ED:67:39:CB:69:6C')
        self.assertEqual(by['web']['values']['password'], '')
        self.assertTrue(by['web']['secret_set']['password'])
        self.assertNotIn(self.PASSWORD, self.get('/api/driver_config').body.decode())

    def test_save_changes_only_what_was_sent(self):
        before = self.config_text()
        r = self.post('/api/driver_config', {'section': 'fridge', 'f.poll_interval': '300',
                                             'f.service': 'hack',
                                             'f.control': 'No'})
        self.assertEqual(r.status, 200, r.body)
        vals = ct.parse_ini(self.config_text())['fridge']
        self.assertEqual((vals['poll_interval'], vals['control']),
                         ('300', 'no'))
        self.assertEqual(vals['service'], 'fridge')                # read-only field untouched
        self.assertEqual(ct.parse_ini(self.config_text())['mopeka_standard'],
                         ct.parse_ini(before)['mopeka_standard'])
        self.assertIn('# Seconds between status reads', self.config_text())   # comments survive
        self.assertTrue(os.path.exists(self.config + '.bak'))
        self.assertEqual(self.svc_calls(), [])                     # no restart asked

    def test_save_and_restart(self):
        r = self.post('/api/driver_config', {'section': 'fridge', 'restart': '1',
                                             'f.poll_interval': '120'})
        self.assertTrue(body_of(r)['restarted'])
        self.assertEqual(self.svc_calls(), ['svc -t ' + os.path.join(self.svc, 'fridge')])
        # a service that is not enabled: saved, nothing to restart
        r = self.post('/api/driver_config', {'section': 'mopeka_standard', 'restart': '1',
                                             'f.capacity_l': '24'})
        self.assertTrue(body_of(r)['ok'])
        self.assertFalse(body_of(r)['restarted'])

    def test_validation_errors_leave_the_file_alone(self):
        before = self.config_text()
        r = self.post('/api/driver_config', {'section': 'mopeka_standard', 'f.capacity_l': 'abc',
                                             'f.empty_mm': '300', 'f.full_mm': '100'})
        self.assertEqual(r.status, 400)
        self.assertEqual(sorted(body_of(r)['errors']), ['capacity_l', 'full_mm'])
        self.assertEqual(self.config_text(), before)

    def test_blank_removes_the_key_and_secret_blank_keeps_it(self):
        self.post('/api/driver_config', {'section': 'mopeka_standard', 'f.level_curve': '0:0, 1:100',
                                         'f.median_window': ''})
        vals = ct.parse_ini(self.config_text())['mopeka_standard']
        self.assertEqual(vals['level_curve'], '0:0, 1:100')
        self.assertNotIn('median_window', vals)
        self.post('/api/driver_config', {'section': 'web', 'f.password': '', 'f.port': '9000'})
        web = ct.parse_ini(self.config_text())['web']
        self.assertEqual((web['password'], web['port']), (self.PASSWORD, '9000'))
        self.post('/api/driver_config', {'section': 'web', 'f.password': 'new pass'})
        self.assertEqual(ct.parse_ini(self.config_text())['web']['password'], 'new pass')

    def test_unknown_section(self):
        self.assertEqual(self.post('/api/driver_config', {'section': 'nope'}).status, 400)

    def test_saving_web_restarts_this_page_later(self):
        r = self.post('/api/driver_config', {'section': 'web', 'restart': '1', 'f.port': '9001'})
        self.assertTrue(body_of(r)['restarted'])
        self.assertEqual(self.svc_calls(), [])                     # after the answer was sent


class BatteryDebugTests(AppTestCase):
    def test_sampling_and_api(self):
        import test_battery_debug as tb
        name = 'com.victronenergy.battery.ttyUSB0'
        self.app.battery_names = lambda: [name]
        self.app.dbus_dump = lambda n: tb.pack(n=4, spread=0.01)
        self.assertTrue(self.app.sample_batteries())
        self.assertTrue(self.app.sample_batteries())
        self.assertEqual(self.get('/api/battery', auth=False).status, 401)       # locked like the rest
        d = body_of(self.get('/api/battery', query='window=900'))
        self.assertEqual((d['service'], d['window']), (name, 900))
        self.assertEqual(d['batteries'], [{'service': name, 'name': 'JK BMS'}])
        self.assertEqual(len(d['history']['cells']), 4)
        self.assertEqual(d['info']['values']['/Alarms/LowVoltage'], 0)
        self.assertEqual(body_of(self.get('/api/battery', query='window=abc'))['window'], 3600)
        self.assertEqual(body_of(self.get('/api/battery', query='service=nope'))['service'], name)

    def test_no_battery(self):
        self.app.battery_names = lambda: []
        d = body_of(self.get('/api/battery'))
        self.assertEqual((d['ok'], d['batteries'], d['service']), (True, [], ''))


class StarlinkApiTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.started = []
        self.saved = web_ui.starlink_hub.run_async
        web_ui.starlink_hub.run_async = lambda argv, cb, input_bytes=None, timeout=10, with_errors=False: self.started.append((argv, cb))
        self.addCleanup(lambda: setattr(web_ui.starlink_hub, 'run_async', self.saved))

    def test_views_and_locking(self):
        for path in ('/api/starlink_dashboard', '/api/starlink_energy', '/api/starlink_log', '/api/update_check', '/api/debug_result'):
            self.assertEqual(self.get(path, auth=False).status, 401, path)
        d = body_of(self.get('/api/starlink_dashboard'))
        self.assertEqual((d['ok'], d['last'], d['running']['running']), (True, None, False))
        self.assertEqual(body_of(self.get('/api/starlink_energy'))['energy']['currency'], 'EUR')
        self.assertEqual(body_of(self.get('/api/starlink_log', query='window=86400'))['stats']['count'], 0)

    def test_speed_test_button(self):
        r = self.post('/api/starlink_test', {})
        self.assertEqual(r.status, 200)
        self.assertEqual(self.post('/api/starlink_test', {}).status, 409)           # one at a time
        self.assertEqual(self.post('/api/starlink_test', {}, auth=False).status, 401)

    def test_debug_tools_only_take_safe_targets(self):
        for tool, target in (('ping', '-c 1; rm -rf /'), ('ping', ''), ('ping', 'a b'), ('dns', '$(id)'), ('http', 'file:///etc/passwd'),
                             ('http', 'https://x.example/ -o /tmp/x'), ('shell', 'ls'), ('ping', '-oProxyCommand')):
            self.assertEqual(self.post('/api/debug_start', {'tool': tool, 'target': target}).status, 400, (tool, target))
        r = self.post('/api/debug_start', {'tool': 'ping', 'target': '192.168.100.1'})
        job = body_of(r)['job']
        argv, cb = self.started[-1]
        self.assertEqual(argv[:1] + argv[-1:], ['ping', '192.168.100.1'])
        self.assertFalse(body_of(self.get('/api/debug_result', query='job=' + job))['done'])
        cb(0, b'4 packets transmitted, 4 packets received, 0% packet loss')
        res = body_of(self.get('/api/debug_result', query='job=' + job))
        self.assertTrue(res['done'] and 'packet loss' in res['out'])
        self.assertEqual(self.get('/api/debug_result', query='job=nope').status, 404)
        http = self.post('/api/debug_start', {'tool': 'http', 'target': 'https://example.com/path?a=1'})
        self.assertEqual(http.status, 200)
        self.assertEqual(self.started[-1][0][-1], 'https://example.com/path?a=1')

    def test_update_check(self):
        d = body_of(self.get('/api/update_check'))
        self.assertTrue(d['checking'] and d['latest'] is None)
        argv, cb = self.started[-1]
        self.assertIn('api.github.com/repos/mich-crypto/Venusosmods/commits/master', argv[-1])
        cb(0, b'{"sha": "' + b'a' * 40 + b'", "commit": {"message": "Fix things\\n\\nbody", "author": {"date": "2026-10-29T12:00:00Z"}}}')
        d = body_of(self.get('/api/update_check'))
        self.assertEqual((d['latest'], d['message'], d['date'][:10], d['checking']), ('a' * 40, 'Fix things', '2026-10-29', False))
        self.assertTrue(d['available'])                                  # nothing installed yet = unknown version
        self.assertEqual(body_of(self.get('/api/update_log'))['running'], False)

    def test_sender_firmware_check(self):
        d = body_of(self.get('/api/sender_fw'))
        self.assertTrue(d['checking'] and d['latest'] is None)
        argv, cb = self.started[-1]
        self.assertIn('raw.githubusercontent.com/mich-crypto/Venusosmods/master/firmware/bin/VERSION', argv[-1])
        self.assertEqual(argv[:2], ['sh', '-c'])                           # curl, then wget
        self.assertIn('wget', argv[2])
        cb(0, b'2.7\n')
        d = body_of(self.get('/api/sender_fw'))
        self.assertEqual((d['latest'], d['checking'], d['running']), ('2.7', False, False))

    def test_sender_live_view_switch(self):
        sent = []

        class Bus(object):
            answer = 0

            def call_blocking(inner, name, path, iface, method, sig, args, timeout=None):
                sent.append((name, path, int(args[0])))
                return inner.answer
        self.app._bus = Bus()
        r = self.post('/api/sender_live', {'on': '1'})
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual(sent[-1], ('com.victronenergy.tank.esp32_hydro', '/Hydro/Live', 1))
        self.post('/api/sender_live', {'on': '0'})
        self.assertEqual(sent[-1][2], 0)
        self.app._bus.answer = 2                                              # driver refused: no address yet
        self.assertEqual(self.post('/api/sender_live', {'on': '1'}).status, 409)

    def test_live_values_are_read_fresh(self):
        asked = []

        def dump(name, max_age=None):
            asked.append((name, max_age))
            return {'/Hydro/Live': 1, '/Hydro/Signal': 0.512, '/Hydro/LiveTime': 100.0, '/Level': 50}
        self.app.dbus_dump = dump
        d = body_of(self.get('/api/sender_live'))
        self.assertEqual(asked[-1], ('com.victronenergy.tank.esp32_hydro', None))      # from the cache, never waiting
        self.assertIn('com.victronenergy.tank.esp32_hydro', self.app._hot)             # which the live view keeps fresh
        self.assertEqual((d['values']['/Hydro/Signal'], d['values']['/Hydro/Live']), (0.512, 1))
        self.assertNotIn('/Level', d['values'])                                           # only the live view's paths

    def test_state_says_when_the_pi_bluetooth_is_off(self):
        class Obj(object):
            powered = False

            def Get(inner, iface, prop, dbus_interface=None, timeout=None):
                assert (iface, prop) == ('org.bluez.Adapter1', 'Powered')
                return inner.powered
        obj = Obj()

        class Bus(object):
            def get_object(inner, name, path, introspect=True):
                assert (name, path) == ('org.bluez', '/org/bluez/hci0')
                return obj
        self.app._bus = Bus()
        self.app.devices = lambda: ([], [])
        self.assertEqual(body_of(self.get('/api/state'))['bluetooth'], 'off')
        obj.powered = True
        self.app._bt = None                                           # asked at most every 10 s
        self.assertEqual(body_of(self.get('/api/state'))['bluetooth'], 'on')

    def test_a_failed_check_says_why(self):
        body_of(self.get('/api/sender_fw', query='refresh=1'))
        self.started[-1][1](1, b'curl: sh: curl: not found\nwget: wget: bad address \'raw.githubusercontent.com\'\n')
        err = body_of(self.get('/api/sender_fw'))['error']
        self.assertTrue(err.startswith('could not reach GitHub (') and 'bad address' in err, err)
        body_of(self.get('/api/update_check', query='refresh=1'))
        self.started[-1][1](None, b'')
        self.assertIn('timed out', body_of(self.get('/api/update_check'))['error'])

    def sensor_ready(self, wifi=True):
        # the water driver reaches the I/O extension over the Wi-Fi network (the only link since 2.37)
        self.values = {'/Hydro/LinkStatus': 'ok', '/Hydro/Transport': 'wifi', '/FirmwareVersion': '4.0',
                       '/Hydro/WifiIp': '192.168.1.60', '/Hydro/WifiSsid': 'Camper'}
        self.app.devices = lambda: ([{'service': 'com.victronenergy.tank.esp32_hydro', 'kind': 'tank', 'values': self.values}], [])
        self.app.dbus_dump = lambda name, max_age=None: dict(self.values)
        self.app.own_ip = lambda: '192.168.1.5'
        self.app.FW_FILE = os.path.join(self.tmp, 'fw.bin')
        sent = []

        class Bus(object):
            def call_blocking(inner, name, path, iface, method, sig, args, timeout=None):
                sent.append((name, path, str(args[0])))
                return 0
        self.app._bus = Bus()
        return sent

    def connman(self, joined=True):
        services = [
            ('/net/connman/service/wifi_b827_43616d706572_managed_psk',
             {'Type': 'wifi', 'Name': 'Camper', 'State': 'online' if joined else 'idle', 'Strength': 80, 'Security': ['psk']}),
            ('/net/connman/service/wifi_b827_4e6569676862_managed_psk',
             {'Type': 'wifi', 'Name': 'Neighbour', 'State': 'idle', 'Strength': 40, 'Security': ['psk']}),
            ('/net/connman/service/ethernet_b827_cable', {'Type': 'ethernet', 'Name': 'Wired', 'State': 'online'}),
        ]

        class Mgr(object):
            def GetServices(inner, dbus_interface=None, timeout=None):
                return services

        class Bus(object):
            def get_object(inner, name, path, introspect=True):
                return Mgr()
        self.app._bus = Bus()
        base = os.path.join(self.tmp, 'connman')
        os.makedirs(os.path.join(base, 'wifi_b827_43616d706572_managed_psk'), exist_ok=True)
        with open(os.path.join(base, 'wifi_b827_43616d706572_managed_psk', 'settings'), 'w') as f:
            f.write('[wifi_b827_43616d706572_managed_psk]\nName=Camper\nPassphrase=van-pass 123\n')
        self.app.CONNMAN_DIRS = (base,)

    def test_wifi_networks_without_connman(self):
        self.app.wifi_services = lambda: None
        r = self.get('/api/wifi_networks')
        self.assertEqual(r.status, 200)
        self.assertEqual(body_of(r), {'ok': True, 'available': False, 'pi': None, 'networks': []})

    def test_wifi_networks_and_the_pis_own(self):
        self.connman()
        d = body_of(self.get('/api/wifi_networks'))
        self.assertEqual((d['pi'], [n['name'] for n in d['networks']]), ('Camper', ['Camper', 'Neighbour']))
        self.assertNotIn('van-pass', str(d))                                  # never sent to the browser

    def test_use_the_pis_wifi_for_the_sensor(self):
        sent = self.sensor_ready(wifi=False)
        self.connman()
        cm = self.app._bus
        bus = type('B', (), {'get_object': lambda inner, *a, **k: cm.get_object(*a, **k),
                             'call_blocking': lambda inner, name, path, iface, method, sig, args, timeout=None: sent.append((name, path, str(args[0]))) or 0})()
        self.app._bus = bus
        before = self.config_text()
        r = self.post('/api/sender_use_pi_wifi', {})
        self.assertEqual(r.status, 200, r.body)
        self.assertNotIn('van-pass', r.body.decode())                         # never to the browser
        self.assertEqual(sent[-1][1:], ('/Hydro/Command', 'wifi join Camper\tvan-pass 123'))   # straight to the sensor
        self.assertEqual(self.config_text(), before)                         # no config change, no restart
        self.connman(joined=False)                                           # Pi on cable
        self.assertEqual(self.post('/api/sender_use_pi_wifi', {}).status, 409)

    def test_wifi_commands_go_straight_to_the_sensor(self):
        sent = self.sensor_ready(wifi=False)
        for c in ('wifi mode ap', 'wifi scan', 'wifi join MOS\tpw 1', 'wifi forget MOS', 'reboot'):
            self.assertEqual(self.post('/api/sender_cmd', {'c': c}).status, 200, c)
            self.assertEqual(sent[-1][1:], ('/Hydro/Command', c))
        for c in ('truma', 'truma set heat=on room=21', 'truma set water=boost', 'truma set heat=on room=21 fan=high',
                  'truma set energy=mix power=1800', 'truma set timer=on tstart=06:30 tstop=08:00 troom=19 twater=eco'):
            self.assertEqual(self.post('/api/sender_cmd', {'c': c}).status, 200, c)
        for c in ('cal save x', 'wifi mode fast', 'fwget http://x', 'reset', 'truma set room=21; reboot', 'truma set heat=maybe'):
            self.assertEqual(self.post('/api/sender_cmd', {'c': c}).status, 400, c)
        self.values['/Hydro/CommandResult'] = '[{"s":"MOS","r":-50}]'
        self.assertEqual(body_of(self.get('/api/sender_cmd'))['result'], '[{"s":"MOS","r":-50}]')

    def test_update_needs_an_answer_over_wifi(self):
        self.sensor_ready(wifi=False)
        self.values['/Hydro/LinkStatus'] = 'no answer over Wi-Fi from 192.168.1.60'
        self.assertEqual(self.post('/api/sender_update', {}).status, 409)
        self.values['/Hydro/ReadTime'] = int(time.time())                 # but its readings come in
        import starlink_hub
        orig = starlink_hub.run_async
        starlink_hub.run_async = lambda *a, **k: None
        try:
            self.assertEqual(self.post('/api/sender_update', {}).status, 200)
        finally:
            starlink_hub.run_async = orig

    def test_update_over_wifi_with_the_sensors_own_network(self):
        self.sensor_ready(wifi=False)
        self.values['/Hydro/WifiSsid'] = 'MOS'
        self.app.sender_update_running = lambda: False
        import starlink_hub
        orig = starlink_hub.run_async
        starlink_hub.run_async = lambda *a, **k: None
        try:
            self.assertEqual(self.post('/api/sender_update', {'via': 'wifi'}).status, 200)
        finally:
            starlink_hub.run_async = orig

    def test_sensor_update_sent_by_the_driver(self):
        sent = self.sensor_ready(wifi=False)
        self.assertEqual(self.post('/api/sender_update', {}).status, 200)                # default: the driver uploads it
        image = bytearray(200000)
        image[0], image[27] = 0xE9, 0x3C
        with open(self.app.FW_FILE, 'wb') as f:
            f.write(image)
        self.started[-1][1](0, b'')
        self.assertEqual(sent[-1][1:], ('/Hydro/Command', 'ota ' + self.app.FW_FILE))     # the driver sends it
        self.values.update({'/Hydro/OtaProgress': 50, '/Hydro/CommandResult': 'ota: sending 195 kB in 177-byte packets'})
        log = body_of(self.get('/api/sender_update_log'))
        self.assertEqual(log['state'], 'sent')
        self.assertIn('Sent 50 %', log['text'])
        self.values.update({'/Hydro/OtaProgress': 100, '/Hydro/CommandResult': 'ok ota done, restarting',
                            '/FirmwareVersion': '4.2', '/Hydro/LinkTime': time.time() + 1})
        log = body_of(self.get('/api/sender_update_log'))
        self.assertEqual(log['state'], 'done')
        self.assertIn('now runs firmware 4.2', log['text'])

    def test_sensor_update_says_wifi_when_the_driver_talks_over_wifi(self):
        sent = self.sensor_ready(wifi=False)
        self.values['/Hydro/Transport'] = 'wifi'
        r = body_of(self.post('/api/sender_update', {'via': 'bluetooth'}))
        self.assertIn('Wi-Fi', r['message'])
        image = bytearray(200000)
        image[0], image[27] = 0xE9, 0x3C
        with open(self.app.FW_FILE, 'wb') as f:
            f.write(image)
        self.started[-1][1](0, b'')
        self.assertEqual(sent[-1][1:], ('/Hydro/Command', 'ota ' + self.app.FW_FILE))     # the driver sends it
        text = body_of(self.get('/api/sender_update_log'))['text']
        self.assertIn('over the Wi-Fi network', text)
        self.assertNotIn('Bluetooth', text)

    def test_truma_schedule_routes(self):
        import json as _j
        sch = [{'days': [0, 1], 'start': '06:30', 'end': '08:30', 'room': 21, 'on': True}]
        self.app.send_sender_command = lambda c: (True, None, 200)
        r = self.post('/api/truma_schedules', {'schedules': _j.dumps(sch)})
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual(body_of(self.get('/api/truma_schedules'))['schedules'][0]['start'], '06:30')
        self.assertEqual(self.post('/api/truma_schedules', {'schedules': '[{"days":[]}]'}).status, 400)
        self.assertEqual(self.post('/api/truma_schedules', {'schedules': _j.dumps(sch)}, auth=False).status, 401)

    def test_system_status_route(self):
        self.app._run = lambda argv: ''
        self.app._power = None
        d = body_of(self.get('/api/system'))
        self.assertTrue(d['ok'])
        for k in ('cpu', 'load', 'temp', 'mem', 'disk', 'uptime_s', 'model', 'power', 'ip', 'venus', 'messages'):
            self.assertIn(k, d)
        self.assertIsInstance(d['messages'], list)

    def test_routes_from_route_modules_are_served(self):
        import routes_system
        for name in routes_system.ROUTES:
            method, path = name.split(' ', 1)
            resp = self.get(path) if method == 'GET' else None
            if resp is not None:
                self.assertNotEqual(resp.status, 404, name)

    def test_pi_power_from_firmware_flags_and_kernel_lines(self):
        tmp = os.path.join(self.tmp, 'throttled')
        with open(tmp, 'w') as f:
            f.write('50005\n')                                              # under-voltage now and since boot
        self.app.THROTTLED_FILE = tmp
        dmesg = '[ 1875.5] Under-voltage detected! (0x00050005)\n[ 2177.1] Under-voltage detected! (0x00050005)\n[ 2177.13] Bluetooth: hci0: Frame reassembly failed (-84)\n'
        self.app._run = lambda argv: dmesg if argv == ['dmesg'] else ''
        p = body_of(self.get('/api/state'))['power']
        self.assertEqual((p['now'], p['since_boot'], p['count'], p['known'], p['volts']), (True, True, 2, True, None))
        self.assertIsNotNone(p['last_ago'])
        self.app._power = None
        with open(tmp, 'w') as f:
            f.write('0\n')
        self.app._run = lambda argv: 'EXT5V_V volt(24)=5.13140000V' if 'pmic_read_adc' in argv else ''
        p = body_of(self.get('/api/state'))['power']
        self.assertEqual((p['now'], p['since_boot'], p['count'], p['volts']), (False, False, 0, 5.13))

    def test_hanging_upload_can_be_cancelled_and_ends_by_itself(self):
        sent = self.sensor_ready(wifi=False)
        image = bytearray(200000)
        image[0], image[27] = 0xE9, 0x3C
        with open(self.app.FW_FILE, 'wb') as f:
            f.write(image)
        self.assertEqual(self.post('/api/sender_update', {}).status, 200)
        self.started[-1][1](0, b'')
        self.assertTrue(body_of(self.get('/api/state'))['sender_update'])
        r = body_of(self.post('/api/sender_update_cancel', {}))
        self.assertTrue(r['ok'])
        self.assertEqual(sent[-1][1:], ('/Hydro/Command', 'ota cancel'))          # the driver stops sending
        self.assertFalse(body_of(self.get('/api/state'))['sender_update'])       # the page is free again
        # no progress for 4 minutes: failed by itself
        self.assertEqual(self.post('/api/sender_update', {}).status, 200)
        self.started[-1][1](0, b'')
        self.app.fw_job['moved'] = self.app.fw_job['sent'] = time.time() - 300
        self.app.fw_job['seen'] = (self.values.get('/Hydro/OtaProgress'), self.values.get('/Hydro/CommandResult'))
        self.assertFalse(body_of(self.get('/api/state'))['sender_update'])
        self.assertIn('No progress', body_of(self.get('/api/sender_update_log'))['text'])

    def test_sensor_update_over_wifi(self):
        sent = self.sensor_ready()
        self.assertEqual(self.post('/api/sender_update', {'via': 'wifi'}).status, 200)
        argv, cb = self.started[-1]
        self.assertIn('WEBPAGE-UPDATE-ONLY_devboard.bin', ' '.join(argv))   # board not known: the safe build
        self.assertEqual(self.post('/api/sender_update', {'via': 'wifi'}).status, 409)                 # one at a time
        image = bytearray(200000)
        image[0], image[27] = 0xE9, 0x3C
        with open(self.app.FW_FILE, 'wb') as f:
            f.write(image)
        cb(0, b'')
        name, path, cmd = sent[-1]
        self.assertEqual((name, path), ('com.victronenergy.tank.esp32_hydro', '/Hydro/Command'))
        url = cmd.split(' ', 1)[1]
        self.assertTrue(url.startswith('http://192.168.1.5:8088/fw/') and url.endswith('.bin'))
        fw = self.call('GET', url.split('8088', 1)[1])                                     # no password: the sensor has none
        self.assertEqual((fw.status, len(fw.body)), (200, 200000))
        self.assertEqual(self.call('GET', '/fw/0000.bin').status, 404)                    # only the one-time address
        self.values.update({'/Hydro/CommandResult': 'ok fwget: joining the Wi-Fi and downloading',
                            '/FirmwareVersion': '4.1', '/Hydro/LinkTime': time.time() + 1})
        log = body_of(self.get('/api/sender_update_log'))
        self.assertEqual(log['state'], 'done')
        self.assertIn('now runs firmware 4.1', log['text'])

    def test_reinstalling_the_same_version_finishes_too(self):
        self.sensor_ready()
        self.values['/Hydro/Uptime'] = 5000
        self.post('/api/sender_update', {'via': 'wifi'})
        image = bytearray(200000)
        image[0], image[27] = 0xE9, 0x3C
        with open(self.app.FW_FILE, 'wb') as f:
            f.write(image)
        self.started[-1][1](0, b'')
        self.values.update({'/Hydro/LinkTime': time.time() + 1})          # checked in, same version, not restarted
        self.assertEqual(body_of(self.get('/api/sender_update_log'))['state'], 'sent')
        self.values.update({'/Hydro/Uptime': 0, '/Hydro/LinkTime': time.time() + 2})   # restarted: installed again
        log = body_of(self.get('/api/sender_update_log'))
        self.assertEqual(log['state'], 'done')
        self.assertIn('installed again', log['text'])

    def test_cancelling_a_download_sends_nothing(self):
        sent = self.sensor_ready()
        self.post('/api/sender_update', {'via': 'wifi'})
        image = bytearray(200000)
        image[0], image[27] = 0xE9, 0x3C
        with open(self.app.FW_FILE, 'wb') as f:
            f.write(image)
        self.started[-1][1](0, b'')
        n = len(sent)
        self.assertTrue(body_of(self.post('/api/sender_update_cancel', {}))['ok'])
        self.assertEqual(len(sent), n)
        self.assertFalse(body_of(self.get('/api/state'))['sender_update'])

    def test_sensor_update_reports_the_sensor_error(self):
        self.sensor_ready()
        self.post('/api/sender_update', {'via': 'wifi'})
        image = bytearray(200000)
        image[0], image[27] = 0xE9, 0x3C
        with open(self.app.FW_FILE, 'wb') as f:
            f.write(image)
        self.started[-1][1](0, b'')
        self.values.update({'/Hydro/FwError': "could not join the Wi-Fi 'Camper'", '/Hydro/LinkTime': time.time() + 1})
        log = body_of(self.get('/api/sender_update_log'))
        self.assertEqual(log['state'], 'failed')
        self.assertIn("could not join the Wi-Fi 'Camper'", log['text'])

    def test_saving_says_what_was_written_and_never_shows_secrets(self):
        r = body_of(self.post('/api/driver_config', {'section': 'starlink', 'f.cap_gb': '100'}))
        self.assertTrue(r['ok'] and r['restarted'])                                  # read once at start-up: a save restarts the page
        self.assertEqual(r['saved'], {'cap_gb': '100.0'} if r['saved']['cap_gb'] == '100.0' else {'cap_gb': '100'})
        self.assertIn('cap_gb = 100', self.config_text())
        r = body_of(self.post('/api/driver_config', {'section': 'telegram', 'f.token': 'SECRET-TOKEN'}))
        self.assertEqual(r['saved'], {'token': '(hidden)'})
        self.assertNotIn('SECRET-TOKEN', str(r))
        self.assertTrue(os.path.exists(self.config + '.bak'))

    def test_optional_sections_can_be_created(self):
        d = body_of(self.get('/api/driver_config'))
        self.assertEqual(sorted(s['kind'] for s in d['optional']), ['backup_wifi', 'starlink', 'telegram'])
        r = self.post('/api/driver_config', {'section': 'telegram', 'f.enabled': 'yes', 'f.token': 'SECRET-TOKEN', 'f.chat_id': '42'})
        self.assertEqual(r.status, 200, r.body)
        text = self.config_text()
        self.assertIn('[telegram]', text)
        self.assertIn('token = SECRET-TOKEN', text)
        shown = self.get('/api/driver_config').body.decode()
        self.assertNotIn('SECRET-TOKEN', shown)                                          # never sent back to the browser
        self.assertEqual(self.post('/api/driver_config', {'section': 'nosuch', 'f.x': '1'}).status, 400)


SWITCH = 'com.victronenergy.switch.fridge_controls'


def switch_values():
    v = {'/Mgmt/ProcessName': 'fridge_venus.py', '/Connected': 1,
         '/SwitchableOutput/power/State': 1, '/SwitchableOutput/eco/State': 0}
    for ch, name, target, cur, lo, hi in (('setpoint', 'Set point 1: Fridge', 4.0, 5.5, 0.0, 8.0),
                                          ('setpoint2', 'Set point 2: Freezer', -18.0, -16.5, -20.0, -12.0)):
        base = '/SwitchableOutput/%s/' % ch
        v.update({base + 'Name': name, base + 'Settings/CustomName': name, base + 'Dimming': target, base + 'Measurement': cur,
                  base + 'Settings/DimmingMin': lo, base + 'Settings/DimmingMax': hi, base + 'Settings/StepSize': 1})
    return v


class VenusFeatureTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.app.bus_calls = self.sent

        class Bus(object):
            def call_blocking(inner, name, path, iface, method, sig, args, timeout=None):
                self.sent.append((name, path, method, sig, args[0], float(args[0])))
        self._bus = Bus()
        self.app._bus = self._bus

    # --- fridge
    def test_fridge_not_available_yet(self):
        self.app.fridge_switch = lambda: (None, {})
        self.assertEqual(body_of(self.get('/api/fridge')), {'ok': True, 'available': False})
        self.assertEqual(self.post('/api/fridge_set', {'output': 'power', 'value': '0'}).status, 409)

    def test_fridge_state_and_controls(self):
        self.app.fridge_switch = lambda: (SWITCH, switch_values())
        d = body_of(self.get('/api/fridge'))
        self.assertEqual((d['available'], d['power'], d['eco']), (True, 1, 0))
        self.assertEqual([(z['output'], z['name'], z['min'], z['max'], z['target']) for z in d['zones']],
                         [('setpoint', 'Set point 1: Fridge', 0.0, 8.0, 4.0), ('setpoint2', 'Set point 2: Freezer', -20.0, -12.0, -18.0)])
        self.assertEqual(self.post('/api/fridge_set', {'output': 'power', 'value': '0'}).status, 200)
        self.assertEqual(self.post('/api/fridge_set', {'output': 'setpoint2', 'value': '-15'}).status, 200)
        self.assertEqual([(c[1], c[5]) for c in self.sent], [('/SwitchableOutput/power/State', 0.0), ('/SwitchableOutput/setpoint2/Dimming', -15.0)])
        self.assertTrue(all(c[0] == SWITCH and c[2] == 'SetValue' and c[3] == 'v' for c in self.sent))

    def test_fridge_controls_refuse_bad_input_and_strangers(self):
        self.app.fridge_switch = lambda: (SWITCH, switch_values())
        for form in ({'output': 'setpoint', 'value': '12'}, {'output': 'setpoint2', 'value': '-5'}, {'output': 'setpoint', 'value': 'warm'},
                     {'output': 'power', 'value': '2'}, {'output': 'format_c', 'value': '1'}, {'output': 'eco', 'value': ''}):
            self.assertEqual(self.post('/api/fridge_set', form).status, 400, form)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.post('/api/fridge_set', {'output': 'power', 'value': '1'}, auth=False).status, 401)
        self.assertEqual(self.post('/api/fridge_set', {'output': 'power', 'value': '1'}, csrf=False).status, 403)
        self.assertEqual(self.get('/api/fridge', auth=False).status, 401)

    # --- which firmware file the sensor gets
    def test_sender_board_picks_the_firmware_file(self):
        self.app.sender_section = lambda: {'section': 'esp32_hydro'}
        for board, file in (('io', 'io_board'), ('devkit', 'devboard'), (None, 'devboard')):
            self.app.sender_device = lambda sec, b=board: ('com.victronenergy.tank.esp32_hydro', {'/Hydro/Board': b})
            self.assertIn('WEBPAGE-UPDATE-ONLY_%s.bin' % file, self.app.FW_URLS[self.app.sender_board()])
        self.app.sender_section = lambda: None
        self.assertEqual(self.app.sender_board(), 'devkit')

    # --- the dashboard phone's charging
    def test_phone_charging(self):
        state = {'usb': 1}
        self.app.ioboard_services = lambda: ('com.victronenergy.switch.io_board', {'/SwitchableOutput/usb/State': state['usb']}, [])
        r = body_of(self.post('/api/phone', {'level': '85', 'charging': '1'}))
        self.assertEqual(r['usb'], 0)                                          # full enough: socket off
        self.assertEqual([(c[1], c[5]) for c in self.sent], [('/SwitchableOutput/usb/State', 0.0)])
        state['usb'] = 0
        self.assertIsNone(body_of(self.post('/api/phone', {'level': '60'}))['usb'])
        self.assertEqual(body_of(self.post('/api/phone', {'level': '39'}))['usb'], 1)
        self.post('/api/phone', {'level': '50', 'camera': 'no camera permission'})
        self.assertEqual(self.app.phone['camera'], 'no camera permission')          # shown on the dashboard, also from far away
        self.assertEqual(self.post('/api/phone', {'level': '120'}).status, 400)
        self.assertEqual(self.post('/api/phone', {'level': 'x'}).status, 400)
        self.assertEqual(self.post('/api/phone', {'level': '50'}, auth=False).status, 401)

    def test_phone_watchdog_switches_usb_back_on(self):
        self.app.ioboard_services = lambda: ('com.victronenergy.switch.io_board', {'/SwitchableOutput/usb/State': 1}, [])
        self.post('/api/phone', {'level': '90'})
        self.sent.clear()
        self.app.phone_watchdog()
        self.assertEqual(self.sent, [])                                        # it reported just now
        self.app.phone['time'] -= web_ui.PHONE_SILENT_S + 1
        self.app.phone_watchdog()
        self.assertEqual([(c[1], c[5]) for c in self.sent], [('/SwitchableOutput/usb/State', 1.0)])
        self.sent.clear()
        self.app.phone_watchdog()
        self.assertEqual(self.sent, [])                                        # only once

    def test_dashboard_switches_and_relays(self):
        sw = {'/CustomName': 'GX IO', '/SwitchableOutput/output_1/State': 0, '/SwitchableOutput/output_1/Settings/Type': 1,
              '/SwitchableOutput/output_2/State': 1, '/SwitchableOutput/output_2/Settings/Type': 2}
        ours = {'/Mgmt/ProcessName': 'fridge_venus.py', '/SwitchableOutput/power/State': 1}
        self.app.dbus_dump = lambda name, max_age=None: {'com.victronenergy.switch.gx_io': sw, 'com.victronenergy.switch.fridge': ours}[name]
        self.app.relay_settings = lambda: {0: {'function': 2, 'name': None}, 1: {'function': 0, 'name': None}}
        ok = self.post('/api/dashboard_set', {'what': 'switch', 'service': 'com.victronenergy.switch.gx_io', 'output': 'output_1', 'value': '1'})
        self.assertEqual(ok.status, 200)
        self.assertEqual(self.post('/api/dashboard_set', {'what': 'relay', 'output': '0', 'value': '1'}).status, 200)
        self.assertEqual([(c[0], c[1], c[5]) for c in self.sent],
                         [('com.victronenergy.switch.gx_io', '/SwitchableOutput/output_1/State', 1.0),
                          ('com.victronenergy.system', '/Relay/0/State', 1.0)])
        for form, status in (({'what': 'switch', 'service': 'com.victronenergy.switch.gx_io', 'output': 'output_2', 'value': '1'}, 400),  # dimmer
                             ({'what': 'switch', 'service': 'com.victronenergy.switch.fridge', 'output': 'power', 'value': '0'}, 400),  # ours
                             ({'what': 'switch', 'service': 'com.victronenergy.settings', 'output': 'x', 'value': '1'}, 400),
                             ({'what': 'switch', 'service': 'com.victronenergy.switch.gx_io', 'output': '../x', 'value': '1'}, 400),
                             ({'what': 'switch', 'service': 'com.victronenergy.switch.gx_io', 'output': 'output_1', 'value': '5'}, 400),
                             ({'what': 'relay', 'output': '1', 'value': '1'}, 409),       # relay 2 is not on manual
                             ({'what': 'relay', 'output': '7', 'value': '1'}, 409)):
            self.assertEqual(self.post('/api/dashboard_set', form).status, status, form)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.post('/api/dashboard_set', {'what': 'relay', 'output': '0', 'value': '1'}, auth=False).status, 401)

    # --- the alarm camera
    def test_phone_position(self):
        post = lambda q, body: self.app.handle(web_ui.Request('POST', '/api/phone_position', web_ui.parse_form(q),
                                              {'content-type': 'application/json'}, json.dumps(body).encode(), ('9.9.9.8', 1)))
        loc = {'_type': 'location', 'lat': 52.1, 'lon': 5.2, 'tst': 1700000000, 'batt': 63}
        self.assertEqual(post('token=x', loc).status, 403)                                     # off
        self.assertTrue(body_of(self.post('/api/security_settings', {'track': 'new'}))['ok'])
        token = body_of(self.get('/api/security'))['track_token']
        self.assertFalse(body_of(self.get('/api/security'))['webhook'])                        # not a way to arm
        self.assertNotIn('track_token', body_of(self.get('/api/security', auth=False)) or {})
        self.assertIsNone(body_of(self.get('/api/geofence'))['phone'])
        r = post('token=' + token, loc)
        self.assertEqual((r.status, json.loads(r.body.decode())), (200, []))
        self.assertEqual(post('token=' + token, {'_type': 'status'}).status, 200)
        self.assertEqual(post('token=' + token, dict(loc, lat=200)).status, 400)
        p = body_of(self.get('/api/geofence'))['phone']
        self.assertEqual((p['lat'], p['lon'], p['batt']), (52.1, 5.2, 63))
        self.assertIsNone((body_of(self.get('/api/geofence', auth=False)) or {}).get('phone'))
        self.assertEqual(post('token=wrong', loc).status, 403)
        self.post('/api/security_settings', {'track': 'off'})
        self.assertEqual(post('token=' + token, loc).status, 403)
        self.assertIsNone(self.app.phone_pos.pos)

    def test_presence_webhook(self):
        self.app.security_scan = lambda: True
        alerts = []
        self.app.starlink.alert = lambda key, text, cooldown=1800: alerts.append(text) or True
        self.assertEqual(self.get('/api/presence', auth=False, query='token=x&event=arrive').status, 403)   # off
        d = body_of(self.post('/api/security_settings', {'webhook': 'new', 'webhook_hold_h': '6'}))
        self.assertTrue(d['webhook'])
        token = body_of(self.get('/api/security'))['webhook_token']
        self.assertEqual(len(token), 24)
        self.assertNotIn('webhook_token', body_of(self.get('/api/security', auth=False)) or {})
        self.assertIn('webhook_token = ' + token, self.config_text())
        self.assertIn('webhook_hold_h = 6', self.config_text())
        self.assertEqual(self.post('/api/security_settings', {'webhook_hold_h': '49'}).status, 400)
        # no PIN and no CSRF header needed, the token is enough; GET (query) and POST (form) both work
        self.post('/api/security', {'mode': 'auto'})
        self.assertEqual(self.get('/api/presence', auth=False, query='token=%s&event=dance' % token).status, 400)
        d = body_of(self.get('/api/presence', auth=False, query='token=%s&event=arrive' % token))
        self.assertEqual((d['event'], d['armed']), ('arrive', False))
        self.assertTrue(body_of(self.get('/api/security'))['phone_here'])
        d = body_of(self.post('/api/presence', {'token': token, 'event': 'leave'}, auth=False, csrf=False))
        self.assertEqual(d['event'], 'leave')
        self.assertEqual(self.app.security.hook_last['event'], 'leave')
        # wrong tokens: throttled like wrong passwords
        for i in range(5):
            self.assertEqual(self.get('/api/presence', auth=False, query='token=bad%d&event=arrive' % i).status, 403)
        self.assertEqual(self.get('/api/presence', auth=False, query='token=%s&event=arrive' % token).status, 429)
        self.app.failures.clear()
        # a new link: the old one stops working; switched off: nothing works
        body_of(self.post('/api/security_settings', {'webhook': 'new'}))
        self.assertEqual(self.get('/api/presence', auth=False, query='token=%s&event=arrive' % token).status, 403)
        self.app.failures.clear()
        body_of(self.post('/api/security_settings', {'webhook': 'off'}))
        self.assertFalse(body_of(self.get('/api/security'))['webhook'])
        self.assertNotIn('webhook_token = 1', self.config_text())

    def test_security_modes_settings_and_telegram(self):
        alerts, calls = [], []
        self.app.starlink.alert = lambda key, text, cooldown=1800: alerts.append(text) or True
        self.app.starlink.tg_ready = lambda: True
        self.app.starlink.tg = {'enabled': True, 'token': 't', 'chat_id': '42'}
        self.app.starlink.tg_call = lambda method, params, done=None, timeout=15: calls.append((method, params, done)) or True
        d = body_of(self.get('/api/security'))
        self.assertEqual((d['mode'], d['armed'], d['alarm']), ('off', False, None))
        self.assertEqual(self.post('/api/security', {'mode': 'maybe'}).status, 400)
        self.assertEqual(self.post('/api/security', {'mode': 'on', 'code': '111111'}).status, 403)   # a code sent along must be right
        self.app._code_fails.clear()
        self.assertEqual(self.post('/api/security', {'mode': 'on'}, auth=False).status, 401)
        d = body_of(self.post('/api/security', {'mode': 'on'}))
        self.assertTrue(d['armed'])
        self.assertTrue(self.app.camera.armed)                       # the dashboard phone watches
        # settings: saved in [security] and applied at once
        self.assertEqual(self.post('/api/security_settings', {'interval_s': '45'}).status, 403)    # armed: the code first
        self.assertEqual(self.post('/api/security_settings', {'phone_mac': 'xx', 'code': '123456'}).status, 400)
        self.assertEqual(self.post('/api/security_settings', {'interval_s': '5', 'code': '123456'}).status, 400)
        self.app.security_scan = lambda: True
        d = body_of(self.post('/api/security_settings', {'phone_mac': 'AA:BB:CC:DD:EE:FF', 'interval_s': '45',
                                                         'trigger_movement': '0', 'code': '123456'}))
        self.assertEqual((d['phone_mac'], d['interval_s'], d['triggers']['movement']), ('aa:bb:cc:dd:ee:ff', 45, False))
        with open(self.config) as f:
            text = f.read()
        self.assertIn('[security]', text)
        self.assertIn('phone_mac = aa:bb:cc:dd:ee:ff', text)
        self.assertFalse(self.app.camera.armed)                      # movement is no trigger now
        # the engine starts: alarm, Telegram text, photo request and live location
        self.app.notifier.last['gps'] = {'lat': 47.1, 'lon': 8.2}
        snaps = iter([{'dcdc': [{'name': 'Orion', 'state': 0, 'mode': 1}]}, {'dcdc': [{'name': 'Orion', 'state': 3, 'mode': 1}]}])
        self.app.notify_snapshot = lambda: dict(next(snaps), batteries=[], alarms=[], gps={'lat': 47.1, 'lon': 8.2})
        self.app.notify_check()
        self.assertIsNone(self.app.security.alarm)
        self.app.notify_check()
        self.assertEqual(self.app.security.alarm['reason'], 'engine')
        self.assertIn('ALARM in the van: Orion XS (engine started)', alerts[-1])
        self.assertTrue(self.app.camera.pending())
        self.assertTrue(self.app.camera.armed)                       # a running alarm always takes photos
        self.assertEqual(calls[-1][0], 'sendLocation')
        self.assertEqual(calls[-1][1]['live_period'], 86400)
        calls[-1][2]({'ok': True, 'result': {'message_id': 77}})
        self.assertEqual(self.app.security.live_message, 77)
        self.app.security.last_report = 0
        self.app._tg_polled = time.time()
        self.app.security_tick()
        self.assertEqual(calls[-1][0], 'editMessageLiveLocation')
        d = body_of(self.get('/api/security'))
        self.assertEqual((d['reason_text'], d['gps'], d['telegram']), ('Orion XS (engine started)', True, True))
        # "disarm" from the owner's chat over Telegram
        self.app._tg_polled = 0
        self.app.security_tick()
        method, params, done = calls[-1]
        self.assertEqual(method, 'getUpdates')
        now = int(time.time())
        done({'ok': True, 'result': [{'update_id': 10, 'message': {'chat': {'id': 9}, 'text': 'disarm', 'date': now}},
                                     {'update_id': 11, 'message': {'chat': {'id': 42}, 'text': 'status', 'date': now}}]})
        self.assertIsNotNone(self.app.security.alarm)                # a stranger cannot disarm
        self.assertIn('ALARM', alerts[-1])
        self.assertEqual(self.app.security.tg_offset, 12)
        self.app._tg_busy = False
        self.app.telegram_poll()
        self.assertEqual(calls[-1][1]['offset'], 12)
        calls[-1][2]({'ok': True, 'result': [{'update_id': 12, 'message': {'chat': {'id': 42}, 'text': 'Disarm', 'date': now}}]})
        self.assertEqual((self.app.security.mode, self.app.security.alarm), ('off', None))
        self.assertIn('Alarm stopped', alerts[-1])
        self.app.telegram_command('code')
        self.assertEqual(alerts[-1], '🔑 The disarm code is 123456 (the first code).')
        self.assertFalse(self.app.camera.armed)
        # the test button and disarm on the page
        self.assertIsNotNone(body_of(self.post('/api/security', {'action': 'test'}))['alarm'])
        self.assertEqual(self.post('/api/security', {'action': 'disarm'}).status, 403)       # the code is needed
        self.assertEqual(self.post('/api/security', {'mode': 'off', 'code': '999'}).status, 403)
        self.assertIsNotNone(self.app.security.alarm)
        self.assertIsNone(body_of(self.post('/api/security', {'action': 'disarm', 'code': '123456'}))['alarm'])
        # a new code: needs the current one
        self.assertEqual(self.post('/api/security_settings', {'disarm_code': '4711', 'code': '1'}).status, 403)
        self.assertEqual(self.post('/api/security_settings', {'disarm_code': '47', 'code': '123456'}).status, 400)
        self.assertEqual(self.post('/api/security_settings', {'disarm_code': '4711', 'code': '123456'}).status, 200)
        self.assertEqual(body_of(self.post('/api/security', {'mode': 'on'}))['mode'], 'on')
        self.assertEqual(self.post('/api/camera_arm', {'armed': '0', 'code': '123456'}).status, 403)
        self.assertEqual(self.post('/api/camera_arm', {'armed': '0', 'code': '4711'}).status, 200)
        # 5 wrong codes: locked for 5 minutes, even the right one
        self.post('/api/security', {'mode': 'on'})
        for _ in range(5):
            self.post('/api/security', {'mode': 'off', 'code': '0000'})
        self.assertEqual(self.post('/api/security', {'mode': 'off', 'code': '4711'}).status, 429)
        self.assertIn('wrong alarm codes', alerts[-1])

    def test_iphone_over_bluetooth(self):
        import io_board
        path = os.path.join(self.tmp, 'phone_ble.json')
        self.app.PHONE_BLE_FILE = path
        self.app.starlink.alert = lambda key, text, cooldown=1800: True
        self.assertIsNone(body_of(self.get('/api/security'))['ble'])
        io_board.write_phone({'paired': True, 'pairing': False, 'seen': 12, 'rssi': -61}, path)
        self.assertEqual(self.post('/api/security', {'mode': 'auto'}).status, 200)
        self.app.security_scan()                                       # no Wi-Fi address: Bluetooth decides
        d = body_of(self.get('/api/security'))
        self.assertEqual((d['phone_ble'], d['phone_here'], d['phone_how'], d['armed']), (True, True, 'bluetooth', False))
        self.assertEqual(d['ble']['rssi'], -61)
        io_board.write_phone({'paired': True, 'seen': 400}, path)       # not seen for almost 7 minutes
        self.app.security_scan()
        self.assertFalse(body_of(self.get('/api/security'))['phone_here'])
        io_board.write_phone({'paired': True, 'seen': 5}, path, now=time.time() - 600)   # the board does not answer
        self.app.security_scan()
        self.assertFalse(body_of(self.get('/api/security'))['phone_here'])              # no verdict: unchanged
        sent = []
        self.app.send_sender_command = lambda c: sent.append(c) or (True, None, 200)
        self.assertEqual(self.post('/api/security_phone', {'action': 'nonsense'}).status, 400)
        self.assertEqual(self.post('/api/security_phone', {'action': 'pair'}).status, 200)
        self.assertEqual(sent, ['phone pair'])
        self.assertTrue(web_ui.App.SENDER_CMD.match('phone forget'))
        self.assertTrue(web_ui.App.SENDER_CMD.match('grey threshold 800'))
        self.assertFalse(web_ui.App.SENDER_CMD.match('grey threshold 8; reboot'))

    def test_alarm_in_venus_os_and_van_moved(self):
        published = []

        class Dev(object):
            def publish(inner, level, name=None):
                published.append((level, name))

            def mark_seen(inner):
                pass
        self.app.alarm_dev = Dev()
        self.app.starlink.alert = lambda key, text, cooldown=1800: True
        self.app.camera.ask = lambda: None
        self.assertEqual(self.post('/api/security', {'mode': 'on'}).status, 200)
        self.assertEqual(published[-1], (0, 'Van alarm'))
        gps = [{'lat': 47.0, 'lon': 8.0}]
        self.app.notify_snapshot = lambda: {'dcdc': [], 'batteries': [], 'alarms': [], 'gps': gps[0]}
        self.app.notify_check()
        self.assertIsNone(self.app.security.alarm)                    # the spot where it was armed
        gps[0] = {'lat': 47.0, 'lon': 8.001}                          # 76 m: within 200 m
        self.app.notify_check()
        self.assertIsNone(self.app.security.alarm)
        gps[0] = {'lat': 47.01, 'lon': 8.0}                           # 1.1 km away
        self.app.notify_check()
        self.assertEqual(self.app.security.alarm['reason'], 'geofence')
        self.assertEqual(published[-1], (2, 'Alarm triggered: movement (geofence)'))
        self.assertEqual(self.post('/api/security', {'action': 'disarm', 'code': '123456'}).status, 200)
        self.assertEqual(published[-1], (0, 'Van alarm'))
        self.assertIsNone(self.app.security.arm_pos)

    def test_camera_photo_alarm_and_telegram(self):
        jpeg = b'\xff\xd8\xff\xe0' + b'x' * 400 + b'\xff\xd9'
        sent = []
        self.app.starlink.send_photo = lambda path, caption: sent.append((path, caption)) or True
        photo = lambda reason, extra='', ctype='image/jpeg', auth=True: self.app.handle(web_ui.Request(
            'POST', '/api/camera_photo', web_ui.parse_form('reason=' + reason + extra),
            dict(CSRF, **({'content-type': ctype}), **(basic(self.PASSWORD) if auth else {})), jpeg, ('9.9.9.9', 1)))
        self.assertEqual(photo('motion').status, 200)
        self.assertEqual(sent, [])                                             # not armed: stored only
        self.assertEqual(self.post('/api/camera_arm', {'armed': '1'}).status, 200)
        self.assertEqual(photo('motion').status, 200)
        self.assertEqual(len(sent), 1)
        self.assertIn('ALARM: movement (camera)', sent[0][1])               # armed: movement starts the alarm
        self.assertTrue(self.app.security.alarm)
        self.assertEqual(photo('motion').status, 200)
        self.assertEqual(len(sent), 1)                                         # 30 s between Telegram photos
        rid = body_of(self.post('/api/camera_request', {}))['request']
        self.assertEqual(self.app.camera.pending(), rid)
        self.assertEqual(photo('request', '&req=' + rid).status, 200)
        self.assertIsNone(self.app.camera.pending())
        d = body_of(self.get('/api/camera'))
        self.assertTrue(d['armed'])
        self.assertEqual(len(d['photos']), 4)
        img = self.get('/api/camera_image', query='id=' + d['photos'][0]['id'])
        self.assertEqual((img.status, img.ctype, img.body), (200, 'image/jpeg', jpeg))
        self.assertEqual(self.get('/api/camera_image', query='id=../alarm').status, 404)
        self.assertEqual(self.get('/api/camera_image', auth=False).status, 401)         # photos need the PIN
        self.assertEqual(photo('motion', ctype='text/plain').status, 400)
        self.assertEqual(photo('motion', auth=False).status, 401)
        self.assertEqual(self.post('/api/camera_arm', {'armed': 'yes'}).status, 400)

    # --- dashboard Victron controls
    def victron(self, name):
        return {'com.victronenergy.vebus.ttyS3': {'/Mode': 3, '/ModeIsAdjustable': 1, '/Ac/ActiveIn/CurrentLimit': 6.0,
                                                  '/Ac/ActiveIn/CurrentLimitIsAdjustable': 1},
                'com.victronenergy.solarcharger.ttyS1': {'/Mode': 1},
                'com.victronenergy.dcdc.ttyS2': {'/State': 0}}[name]

    def test_dashboard_controls(self):
        self.app.dbus_dump = lambda name, max_age=None: self.victron(name)
        for form in ({'what': 'multi_mode', 'service': 'com.victronenergy.vebus.ttyS3', 'value': '1'},
                     {'what': 'multi_limit', 'service': 'com.victronenergy.vebus.ttyS3', 'value': '10'},
                     {'what': 'solar_mode', 'service': 'com.victronenergy.solarcharger.ttyS1', 'value': '4'}):
            self.assertEqual(self.post('/api/dashboard_set', form).status, 200, form)
        self.assertEqual([(c[0].split('.')[2], c[1], c[5]) for c in self.sent],
                         [('vebus', '/Mode', 1.0), ('vebus', '/Ac/ActiveIn/CurrentLimit', 10.0), ('solarcharger', '/Mode', 4.0)])

    def test_dashboard_controls_refuse(self):
        self.app.dbus_dump = lambda name, max_age=None: self.victron(name)
        for form, status in (({'what': 'multi_mode', 'service': 'com.victronenergy.vebus.ttyS3', 'value': '5'}, 400),
                             ({'what': 'multi_mode', 'service': 'com.victronenergy.vebus.ttyS3', 'value': '2.5'}, 400),
                             ({'what': 'multi_limit', 'service': 'com.victronenergy.vebus.ttyS3', 'value': '200'}, 400),
                             ({'what': 'multi_mode', 'service': 'com.victronenergy.solarcharger.ttyS1', 'value': '4'}, 400),
                             ({'what': 'solar_mode', 'service': 'com.victronenergy.solarcharger.ttyS1', 'value': '2'}, 400),
                             ({'what': 'dcdc_mode', 'service': 'com.victronenergy.dcdc.ttyS2', 'value': '4'}, 409),
                             ({'what': 'settings', 'service': 'com.victronenergy.settings', 'value': '1'}, 400)):
            self.assertEqual(self.post('/api/dashboard_set', form).status, status, form)
        self.assertEqual(self.sent, [])
        form = {'what': 'solar_mode', 'service': 'com.victronenergy.solarcharger.ttyS1', 'value': '4'}
        self.assertEqual(self.post('/api/dashboard_set', form, auth=False).status, 401)
        self.assertEqual(self.post('/api/dashboard_set', form, csrf=False).status, 403)

    # --- I/O board
    def ioboard(self):
        base = '/SwitchableOutput/%s/'
        v = {'/Mgmt/ProcessName': 'io_board.py', '/Connected': 1, '/CustomName': 'I/O board',
             '/IoBoard/BatteryVoltage': 12.7, '/IoBoard/Mains': 1}
        for ch, name, state in (('ebl', '12 V system', 1), ('out1', 'Output 1', 0), ('out2', 'Output 2', 0), ('usb', 'USB socket', 1)):
            v.update({base % ch + 'Name': name, base % ch + 'State': state, base % ch + 'Status': 0x09 if state else 0})
        others = [('com.victronenergy.digitalinput.io_board_in1', {'/CustomName': 'Gas alarm', '/Alarm': 0, '/State': 8}),
                  ('com.victronenergy.temperature.io_board_climate', {'/CustomName': 'Living area', '/Temperature': 19.5,
                                                                      '/Humidity': 55, '/DewPoint': 10.2, '/Connected': 1})]
        return 'com.victronenergy.switch.io_board', v, others

    def test_ioboard_not_running(self):
        self.app.ioboard_services = lambda: (None, {}, [])
        self.assertEqual(body_of(self.get('/api/ioboard')), {'ok': True, 'available': False})
        self.assertEqual(self.post('/api/ioboard_set', {'output': 'ebl', 'value': '0'}).status, 409)

    def test_ioboard_state_and_controls(self):
        self.app.ioboard_services = self.ioboard
        d = body_of(self.get('/api/ioboard'))
        self.assertEqual([(o['output'], o['state']) for o in d['outputs']], [('ebl', 1), ('out1', 0), ('out2', 0), ('usb', 1)])
        self.assertEqual(d['io']['BatteryVoltage'], 12.7)
        self.assertEqual(d['climate']['rh'], 55)
        self.assertEqual(d['inputs'][0]['name'], 'Gas alarm')
        self.assertEqual(self.post('/api/ioboard_set', {'output': 'out1', 'value': '1'}).status, 200)
        self.assertEqual([(c[0], c[1], c[5]) for c in self.sent],
                         [('com.victronenergy.switch.io_board', '/SwitchableOutput/out1/State', 1.0)])
        for form in ({'output': 'out3', 'value': '1'}, {'output': 'usb', 'value': '2'}, {'output': 'ebl', 'value': ''}):
            self.assertEqual(self.post('/api/ioboard_set', form).status, 400, form)
        self.assertEqual(self.post('/api/ioboard_set', {'output': 'usb', 'value': '1'}, auth=False).status, 401)
        self.assertEqual(self.post('/api/ioboard_set', {'output': 'usb', 'value': '1'}, csrf=False).status, 403)

    # --- Starlink as a Venus OS device
    def test_starlink_in_venus_os(self):
        hub = self.app.starlink
        hub.time, hub.status = hub.clock(), starlink_status(drop_rate=0.0, latency_ms=30.0)
        self.assertTrue(self.app.publish_starlink())
        svc = self.app.starlink_dev.service
        self.assertEqual(svc.name, 'com.victronenergy.tank.starlink')
        self.assertEqual((svc['/Level'], svc['/Starlink/Label'], svc['/Starlink/State']), (96, 'Excellent', 'Connected'))
        self.assertEqual((svc['/Starlink/DownMbps'], svc['/Starlink/LatencyMs'], svc['/Connected']), (184.5, 30.0, 1))
        hub.status = starlink_status(state='Outage: obstructed')
        self.app.publish_starlink()
        self.assertEqual((svc['/Level'], svc['/Starlink/Label']), (0, 'Offline'))
        self.assertIn('/Starlink/DropPercent', svc.paths_at_register)                # paths exist before registering

    def test_starlink_in_venus_os_can_be_switched_off(self):
        app = web_ui.App({'driver_config': self.config, 'init_dir': self.init, 'service_dir': self.svc, 'log_dir': self.logs,
                          'rc_local': self.rc, 'password': self.PASSWORD, 'state_dir': os.path.join(self.tmp, 's2'),
                          'starlink': {'venus_service': 'no'}})
        app.starlink.status, app.starlink.time = starlink_status(), app.starlink.clock()
        app.publish_starlink()
        self.assertIsNone(app.starlink_dev)

    # --- gas sensor battery
    def test_mopeka_battery_is_recorded_and_warned_about(self):
        app = self.app
        app.starlink.tg.update(enabled=True, token='T', chat_id='1')
        sent = []
        app.starlink.flush = lambda: sent.append(list(app.starlink.queue))
        app.mopeka_values = lambda: {'/BatteryVoltage': 2.45, '/Mopeka/BatteryPercent': 55}
        app.record_mopeka()
        self.assertEqual(sent, [])
        app.mopeka_values = lambda: {'/BatteryVoltage': 2.12, '/Mopeka/BatteryPercent': 12}
        app.record_mopeka()
        app.record_mopeka()                                                           # once per half day, not every look
        self.assertEqual(len(sent), 1)
        self.assertIn('battery is low: 12 %', sent[0][0])
        d = body_of(self.get('/api/mopeka_battery'))
        self.assertEqual((d['available'], d['percent'], d['low_at'], len(d['series'])), (True, 12, 20, 3))
        self.assertEqual(d['series'][-1][1:], [2.12, 12])
        app.mopeka_values = lambda: None
        self.assertEqual(body_of(self.get('/api/mopeka_battery'))['available'], False)


def starlink_status(**kw):
    import starlink as sl
    import test_starlink as tsl
    st = sl.decode_reply(sl.frame(tsl.status_message(latency=kw.pop('latency_ms', 31.5))))
    st.update(kw)
    return st


class NoWaitTests(AppTestCase):
    """The page server answers one request at a time: a request that waits on D-Bus holds up every page. With the
    background cache warm, no live control and no page read may make a waiting read; a write is one SetValue to
    the device, its new value is in the cache at once, and the device is read again soon (hot), without waiting."""

    IO = 'com.victronenergy.switch.io_board'
    GX = 'com.victronenergy.switch.gx_io'
    VEBUS = 'com.victronenergy.vebus.ttyS3'
    SOLAR = 'com.victronenergy.solarcharger.ttyS1'
    WATER = 'com.victronenergy.tank.esp32_hydro'

    def setUp(self):
        super().setUp()
        self.waits, self.asyncs, self.writes = [], [], []
        test = self

        class Obj(object):
            def __init__(self, name, path):
                self.name, self.path = name, path

            def GetValue(self, **kw):
                if 'reply_handler' in kw:
                    test.asyncs.append(self.name)
                    return None
                test.waits.append((self.name, self.path))
                raise web_ui.dbus.exceptions.DBusException('a request waited on D-Bus')

        class Bus(object):
            def list_names(inner):
                return list(test.services)

            def get_object(inner, name, path, introspect=True):
                return Obj(name, path)

            def call_blocking(inner, name, path, iface, method, sig, args, timeout=None):
                test.writes.append((name, path, args[0]))
                return 0
        base = '/SwitchableOutput/%s/'
        io = {'/Mgmt/ProcessName': 'io_board.py', '/Connected': 1, '/CustomName': 'I/O board'}
        for ch in ('ebl', 'out1', 'out2', 'usb'):
            io.update({base % ch + 'Name': ch, base % ch + 'State': 1, base % ch + 'Status': 9})
        gx = {'/Mgmt/ProcessName': 'dbus-systemcalc', base % 'output_1' + 'State': 0, base % 'output_1' + 'Settings/Type': 1,
              base % 'output_1' + 'Name': 'Relay'}
        self.services = {
            self.IO: io, self.GX: gx, SWITCH: switch_values(),
            self.VEBUS: {'/Mode': 3, '/ModeIsAdjustable': 1, '/Ac/ActiveIn/CurrentLimit': 6.0, '/Ac/ActiveIn/CurrentLimitIsAdjustable': 1},
            self.SOLAR: {'/Mode': 1},
            self.WATER: {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/Level': 50, '/Hydro/CommandResult': 'ok old'},
            'com.victronenergy.digitalinput.io_board_in1': {'/Mgmt/ProcessName': 'io_board.py', '/CustomName': 'Gas', '/State': 8},
            'com.victronenergy.temperature.io_board_climate': {'/Mgmt/ProcessName': 'io_board.py', '/Temperature': 19.0},
        }
        now = web_ui.time.time()
        self.app._dumps = dict((n, (now, dict(v))) for n, v in self.services.items())
        self.app._relays = (now, {0: {'function': web_ui.RELAY_MANUAL, 'name': None}})
        self.app._bus = Bus()

    def test_no_live_control_or_page_read_waits_on_dbus(self):
        writes = [
            ('/api/ioboard_set', {'output': 'out1', 'value': '0'}),
            ('/api/dashboard_set', {'what': 'switch', 'service': self.GX, 'output': 'output_1', 'value': '1'}),
            ('/api/dashboard_set', {'what': 'relay', 'output': '0', 'value': '1'}),
            ('/api/dashboard_set', {'what': 'multi_mode', 'service': self.VEBUS, 'value': '1'}),
            ('/api/dashboard_set', {'what': 'multi_limit', 'service': self.VEBUS, 'value': '10'}),
            ('/api/dashboard_set', {'what': 'solar_mode', 'service': self.SOLAR, 'value': '4'}),
            ('/api/fridge_set', {'output': 'power', 'value': '0'}),
            ('/api/fridge_set', {'output': 'setpoint', 'value': '5'}),
            ('/api/sender_cmd', {'c': 'truma set heat=on room=21 fan=eco'}),
        ]
        for path, form in writes:
            r = self.post(path, form)
            self.assertEqual(r.status, 200, (path, form, r.body))
        for path in ('/api/dashboard', '/api/ioboard', '/api/fridge', '/api/state', '/api/sender_cmd'):
            self.assertEqual(self.get(path).status, 200, path)
        self.assertEqual(self.waits, [])
        self.assertEqual(len(self.writes), len(writes))                       # one call per control

    def test_a_write_is_in_the_cache_at_once_and_the_device_is_read_soon(self):
        self.post('/api/ioboard_set', {'output': 'out1', 'value': '0'})
        self.assertEqual(self.app.dbus_dump(self.IO)['/SwitchableOutput/out1/State'], 0)
        self.assertIn(self.IO, self.app._hot)
        self.app.poll_fast()
        self.assertIn(self.IO, self.asyncs)                                    # asked without waiting
        # a read sent before the write answers late with the old state: the new one stays
        self.app._asked[self.IO] = web_ui.time.time() - 5
        self.app._pending.discard(self.IO)
        self.app._dumped(self.IO, dict(self.services[self.IO]))
        self.assertEqual(self.app.dbus_dump(self.IO)['/SwitchableOutput/out1/State'], 0)

    def test_a_command_answer_is_not_the_old_one(self):
        self.post('/api/sender_cmd', {'c': 'truma set heat=on room=21 fan=eco'})
        self.assertIsNone(body_of(self.get('/api/sender_cmd'))['result'])       # not "ok old" from before
        self.assertIn(self.WATER, self.app._hot)

    def test_open_pages_are_told_about_a_change(self):
        pushed = []
        page = type('S', (), {'push': lambda s, text: pushed.append(text)})()
        self.app.streams.add(page)
        flush = []
        web_ui.GLib.timeout_add = lambda ms, fn: flush.append(fn) or 1
        self.addCleanup(lambda: setattr(web_ui.GLib, 'timeout_add', lambda *a: 1))
        new = dict(self.services[self.IO], **{'/SwitchableOutput/out2/State': 0})
        self.app._dumped(self.IO, new)                                         # a wall switch: State changed
        self.app._dumped(self.VEBUS, dict(self.services[self.VEBUS]))          # nothing a page shows changed
        self.assertEqual(len(flush), 1)
        flush[0]()
        self.assertEqual(pushed, ['event: changed\ndata: {"s":["%s"]}\n\n' % self.IO])

    def test_change_stream_over_a_socket(self):
        import socket
        page, server_side = socket.socketpair()
        self.addCleanup(page.close)
        client = web_ui.Client(server_side, ('9.9.9.9', 1), self.app)
        auth = basic(self.PASSWORD)['authorization']
        page.sendall(('GET /api/events HTTP/1.1\r\nAuthorization: %s\r\n\r\n' % auth).encode())
        client.on_read(None, None)
        self.assertIn(client, self.app.streams)
        self.assertIsNone(client.timeout_id)                                   # no 20 s limit for a stream
        client.on_writable(None, None)
        self.app.push_all('event: changed\ndata: {}\n\n')
        client.on_writable(None, None)
        self.assertFalse(client.closed)                                        # stays open after sending
        page.settimeout(1)
        got = page.recv(4096).decode()
        self.assertTrue(got.startswith('HTTP/1.1 200 OK\r\nContent-Type: text/event-stream'), got)
        self.assertIn('event: changed', got)
        page.close()                                                           # the page goes away
        client.on_stream_read(None, None)
        self.assertNotIn(client, self.app.streams)

    def test_the_heater_age_counter_is_not_a_change(self):
        self.assertEqual(web_ui.push_value('/Hydro/Truma', '{"en": 1, "ago": 3, "room": 4}'),
                         web_ui.push_value('/Hydro/Truma', '{"en": 1, "ago": 5, "room": 4}'))
        self.assertNotEqual(web_ui.push_value('/Hydro/Truma', '{"ago": 3, "room": 4}'),
                            web_ui.push_value('/Hydro/Truma', '{"ago": 3, "room": 5}'))

    def test_change_stream_needs_the_login_and_is_capped(self):
        self.assertEqual(self.get('/api/events', auth=False).status, 401)
        self.assertIsInstance(self.get('/api/events'), web_ui.Stream)
        class Old(object):
            closed = False

            def __init__(self, at):
                self.stream_at = at

            def close(self):
                self.closed = True
        old = [Old(i) for i in range(self.app.MAX_STREAMS)]
        self.app.streams.update(old)
        self.assertIsInstance(self.get('/api/events'), web_ui.Stream)      # full: the oldest makes room
        self.assertTrue(old[0].closed)
        self.assertNotIn(old[0], self.app.streams)
        self.assertFalse(old[1].closed)


class NotificationTests(AppTestCase):
    class Bus(object):
        def __init__(self, services):
            self.services = services

        def list_names(self):
            return list(self.services)

    SERVICES = {
        'com.victronenergy.battery.ttyUSB0': {'/ProductName': 'JK BMS', '/Soc': 17.0, '/Alarms/LowSoc': 1, '/Alarms/HighVoltage': 0},
        'com.victronenergy.gps.ttyUSB1': {'/Position/Latitude': 52.1, '/Position/Longitude': 5.2, '/Fix': 1},
        'com.victronenergy.dcdc.ttyS3': {'/ProductName': 'Orion XS', '/State': 3, '/Mode': 1, '/Dc/0/Voltage': 13.9, '/Dc/0/Current': 18.5},
        'com.victronenergy.temperature.sensor': {'/Temperature': -2.5, '/TemperatureType': 4, '/Connected': 1},
        'com.victronenergy.settings': {'/Alarms/Fake': 2},
        'com.victronenergy.tank.mopeka': {'/Level': 50},
    }

    def setUp(self):
        AppTestCase.setUp(self)
        self.app._bus = self.Bus(self.SERVICES)
        self.app.dbus_dump = lambda name: dict(self.SERVICES[name])

    def test_geofence_page_data_and_settings(self):
        self.assertEqual(self.post('/api/fence_set', {'radius': '300'}, auth=False).status, 401)
        self.app.notify_check()
        d = body_of(self.get('/api/geofence'))
        self.assertEqual((d['home'], d['radius'], d['armed'], d['gps_found'], d['gps_fix']), (None, 200, False, True, True))
        self.assertEqual(d['gps'], {'lat': 52.1, 'lon': 5.2})
        self.assertEqual(len(d['track']), 1)                                   # the first position starts the trail
        self.app.notify_check()
        self.assertEqual(len(body_of(self.get('/api/geofence'))['track']), 1)  # standing still adds nothing
        self.assertEqual(self.post('/api/fence_set', {'radius': '10'}).status, 400)
        self.assertEqual(self.post('/api/fence_set', {'radius': 'far'}).status, 400)
        self.assertEqual(self.post('/api/fence_set', {}).status, 400)
        self.assertEqual(self.post('/api/fence_set', {'radius': '350'}).status, 200)
        self.assertEqual(ct.parse_ini(self.config_text())['security']['fence_m'], '350')
        self.assertEqual(body_of(self.get('/api/geofence'))['radius'], 350)      # applied without a restart
        # armed: the spot is where the van is; changing the distance needs the code
        self.app.starlink.alert = lambda key, text, cooldown=1800: True
        self.assertEqual(self.post('/api/security', {'mode': 'on'}).status, 200)
        self.app.notify_check()
        d = body_of(self.get('/api/geofence'))
        self.assertEqual((d['home'], d['distance_m'], d['state'], d['armed'], d['on']), ({'lat': 52.1, 'lon': 5.2}, 0, 'in', True, True))
        self.assertEqual(self.post('/api/fence_set', {'radius': '5000'}).status, 403)
        self.assertEqual(self.post('/api/fence_set', {'radius': '500', 'code': '123456'}).status, 200)
        self.assertIsNone(self.app.security.alarm)                             # the Orion was charging from the start: no change

    def test_the_gas_level_is_recorded_for_the_graph(self):
        self.app.mopeka_values = lambda: {'/BatteryVoltage': 2.9, '/Mopeka/BatteryPercent': 80, '/Level': 73.04,
                                          '/Remaining': 0.0198, '/Temperature': 11.0}
        self.app.record_mopeka()
        d = body_of(self.get('/api/gas_history', query='window=3600'))
        self.assertTrue(d['available'])
        self.assertEqual([r[1:] for r in d['rows']], [[73.0, 19.8, 11.0]])           # percent, litres, temperature
        self.app.starlink.store.data['series']['gas'].insert(0, [1000, 99.0, 30.0, 10.0])     # long ago: outside the window
        self.assertEqual(len(body_of(self.get('/api/gas_history', query='window=3600'))['rows']), 1)
        self.assertEqual(len(body_of(self.get('/api/gas_history', query='window=%d' % (60 * 86400)))['rows']), 1)
        self.assertEqual(self.get('/api/gas_history', auth=False).status, 401)             # like every other data page

    def test_a_drive_adds_to_the_trail(self):
        self.app.record_track({'lat': 52.0, 'lon': 5.0})
        self.app.record_track({'lat': 52.0001, 'lon': 5.0})                    # 11 m: not worth a point
        self.app.record_track({'lat': 52.001, 'lon': 5.0})
        rows = self.app.starlink.store.data['series']['track']
        self.assertEqual([(r[1], r[2]) for r in rows], [(52.0, 5.0), (52.001, 5.0)])

    def test_a_service_that_answers_with_a_list_is_skipped(self):
        self.assertEqual(web_ui.App._flatten([1, 2]), {})                      # seen on a real Pi: dbus.Array, not a dict
        self.assertEqual(web_ui.App._flatten({'/A': 1}), {'/A': 1})

        def odd(name):
            if name.endswith('sensor'):
                raise AttributeError("'dbus.Array' object has no attribute 'items'")
            return dict(self.SERVICES[name])
        self.app.dbus_dump = odd
        snap = self.app.notify_snapshot()
        self.assertEqual(snap['batteries'], [{'name': 'JK BMS', 'soc': 17.0}])   # the others are still read
        self.assertIsNone(snap['outdoor'])

    def test_a_gps_that_only_answers_value_by_value_is_still_read(self):
        values = {'/Position/Latitude': 52.1, '/Position/Longitude': 5.2, '/Fix': 1}

        class Item(object):
            def __init__(self, path):
                self.path = path

            def GetValue(self, dbus_interface=None, timeout=None):
                if self.path == '/':
                    return [1, 2]                                              # the whole tree comes back as a list
                if self.path not in values:
                    raise web_ui.dbus.exceptions.DBusException('no such path')
                return web_ui.dbus.Double(values[self.path])

        class Bus(object):
            def list_names(self):
                return ['com.victronenergy.gps.ttyUSB1']

            def get_object(self, name, path, introspect=False):
                return Item(path)
        app = web_ui.App.__new__(web_ui.App)
        app._bus, app._dumps, app._pending = Bus(), {}, set()
        self.assertEqual(app.dbus_dump('com.victronenergy.gps.ttyUSB1')['/Position/Latitude'], 52.1)
        self.assertEqual(app.dbus_dump('com.victronenergy.gps.ttyUSB1')['/Fix'], 1)
        app._dumped('com.victronenergy.gps.ttyUSB1', [1, 2])                   # a later poll must not wipe them
        self.assertEqual(app.dbus_dump('com.victronenergy.gps.ttyUSB1', max_age=100)['/Position/Longitude'], 5.2)

    def test_a_switch_that_only_gives_its_values_with_getitems_is_shown(self):
        """Venus OS's own Shelly driver (and other dbus-fast drivers) answer GetValue on '/' with a list."""
        name = 'com.victronenergy.switch.shelly_1'
        tree = {'/CustomName': 'Shelly', '/SwitchableOutput/0/Name': 'Starlink', '/SwitchableOutput/0/State': 1,
                '/SwitchableOutput/0/Settings/Type': 1, '/SwitchableOutput/1/Name': 'Battery heating',
                '/SwitchableOutput/1/State': 0}
        asked = []

        class Item(object):
            def __init__(self, path):
                self.path = path

            def GetValue(self, dbus_interface=None, timeout=None, reply_handler=None, error_handler=None):
                asked.append('GetValue')
                reply_handler([1, 2])

            def GetItems(self, dbus_interface=None, timeout=None, reply_handler=None, error_handler=None):
                asked.append('GetItems')
                items = dict((k, {'Value': v, 'Text': str(v)}) for k, v in tree.items())
                if reply_handler is None:
                    return items
                reply_handler(items)

        class Bus(object):
            def get_object(self, name, path, introspect=False):
                return Item(path)
        app = web_ui.App.__new__(web_ui.App)
        app._bus, app._dumps, app._pending, app._writes = Bus(), {}, set(), {}
        app._dump_async(name)
        self.assertEqual(asked, ['GetValue', 'GetItems'])
        self.assertEqual(app.dbus_dump(name)['/SwitchableOutput/0/Name'], 'Starlink')
        app._dump_async(name)                                                  # from now on straight with GetItems
        self.assertEqual(asked[-1], 'GetItems')
        d = web_ui.dashboard_data([(name, app.dbus_dump(name))])
        self.assertEqual([(x['name'], x['state']) for x in d['vswitches']], [('Starlink', 1), ('Battery heating', 0)])

    def test_venus_switches_like_the_switch_pane(self):
        base = '/SwitchableOutput/%s/'
        v = {}
        for ch, kind in (('a', 1), ('b', 0), ('c', None), ('d', 2), ('e', 1)):
            v[base % ch + 'State'] = 0
            if kind is not None:
                v[base % ch + 'Settings/Type'] = kind
        v[base % 'e' + 'Settings/ShowUIControl'] = 0
        d = web_ui.dashboard_data([('com.victronenergy.switch.x', v)])
        self.assertEqual([(x['output'], x['push']) for x in d['vswitches']], [('a', False), ('b', True), ('c', False)])

    def test_a_page_never_waits_on_dbus_when_the_poll_has_values(self):
        asked = []

        class Bus(object):
            def get_object(self, name, path, introspect=False):
                asked.append(name)
                raise web_ui.dbus.exceptions.DBusException('slow service')
        app = web_ui.App.__new__(web_ui.App)
        app._bus, app._pending = Bus(), set()
        app._dumps = {'com.victronenergy.tank.a': (time.time() - 30, {'/Level': 50})}
        self.assertEqual(app.dbus_dump('com.victronenergy.tank.a'), {'/Level': 50})   # 30 s old: still from the poll
        self.assertEqual(asked, [])
        with self.assertRaises(web_ui.dbus.exceptions.DBusException):
            app.dbus_dump('com.victronenergy.tank.b')                                # not polled yet: asked once
        with self.assertRaises(web_ui.dbus.exceptions.DBusException):
            app.dbus_dump('com.victronenergy.tank.b')                                # failed a moment ago: not again
        self.assertEqual(asked, ['com.victronenergy.tank.b'])
        self.assertEqual(app.dbus_dump('com.victronenergy.tank.a', max_age=2), {'/Level': 50})  # a "right now" ask tries
        self.assertEqual(asked[-1], 'com.victronenergy.tank.a')

    def test_a_service_that_gives_nothing_is_not_asked_again_at_every_request(self):
        asked = []

        class Item(object):
            def __init__(self, path):
                self.path = path

            def GetValue(self, dbus_interface=None, timeout=None):
                asked.append(self.path)
                if self.path == '/':
                    return [1, 2]                                              # a list: read value by value
                raise web_ui.dbus.exceptions.DBusException('no answer', name='org.freedesktop.DBus.Error.NoReply')

        class Bus(object):
            def get_object(self, name, path, introspect=False):
                return Item(path)
        app = web_ui.App.__new__(web_ui.App)
        app._bus, app._dumps, app._pending = Bus(), {}, set()
        self.assertEqual(app.dbus_dump('com.victronenergy.battery.slow'), {})
        self.assertEqual(asked, ['/', '/ProductName'])                         # the first timeout ends the probe
        self.assertEqual(app.dbus_dump('com.victronenergy.battery.slow'), {})  # the next page: not asked again
        self.assertEqual(len(asked), 2)

    def test_dashboard_never_waits_on_dbus(self):
        # 2.36.12 read tanks with a call that waits; one of them is web_ui's own Starlink service: 2 s every page
        app = web_ui.App.__new__(web_ui.App)
        asked = []
        app._bus = type('B', (), {'list_names': lambda self: ['com.victronenergy.tank.esp32_hydro', 'com.victronenergy.battery.jk']})()
        app.dbus_dump = lambda name, max_age=None: asked.append((name, max_age)) or {}
        app.dashboard_services()
        self.assertEqual(asked, [('com.victronenergy.battery.jk', None), ('com.victronenergy.tank.esp32_hydro', None)])

    def test_tanks_are_polled_often_without_waiting(self):
        app = web_ui.App.__new__(web_ui.App)
        app._pending, app._dumps, app._asked, app._writes, app.streams, calls = set(), {}, {}, {}, set(), []

        class Obj:
            def __init__(self, name):
                self.name = name

            def GetValue(self, **kw):
                calls.append((self.name, 'reply_handler' in kw))

        app._bus = type('B', (), {
            'list_names': lambda self: ['com.victronenergy.tank.esp32_hydro', 'com.victronenergy.battery.jk', 'org.freedesktop.DBus'],
            'get_object': lambda self, name, path, introspect=True: Obj(name)})()
        self.assertTrue(app.poll_tanks())
        app.poll_tanks()                                              # still waiting for the answer: not asked twice
        self.assertEqual(calls, [('com.victronenergy.tank.esp32_hydro', True)])
        app._dumped('com.victronenergy.tank.esp32_hydro', {'Level': 40})
        self.assertNotIn('com.victronenergy.tank.esp32_hydro', app._pending)

    def test_own_service_is_never_asked_with_a_call_that_waits(self):
        app = web_ui.App.__new__(web_ui.App)
        app._dumps = {}
        app.own_services = {'com.victronenergy.tank.starlink'}
        app._bus = type('B', (), {'get_object': lambda *a, **k: self.fail('a call that waits on our own service')})()
        self.assertEqual(app.dbus_dump('com.victronenergy.tank.starlink', max_age=0), {})
        app._dumps['com.victronenergy.tank.starlink'] = (0, {'/Level': 80})            # old, but all there is
        self.assertEqual(app.dbus_dump('com.victronenergy.tank.starlink', max_age=0), {'/Level': 80})

    def test_snapshot_reads_the_victron_devices(self):
        snap = self.app.notify_snapshot()
        self.assertEqual(snap['batteries'], [{'name': 'JK BMS', 'soc': 17.0}])
        self.assertEqual(snap['alarms'], [{'device': 'JK BMS', 'path': '/Alarms/LowSoc', 'value': 1}])   # zero is not an alarm
        self.assertEqual(snap['gps'], {'lat': 52.1, 'lon': 5.2})
        self.assertEqual(snap['dcdc'][0]['state'], 3)

    FORECAST = ('{"current":{"time":"2026-10-30T22:00","temperature_2m":1.5},"hourly":{"time":["2026-10-30T22:00","2026-10-31T04:00"],'
                '"temperature_2m":[1.5,-3.2]}}')

    def test_outdoor_sensor_and_forecast_reach_the_notifier(self):
        self.assertEqual(self.app.notify_snapshot()['outdoor'], -2.5)
        asked = []

        def fake_run(argv, callback, input_bytes=None, timeout=10):
            asked.append(argv[-1])
            callback(0, self.FORECAST.encode())
        old = web_ui.starlink_hub.run_async
        web_ui.starlink_hub.run_async = fake_run
        self.addCleanup(lambda: setattr(web_ui.starlink_hub, 'run_async', old))
        self.app.notifier.last['gps'] = None
        self.app.poll_weather()
        self.assertEqual(asked, [])                                          # no position, no forecast
        self.app.notifier.last['gps'] = {'lat': 52.1, 'lon': 5.2}
        self.app.poll_weather()
        self.app.poll_weather()                                              # not asked again within half an hour
        self.assertEqual(len(asked), 1)
        self.assertIn('latitude=52.100&longitude=5.200', asked[0])
        self.assertEqual(self.app.notify_snapshot()['forecast'], {'now': 1.5, 'min': -3.2, 'at': '2026-10-31T04:00'})
        self.app.notifier.last['gps'] = {'lat': 48.0, 'lon': 2.0}            # after a drive it is asked again
        self.app.poll_weather()
        self.assertEqual(len(asked), 2)

    def test_check_sends_through_the_hub_queue(self):
        hub = self.app.starlink
        hub.tg.update(enabled=True, token='T', chat_id='1')
        hub.flush = lambda: True
        for _ in range(2):
            self.app.notify_check()
        self.assertEqual(len(hub.queue), 1)                                  # the alarm (the battery warning is off by default)
        self.assertTrue(any('JK BMS' in t and 'Low soc' in t for t in hub.queue))
        d = body_of(self.get('/api/notifications'))
        self.assertTrue(d['ready'])
        self.assertEqual(len(d['recent']), 1)
        self.assertEqual(d['live']['active_alarms'], ['JK BMS: Low soc'])


class SetupGuideTests(AppTestCase):
    def objects(self, devices):
        out = {'/org/bluez/hci0': {'org.bluez.Adapter1': {}}}
        for i, d in enumerate(devices):
            out['/org/bluez/hci0/dev_%d' % i] = {'org.bluez.Device1': d}
        return out

    def test_scan_names_what_it_finds(self):
        import test_drivers as td
        gas = td.mopeka_packet(td.MopekaParserTests.PAIRS, sync=True)
        self.app.managed_objects = lambda: self.objects([
            {'Address': 'AA:BB:CC:DD:EE:01', 'RSSI': -60, 'ManufacturerData': {0x000D: list(gas)}},
            {'Address': 'ED:67:39:CB:69:6C', 'RSSI': -50, 'Name': 'A1-0AD4', 'UUIDs': []},
            {'Address': '11:22:33:44:55:66', 'RSSI': -40, 'Name': 'Someone\'s TV'},
            {'Address': '11:22:33:44:55:77', 'Name': 'Not heard just now'}])
        d = body_of(self.get('/api/scan'))
        self.assertEqual([(x['kind'], x['mac'], x['bars']) for x in d['devices']],
                         [('fridge', 'ED:67:39:CB:69:6C', 4), ('gas', 'AA:BB:CC:DD:EE:01', 3)])   # the I/O extension is on the Wi-Fi
        self.assertEqual(d['others'], 1)                                          # the TV is only counted
        gas_row = d['devices'][1]
        self.assertTrue(gas_row['sync'] and gas_row['distance_mm'])
        self.assertEqual(d['devices'][0]['known'], 'fridge')                      # the example config has this fridge's address
        everything = body_of(self.get('/api/scan', query='all=1'))['devices']
        self.assertIn('Someone\'s TV', [x['label'] for x in everything])
        self.assertEqual(self.get('/api/scan', auth=False).status, 401)

    def test_scan_start_is_not_repeated_while_running(self):
        calls = []

        class Adapter(object):
            def SetDiscoveryFilter(self, f):
                calls.append('filter')

            def StartDiscovery(self):
                calls.append('start')

            def StopDiscovery(self):
                calls.append('stop')

        self.app.adapter_path = lambda: '/org/bluez/hci0'
        self.app._bus = types.SimpleNamespace(get_object=lambda *a: Adapter())
        first = body_of(self.post('/api/scan_start', {}))
        second = body_of(self.post('/api/scan_start', {}))
        self.assertEqual((first['ok'], first['seconds'], calls), (True, 20, ['filter', 'start']))
        self.assertTrue(second['ok'] and second['seconds'] <= 20)
        self.app.scan_until = 0
        self.app.adapter_path = lambda: None
        self.assertEqual(self.post('/api/scan_start', {}).status, 503)

    def test_setup_status(self):
        with open(self.config, 'w') as f:
            f.write('[web]\npassword = %s\n' % self.PASSWORD)
        self.app.adapter_path = lambda: '/org/bluez/hci0'
        d = body_of(self.get('/api/setup'))
        self.assertTrue(d['first_run'] and d['bluetooth'])
        self.assertEqual((d['gas']['configured'], d['fridge']['configured']), (False, False))
        self.assertEqual(d['starlink']['enabled'], True)
        r = self.post('/api/device_add', {'kind': 'fridge', 'mac': 'ed:67:39:cb:69:6c', 'speed': 'fast'})
        self.assertEqual(r.status, 200, r.body)
        d = body_of(self.get('/api/setup'))
        self.assertFalse(d['first_run'])
        self.assertEqual((d['fridge']['configured'], d['fridge']['mac'], d['fridge']['enabled']), (True, 'ED:67:39:CB:69:6C', True))

    def test_adding_a_gas_sensor_writes_config_and_switches_the_service_on(self):
        with open(self.config, 'w') as f:
            f.write('[web]\npassword = x\n')
        os.remove(os.path.join(self.svc, 'fridge'))
        r = self.post('/api/device_add', {'kind': 'gas', 'mac': 'AA:BB:CC:DD:EE:01', 'preset': '0', 'name': 'Camper gas'})
        self.assertEqual(r.status, 200, r.body)
        sec = ct.parse_ini(self.config_text())['mopeka_standard']
        self.assertEqual((sec['mac'], sec['custom_name'], sec['capacity_l']), ('AA:BB:CC:DD:EE:01', 'Camper gas', '24'))
        self.assertIn('0.194:13.9', sec['level_curve'])                           # the bottle's shape came with the preset
        self.assertTrue(os.path.islink(os.path.join(self.svc, 'mopeka_standard')))
        self.assertIn('mopeka_standard', open(self.rc).read())
        self.assertEqual([c for c in self.svc_calls() if c.startswith('svc -t')], [])   # new service: started, not restarted
        r = self.post('/api/device_add', {'kind': 'gas', 'mac': 'AA:BB:CC:DD:EE:09'})                # a replacement sensor
        self.assertTrue(body_of(r)['restarted'])
        self.assertEqual(ct.parse_ini(self.config_text())['mopeka_standard']['mac'], 'AA:BB:CC:DD:EE:09')
        self.assertTrue(any('mopeka_standard' in c for c in self.svc_calls()))

    def test_setting_up_the_io_board(self):
        with open(self.config, 'w') as f:
            f.write('[web]\npassword = x\n\n[esp32_hydro]\nsender_password = secret12\n')
        if 'io_board' not in self.app.init_services():
            os.makedirs(os.path.join(self.app.init_dir, 'io_board'), exist_ok=True)
            self.app._services = None
        r = self.post('/api/ioboard_add', {})
        self.assertEqual(r.status, 200, r.body)
        sec = ct.parse_ini(self.config_text())['io_board']
        self.assertEqual(sec['in1_mode'], 'alarm')
        self.assertNotIn('connection', sec)                                      # Wi-Fi only
        self.assertTrue(os.path.islink(os.path.join(self.svc, 'io_board')))
        self.assertIn('io_board', open(self.rc).read())
        with open(self.config, 'a') as f:                                        # set up again: the settings stay
            f.write('dew_margin = 3\n')
        self.assertEqual(self.post('/api/ioboard_add', {}).status, 200)
        self.assertEqual(ct.parse_ini(self.config_text())['io_board']['dew_margin'], '3')
        self.assertEqual(self.post('/api/ioboard_add', {}, auth=False).status, 401)

    def test_adding_a_fridge_and_a_water_sender(self):
        with open(self.config, 'w') as f:
            f.write('[web]\npassword = x\n')
        self.assertEqual(self.post('/api/device_add', {'kind': 'fridge'}).status, 400)               # needs an address
        self.assertEqual(self.post('/api/device_add', {'kind': 'fridge', 'mac': 'nonsense'}).status, 400)
        self.assertEqual(self.post('/api/device_add', {'kind': 'toaster', 'mac': 'AA:BB:CC:DD:EE:01'}).status, 400)
        self.assertEqual(self.post('/api/device_add', {'kind': 'fridge', 'mac': 'ED:67:39:CB:69:6C', 'speed': 'slow'}).status, 200)
        fr = ct.parse_ini(self.config_text())['fridge']
        self.assertEqual((fr['poll_interval'], fr['control']), ('900', 'yes'))
        self.assertNotIn('zone2_name', fr)
        with open(self.config, 'a') as f:
            pass
        self.post('/api/driver_config', {'section': 'fridge', 'f.poll_interval': '900'})
        self.post('/api/device_add', {'kind': 'fridge', 'mac': 'ED:67:39:CB:69:99', 'speed': 'fast'})     # replacing the fridge
        fr = ct.parse_ini(self.config_text())['fridge']
        self.assertEqual((fr['mac'], fr['poll_interval']), ('ED:67:39:CB:69:99', '900'))
        self.assertEqual(self.post('/api/device_add', {'kind': 'water', 'host': 'x; reboot'}).status, 400)
        r = self.post('/api/device_add', {'kind': 'water', 'host': '192.168.1.60', 'name': 'Fresh water'})
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual(ct.parse_ini(self.config_text())['esp32_hydro']['sensor_host'], '192.168.1.60')
        self.assertEqual(self.post('/api/device_add', {'kind': 'water'}, csrf=False).status, 403)


class SerialBatteryTests(AppTestCase):
    def user_text(self):
        try:
            with open(os.path.join(self.sb, 'config.ini')) as f:
                return f.read()
        except OSError:
            return None

    def test_not_installed(self):
        app = web_ui.App({'driver_config': self.config, 'init_dir': self.init, 'service_dir': self.svc,
                          'log_dir': self.logs, 'rc_local': self.rc, 'password': self.PASSWORD,
                          'serialbattery_dir': os.path.join(self.tmp, 'missing'), 'state_dir': os.path.join(self.tmp, 'state')})
        self.assertFalse(body_of(self.get('/api/serialbattery', app=app))['installed'])
        self.assertEqual(self.post('/api/serialbattery', {'s.LOGGING': 'DEBUG'}, app=app).status, 400)

    def test_view(self):
        d = body_of(self.get('/api/serialbattery'))
        self.assertTrue(d['installed'])
        groups = d['view']['groups']
        self.assertEqual(groups[0]['title'], 'Set logging level')
        self.assertIn('BLUETOOTH_BMS', d['view']['essentials'])

    def test_save_writes_only_changes_and_restarts(self):
        r = self.post('/api/serialbattery', {'s.MAX_BATTERY_CHARGE_CURRENT': '40', 's.LOGGING': 'debug',
                                             's.MAX_CELL_VOLTAGE': '3.45', 'restart': '1'})
        d = body_of(r)
        self.assertTrue(d['ok'] and d['restarted'], d)
        self.assertEqual(ct.parse_ini(self.user_text())['DEFAULT'],
                         {'max_battery_charge_current': '40', 'logging': 'DEBUG'})
        for _ in range(40):                                        # restart.sh runs in the background
            if os.path.exists(os.path.join(self.tmp, 'sb_restarted')):
                break
            time.sleep(0.05)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, 'sb_restarted')))
        r = self.post('/api/serialbattery', {'r.LOGGING': '1'})
        self.assertEqual(ct.parse_ini(self.user_text())['DEFAULT'], {'max_battery_charge_current': '40'})

    def test_bluetooth_change_needs_a_reboot_not_a_restart(self):
        os.remove(os.path.join(self.tmp, 'sb_restarted')) if os.path.exists(os.path.join(self.tmp, 'sb_restarted')) else None
        r = self.post('/api/serialbattery', {'s.BLUETOOTH_BMS': 'Jkbms_Ble C8:47:8C:ED:1B:FB',
                                             'restart': '1'})
        d = body_of(r)
        self.assertTrue(d['reboot_needed'])
        self.assertFalse(d['restarted'])
        self.assertIn('reboot', d['message'].lower())
        time.sleep(0.3)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, 'sb_restarted')))

    def test_errors_and_secrets(self):
        before = self.user_text()
        r = self.post('/api/serialbattery', {'s.MAX_BATTERY_CHARGE_CURRENT': 'lots'})
        self.assertEqual(r.status, 400)
        self.assertIn('MAX_BATTERY_CHARGE_CURRENT', body_of(r)['errors'])
        self.assertEqual(self.user_text(), before)
        r = self.post('/api/serialbattery', {'s.NOT_A_KEY': '1'})
        self.assertEqual(r.status, 400)
        self.assertEqual(body_of(self.post('/api/serialbattery', {}))['changed'], [])


class RawFileTests(AppTestCase):
    def test_read_and_write_driver_config(self):
        d = body_of(self.get('/api/raw', query='file=driver'))
        self.assertIn('[fridge]', d['text'])
        new = d['text'].replace('poll_interval = 60', 'poll_interval = 120')
        r = self.post('/api/raw', {'file': 'driver', 'text': new})
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual(ct.parse_ini(self.config_text())['fridge']['poll_interval'], '120')

    def test_bad_files_are_refused(self):
        before = self.config_text()
        r = self.post('/api/raw', {'file': 'driver', 'text': 'no section header\n'})
        self.assertEqual(r.status, 400)
        r = self.post('/api/raw', {'file': 'driver', 'text': '[fridge]\npoll_interval = soon\n'})
        self.assertEqual(r.status, 400)
        self.assertIn('fridge.poll_interval', body_of(r)['errors'])
        r = self.post('/api/raw', {'file': 'serialbattery', 'text': '[DEFAULT]\nMAX_CELL_VOLTAGE = high\n'})
        self.assertEqual(r.status, 400)
        r = self.post('/api/raw', {'file': 'passwd', 'text': 'x'})
        self.assertEqual(r.status, 400)
        self.assertEqual(self.config_text(), before)

    def test_write_serialbattery_raw(self):
        r = self.post('/api/raw', {'file': 'serialbattery', 'text': '[DEFAULT]\nMAX_CELL_VOLTAGE = 3.5\n'})
        self.assertEqual(r.status, 200, r.body)
        with open(os.path.join(self.sb, 'config.ini')) as f:
            self.assertEqual(f.read(), '[DEFAULT]\nMAX_CELL_VOLTAGE = 3.5\n')


class ServiceTests(AppTestCase):
    def test_states(self):
        self.app.code_mtime = lambda: time.time() - 3600                   # files older than the driver's start
        states = dict((s['name'], s) for s in self.app.service_states())
        self.assertEqual(states['fridge'], {'name': 'fridge', 'enabled': True, 'state': 'up',
                                            'seconds': 12, 'pid': 99, 'old_code': False})

    def test_driver_running_old_code_after_an_update(self):
        self.app.code_mtime = lambda: time.time()                          # files just updated, driver up 12 s
        self.app._states = None
        states = dict((s['name'], s) for s in self.app.service_states())
        self.assertTrue(states['fridge']['old_code'])
        self.assertEqual(states['mopeka_standard']['state'], 'off')
        self.assertFalse(states['mopeka_standard']['enabled'])

    def test_restart(self):
        self.assertEqual(self.post('/api/restart', {'target': 'fridge'}).status, 200)
        self.assertEqual(self.svc_calls(), ['svc -t ' + os.path.join(self.svc, 'fridge')])
        self.assertEqual(self.post('/api/restart', {'target': 'esp32_hydro'}).status, 400)   # not enabled
        self.assertEqual(self.post('/api/restart', {'target': '../etc'}).status, 400)
        r = self.post('/api/restart', {'target': 'serialbattery'})
        self.assertEqual(r.status, 200, r.body)

    def test_enable_and_disable(self):
        r = self.post('/api/service', {'name': 'esp32_hydro', 'action': 'enable'})
        self.assertEqual(r.status, 200, r.body)
        link = os.path.join(self.svc, 'esp32_hydro')
        self.assertEqual(os.readlink(link), os.path.join(self.init, 'esp32_hydro'))
        with open(self.rc) as f:
            rc = f.read()
        self.assertEqual(rc.count('ln -s %s %s' % (os.path.join(self.init, 'esp32_hydro'), link)), 1)
        self.post('/api/service', {'name': 'esp32_hydro', 'action': 'enable'})    # idempotent
        with open(self.rc) as f:
            self.assertEqual(f.read(), rc)
        self.assertTrue(os.access(self.rc, os.X_OK))
        r = self.post('/api/service', {'name': 'esp32_hydro', 'action': 'disable'})
        self.assertEqual(r.status, 200)
        self.assertFalse(os.path.lexists(link))
        with open(self.rc) as f:
            self.assertNotIn('esp32_hydro', f.read())
        self.assertIn('svc -dx %s %s/log' % (link, link), self.svc_calls())    # its supervise exits too
        self.post('/api/service', {'name': 'esp32_hydro', 'action': 'enable'})
        self.assertIn('svc -u %s %s/log' % (link, link), self.svc_calls())     # and "on" really starts it

    def test_cannot_switch_off_the_page_itself_or_unknown(self):
        self.assertEqual(self.post('/api/service', {'name': 'web_ui', 'action': 'disable'}).status, 400)
        self.assertTrue(os.path.lexists(os.path.join(self.svc, 'web_ui')))
        self.assertEqual(self.post('/api/service', {'name': 'sshd', 'action': 'disable'}).status, 400)
        self.assertEqual(self.post('/api/service', {'name': 'fridge', 'action': 'explode'}).status, 400)

    def test_logs(self):
        os.makedirs(os.path.join(self.logs, 'fridge'))
        with open(os.path.join(self.logs, 'fridge', 'current'), 'w') as f:
            f.write('@40000000%08x%08x INFO hello\n' % (1760932036 + 10, 0))
            f.write('second line\n')
        d = body_of(self.get('/api/log', query='service=fridge'))
        self.assertEqual(len(d['lines']), 2)
        self.assertTrue(d['lines'][0].endswith('INFO hello'))
        self.assertEqual(body_of(self.get('/api/log', query='service=esp32_hydro'))['lines'], [])
        self.assertEqual(self.get('/api/log', query='service=..%2F..%2Fetc%2Fpasswd').status, 400)
        self.assertEqual(self.get('/api/log', query='service=nope').status, 400)

    def test_pair_reset_and_reboot(self):
        sent = []
        self.app.settings_set = lambda path, value: sent.append((path, value))
        r = self.post('/api/pair_reset', {'section': 'mopeka_standard'})
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual(sent, [('/Settings/Devices/mopeka_standard/Mac', '')])
        self.assertEqual(self.post('/api/pair_reset', {'section': 'fridge'}).status, 400)

        class Bus(object):
            def call_blocking(self, *args, **kw):
                sent.append(args)
        self.app._bus = Bus()
        self.assertEqual(self.post('/api/reboot', {}).status, 200)
        self.assertEqual(sent[-1][:4], ('com.victronenergy.platform', '/Device/Reboot',
                                        'com.victronenergy.BusItem', 'SetValue'))

    def test_state(self):
        self.app.devices = lambda: ([{'service': 'x', 'kind': 'tank', 'values': {'/Level': 55.5}}], [])
        d = body_of(self.get('/api/state', auth=False))
        self.assertEqual((d['password_set'], d['authed'], d['serialbattery']), (True, False, True))
        self.assertEqual(d['devices'][0]['values']['/Level'], 55.5)
        self.assertEqual(sorted(s['name'] for s in d['services']),
                         ['esp32_hydro', 'fridge', 'mopeka_standard', 'web_ui'])
        self.assertTrue(body_of(self.get('/api/state'))['authed'])


class DashboardDataTests(unittest.TestCase):
    """dashboard_data: D-Bus values -> what the dashboard page shows."""
    import json as _json

    def van(self):
        truma = {'lin': 'ok', 'room': 18.5, 'set': 21, 'heat': 1, 'water': 'eco', 'fan': 'eco', 'err': 0, 'ecls': 'W'}
        return [
            ('com.victronenergy.system', {'/Dc/Battery/Soc': 78.0, '/Dc/Battery/Voltage': 13.3, '/Dc/Battery/Current': 9.5,
                                          '/Dc/Battery/Power': 126.0, '/Dc/System/Power': 40.0}),
            ('com.victronenergy.battery.ttyUSB0', {'/Soc': 77.0, '/Dc/0/Voltage': 13.31, '/Dc/0/Current': 9.4,
                                                   '/Dc/0/Temperature': 16.0, '/Connected': 1, '/ProductName': 'LiFePO4'}),
            ('com.victronenergy.solarcharger.ttyS1', {'/Dc/0/Current': 10.5, '/Dc/0/Voltage': 13.3, '/Yield/Power': 140,
                                                      '/State': 3, '/CustomName': 'Roof', '/Connected': 1}),
            ('com.victronenergy.dcdc.ttyS2', {'/Dc/0/Current': 0.0, '/Dc/0/Voltage': 13.3, '/State': 0, '/ProductName': 'Orion XS'}),
            ('com.victronenergy.switch.io_board', {'/Mgmt/ProcessName': 'io_board.py', '/IoBoard/Mains': 1}),
            ('com.victronenergy.temperature.io_board_climate', {'/Mgmt/ProcessName': 'io_board.py', '/Temperature': 19.5,
                                                                '/Humidity': 55, '/TemperatureType': 3, '/CustomName': 'Living'}),
            ('com.victronenergy.temperature.mopeka_standard', {'/Temperature': 9.0, '/TemperatureType': 4,
                                                               '/Mgmt/ProcessName': 'mopeka_venus.py'}),
            ('com.victronenergy.temperature.ruuvi_out', {'/Temperature': 4.0, '/TemperatureType': 4, '/CustomName': 'Outside'}),
            ('com.victronenergy.temperature.fridge_zone1', {'/Temperature': None, '/TemperatureType': 1, '/Connected': 0}),
            ('com.victronenergy.tank.mopeka_standard', {'/Level': 12.0, '/FluidType': 8, '/Remaining': 0.0013,
                                                        '/Capacity': 0.011, '/CustomName': 'LPG'}),
            ('com.victronenergy.tank.esp32_hydro', {'/Level': 64.0, '/FluidType': 1, '/Remaining': 0.064, '/Capacity': 0.1,
                                                    '/CustomName': 'Fresh', '/Hydro/Truma': self._json.dumps(truma)}),
            ('com.victronenergy.tank.starlink', {'/Level': 88, '/FluidType': 11, '/CustomName': 'Starlink connection'}),
            ('com.victronenergy.tank.esp32_hydro_grey', {'/Level': 40.0, '/FluidType': 2, '/CustomName': 'Grey'}),
        ]

    def test_battery_sources_temperatures_tanks_and_heater(self):
        d = web_ui.dashboard_data(self.van())
        self.assertEqual((d['battery']['soc'], d['battery']['a'], d['battery']['c']), (78.0, 9.5, 16.0))  # system first, gaps from the BMS
        self.assertEqual([(s['kind'], s['active']) for s in d['sources']],
                         [('solar', True), ('alternator', False), ('shore', True)])
        self.assertEqual(d['sources'][0]['state'], 'Bulk')
        self.assertEqual(d['sources'][2]['name'], 'Shore power (EBL)')
        self.assertEqual((d['inside']['name'], d['outside']['c']), ('Living', 4.0))
        self.assertFalse([t for t in d['temps'] if t['kind'] == 'fridge'][0]['connected'])
        self.assertEqual([(t['name'], t['fluid'], t['litres']) for t in d['tanks']],
                         [('Fresh', 'fresh', 64), ('Grey', 'waste', None), ('LPG', 'lpg', 1.3)])
        self.assertTrue(d['truma']['live'])
        self.assertEqual((d['truma']['set'], d['truma']['water']), (21, 'eco'))
        self.assertEqual(d['dc_load_w'], 40.0)

    def test_without_system_service_or_sensors(self):
        d = web_ui.dashboard_data([('com.victronenergy.battery.x', {'/Soc': 50.0, '/Dc/0/Voltage': 12.8, '/Dc/0/Current': -2.0})])
        self.assertEqual((d['battery']['soc'], d['battery']['w']), (50.0, -25.6))   # power from V x I
        self.assertEqual((d['sources'], d['tanks'], d['truma'], d['inside'], d['outside']), ([], [], None, None, None))
        self.assertIsNone(d['charge_a'])
        self.assertIsNone(web_ui.dashboard_data([])['battery'])

    def test_truma_room_is_inside_when_nothing_else(self):
        truma = self._json.dumps({'lin': 'ok', 'room': 15.0, 'heat': 0})
        d = web_ui.dashboard_data([('com.victronenergy.tank.esp32_hydro', {'/Level': 1.0, '/FluidType': 1, '/Hydro/Truma': truma})])
        self.assertEqual(d['inside']['c'], 15.0)
        d = web_ui.dashboard_data([('com.victronenergy.tank.esp32_hydro', {'/Hydro/Truma': '{"lin": "no LIN data yet"}'})])
        self.assertFalse(d['truma']['live'])
        self.assertIsNone(d['inside'])

    def test_multiplus_bms_switches_fridge_and_alarms(self):
        services = [
            ('com.victronenergy.vebus.ttyS3', {'/Mode': 3, '/ModeIsAdjustable': 1, '/State': 4, '/Ac/ActiveIn/Connected': 1,
                                               '/Ac/ActiveIn/L1/P': 96, '/Ac/Out/L1/P': 34, '/Ac/ActiveIn/CurrentLimit': 6.0,
                                               '/Ac/ActiveIn/CurrentLimitIsAdjustable': 1, '/Dc/0/Current': 4.2, '/Dc/0/Voltage': 13.3,
                                               '/ProductName': 'MultiPlus 12/500/20', '/Alarms/LowBattery': 1}),
            ('com.victronenergy.battery.ttyUSB0', {'/Soc': 78.0, '/Voltages/Cell1': 3.331, '/Voltages/Cell2': 3.338,
                                                   '/Voltages/Cell10': 3.329, '/Io/AllowToCharge': 1, '/Io/AllowToDischarge': 1,
                                                   '/History/ChargeCycles': 112}),
            ('com.victronenergy.solarcharger.ttyS1', {'/Dc/0/Current': 10.0, '/Mode': 1, '/State': 3}),
            ('com.victronenergy.dcdc.ttyS2', {'/Dc/0/Current': 0.0, '/Dc/In/V': 12.6}),
            ('com.victronenergy.switch.io_board', {'/Mgmt/ProcessName': 'io_board.py',
                                                   '/SwitchableOutput/out1/Name': 'Output 1', '/SwitchableOutput/out1/State': 1,
                                                   '/SwitchableOutput/out1/Status': 9}),
            ('com.victronenergy.switch.fridge', {'/Mgmt/ProcessName': 'fridge_venus.py', '/SwitchableOutput/power/State': 1,
                                                 '/SwitchableOutput/setpoint/Name': 'Fridge', '/SwitchableOutput/setpoint/Dimming': 4.0,
                                                 '/SwitchableOutput/setpoint/Measurement': 5.0}),
            ('com.victronenergy.digitalinput.io_board_in1', {'/CustomName': 'Gas alarm', '/Alarm': 2}),
            ('com.victronenergy.digitalinput.esp32_hydro_truma_alarm', {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/Alarm': 1}),
            ('com.victronenergy.digitalinput.van_alarm', {'/CustomName': 'Alarm triggered: test', '/Alarm': 2}),
            ('com.victronenergy.tank.x', {'/Level': 50.0, '/Alarms/Low/Enable': 1, '/Alarms/Low/State': 0}),
        ]
        d = web_ui.dashboard_data(services)
        m = d['multi']
        self.assertEqual((m['mode'], m['mode_ok'], m['ac_in_w'], m['ac_out_w'], m['limit_a'], m['limit_ok'], m['state']),
                         (3, True, 96, 34, 6.0, True, 'Absorption'))
        self.assertEqual(d['bms']['cells'], [3.331, 3.338, 3.329])                # Cell10 after Cell2
        self.assertEqual((d['bms']['cell_min'], d['bms']['cell_max'], d['bms']['diff_mv']), (3.329, 3.338, 9))
        solar, orion = [s for s in d['sources'] if s['kind'] == 'solar'][0], [s for s in d['sources'] if s['kind'] == 'alternator'][0]
        self.assertEqual((solar['can_switch'], solar['mode']), (True, 1))
        self.assertEqual((orion['can_switch'], orion['in_v']), (False, 12.6))     # no /Mode: Venus OS cannot switch it
        self.assertEqual([(x['output'], x['state'], x['available']) for x in d['switches']], [('out1', 1, True)])
        self.assertEqual((d['fridge']['power'], d['fridge']['zones'][0]['current']), (1, 5.0))
        self.assertEqual(sorted((a['lvl'], a['text']) for a in d['alarms']),
                         [('e', 'Gas alarm: alarm'), ('w', 'MultiPlus 12/500/20: low battery')])   # no Truma, no tank Enable

    def test_starlink_tile(self):
        base = {'enabled': True, 'reachable': True, 'latency_ms': 38.0, 'down_bps': 112e6, 'up_bps': 14e6, 'obstructed_pct': 0.4}
        stats = {'count': 3, 'outage_s': 130}
        t = web_ui.starlink_view(dict(base, state='Connected'), stats)
        self.assertEqual((t['state'], t['down_mbps'], t['outages_24h'], t['outage_min_24h']), ('online', 112.0, 3, 2))
        self.assertEqual(web_ui.starlink_view(dict(base, state='Outage: sleeping'), stats)['state'], 'asleep')
        self.assertEqual(web_ui.starlink_view(dict(base, state='Outage: no satellites'), stats)['state'], 'offline')
        self.assertEqual(web_ui.starlink_view(dict(base, reachable=False, state=None), stats)['state'], 'offline')
        self.assertIsNone(web_ui.starlink_view({'enabled': False}, stats))

    def test_sun_times(self):
        import datetime as dt
        utc = dt.timezone.utc
        rise, set_ = web_ui.sun_times(52.37, 4.90, dt.datetime(2026, 6, 21, 12, tzinfo=utc).timestamp())   # Amsterdam
        self.assertEqual((dt.datetime.fromtimestamp(rise, utc).strftime('%H:%M'), dt.datetime.fromtimestamp(set_, utc).strftime('%H:%M')),
                         ('03:18', '20:06'))
        rise, set_ = web_ui.sun_times(52.37, 4.90, dt.datetime(2026, 12, 21, 12, tzinfo=utc).timestamp())
        self.assertEqual(dt.datetime.fromtimestamp(set_, utc).strftime('%H:%M'), '15:28')
        self.assertEqual(web_ui.sun_times(78.0, 15.0, dt.datetime(2026, 6, 21, tzinfo=utc).timestamp()), (None, None))  # midnight sun

    def test_phone_decision(self):
        self.assertEqual([web_ui.phone_decision(l, on) for l, on in ((80, True), (79, True), (60, False), (40, False), (41, False), (30, True), (None, True))],
                         [0, None, None, 1, None, None, None])

    def test_other_switches_relays_and_bms_details(self):
        services = [
            ('com.victronenergy.system', {'/Relay/0/State': 1, '/Relay/1/State': 0}),
            ('com.victronenergy.switch.gx_io', {'/CustomName': 'GX IO',
                                                '/SwitchableOutput/output_1/Name': 'Output 1', '/SwitchableOutput/output_1/State': 0,
                                                '/SwitchableOutput/output_1/Settings/CustomName': 'Starlink',
                                                '/SwitchableOutput/output_1/Settings/Type': 1, '/SwitchableOutput/output_1/Status': 0,
                                                '/SwitchableOutput/output_2/Name': 'Output 2', '/SwitchableOutput/output_2/State': 1,
                                                '/SwitchableOutput/output_2/Settings/Type': 2,          # dimmable: not an on/off switch
                                                '/SwitchableOutput/output_3/Name': 'Hidden', '/SwitchableOutput/output_3/State': 1,
                                                '/SwitchableOutput/output_3/Settings/ShowUIControl': 0}),
            ('com.victronenergy.switch.io_board', {'/Mgmt/ProcessName': 'io_board.py', '/SwitchableOutput/out1/Name': 'Output 1',
                                                   '/SwitchableOutput/out1/State': 0}),
            ('com.victronenergy.battery.ttyUSB0', {'/Soc': 80.0, '/Voltages/Cell1': 3.30, '/Voltages/Cell2': 3.31, '/Voltages/Diff': 0.01,
                                                   '/Balances/Cell2': 1, '/Info/MaxChargeVoltage': 14.2, '/Io/AllowToCharge': 1,
                                                   '/System/MOSTemperature': 24.5, '/History/ChargeCycles': 12, '/Alarms/LowSoc': 0,
                                                   '/ProductName': 'JK BMS', '/Serial': ''}),
        ]
        d = web_ui.dashboard_data(services, {0: {'function': 2, 'name': 'Battery heater'}, 1: {'function': 0, 'name': None}})
        self.assertEqual([(x['service'], x['output'], x['name'], x['state']) for x in d['vswitches']],
                         [('com.victronenergy.switch.gx_io', 'output_1', 'Starlink', 0), ('relay', '0', 'Battery heater', 1)])
        self.assertEqual(d['bms']['balancing'], [False, True])
        groups = dict(d['bms']['details'])
        self.assertEqual(groups['Charge limits'], [['/Info/MaxChargeVoltage', 14.2]])
        self.assertIn(['/Voltages/Diff', 0.01], groups['Cells'])
        self.assertNotIn('/Voltages/Cell1', str(groups))                 # cells are the bars, not rows
        self.assertEqual(groups['Temperatures'], [['/System/MOSTemperature', 24.5]])
        self.assertEqual(groups['Device'], [['/ProductName', 'JK BMS']])  # empty serial left out

    def test_inverter_without_shore_is_no_source(self):
        d = web_ui.dashboard_data([('com.victronenergy.vebus.ttyS3', {'/Ac/ActiveIn/Connected': 0, '/Dc/0/Current': -20.0})])
        self.assertEqual(d['sources'], [])
        d = web_ui.dashboard_data([('com.victronenergy.vebus.ttyS3', {'/Ac/ActiveIn/Connected': 1, '/Dc/0/Current': 25.0,
                                                                       '/Dc/0/Voltage': 13.6})])
        self.assertEqual([(s['kind'], s['a'], s['active']) for s in d['sources']], [('shore', 25.0, True)])

    def test_inputs_and_van_level(self):
        services = [
            ('com.victronenergy.switch.io_board', {'/Mgmt/ProcessName': 'io_board.py', '/IoBoard/Pitch': 0.8, '/IoBoard/Roll': -1.2,
                                                   '/IoBoard/RaiseMm': 38, '/IoBoard/Moving': 0}),
            ('com.victronenergy.digitalinput.io_board_mains', {'/Mgmt/ProcessName': 'io_board.py', '/CustomName': 'Mains', '/State': 3}),
            ('com.victronenergy.digitalinput.io_board_in1', {'/Mgmt/ProcessName': 'io_board.py', '/CustomName': 'Gas alarm', '/State': 2, '/Alarm': 0}),
            ('com.victronenergy.digitalinput.input02', {'/Mgmt/ProcessName': 'dbus-digitalinputs', '/CustomName': 'Shore cable', '/State': 7}),
            ('com.victronenergy.digitalinput.van_alarm', {'/State': 9}),                      # the alarm: shown by itself
            ('com.victronenergy.digitalinput.truma', {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/State': 3}),
        ]
        d = web_ui.dashboard_data(services)
        self.assertEqual([(x['group'], x['name'], x['state'], x['on']) for x in d['inputs']],
                         [('I/O extension', 'Mains', 'on', True), ('I/O extension', 'Gas alarm', 'off', False),
                          ('Venus OS', 'Shore cable', 'closed', True)])
        self.assertEqual(d['level'], {'pitch': 0.8, 'roll': -1.2, 'raise_mm': 38, 'wheels': None, 'moving': False})
        self.assertIsNone(web_ui.dashboard_data([])['level'])

    def test_climate_row(self):
        d = {'inside': {'c': 19.6, 'rh': 54}, 'outside': {'c': 4.3}, 'air': [{'co2': 640, 'connected': True}]}
        self.assertEqual(web_ui.climate_row(d, 1000.5), [1000, 19.6, 54, 4.3, 640])
        self.assertEqual(web_ui.climate_row({'outside': {'c': 4.3}}, 5), [5, None, None, 4.3, None])
        self.assertIsNone(web_ui.climate_row({'inside': None, 'outside': None, 'air': []}, 5))

    def test_starter_battery(self):
        orion = ('com.victronenergy.dcdc.ttyS2', {'/Dc/0/Current': 0, '/Dc/0/Voltage': 13.3, '/Dc/In/V': 12.6, '/Mode': 4})
        self.assertEqual(web_ui.dashboard_data([orion])['starter_v'], 12.6)
        shunt = ('com.victronenergy.battery.ttyS3', {'/Dc/0/Voltage': 13.3, '/Dc/1/Voltage': 12.4})
        self.assertEqual(web_ui.dashboard_data([orion, shunt])['starter_v'], 12.4)
        self.assertIsNone(web_ui.dashboard_data([])['starter_v'])

    def test_device_list(self):
        sv = [('com.victronenergy.switch.io_board', {'/Mgmt/ProcessName': 'io_board.py', '/Connected': 1, '/IoBoard/Firmware': '5.8'}),
              ('com.victronenergy.tank.esp32', {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/Connected': 0}),
              ('com.victronenergy.temperature.mopeka_temp', {'/Mgmt/ProcessName': 'mopeka_venus.py', '/Connected': 0,
                                                             '/CustomName': 'Outdoor', '/Mgmt/Connection': 'Bluetooth LE FC:45'}),
              ('com.victronenergy.tank.mopeka', {'/Mgmt/ProcessName': 'mopeka_venus.py', '/Connected': 1, '/CustomName': 'Gas bottle',
                                                 '/Mgmt/Connection': 'Bluetooth LE FC:45'}),
              ('com.victronenergy.temperature.fridge_a', {'/Mgmt/ProcessName': 'fridge_venus.py', '/Connected': 0}),
              ('com.victronenergy.temperature.fridge_b', {'/Mgmt/ProcessName': 'fridge_venus.py', '/Connected': 1}),
              ('com.victronenergy.battery.ttyUSB0', {'/Mgmt/ProcessName': 'dbus-serialbattery.py', '/Connected': 1, '/ProductName': 'JK BMS'}),
              ('com.victronenergy.battery.shunt', {'/Mgmt/ProcessName': 'vedirect', '/Connected': 1}),
              ('com.victronenergy.temperature.microsensor_a1', {'/Mgmt/ProcessName': 'microsensor.py', '/Connected': 1})]
        nodes = [{'id': 'a1b2c3', 'name': 'Van air', 'online': True, 'age': 4, 'fw': '1.0.1'}]
        d = web_ui.device_list(sv, nodes, 40)
        # io_board.py and esp32_hydro_tank.py read the same board: one I/O extension
        # the gas sensor's temperature is part of the gas bottle, not a device of its own
        self.assertEqual([e['name'] for e in d], ['I/O extension', 'Android display', 'Van air', 'Fridge', 'Mopeka', 'JK BMS'])
        self.assertEqual((d[4]['ok'], d[4]['note']), (True, 'Gas bottle · Outdoor'))
        self.assertEqual(d[0]['kind'], 'ioext')
        self.assertEqual((d[0]['ok'], d[0]['note']), (True, 'firmware 5.8'))   # one of its drivers answers
        self.assertTrue(d[3]['ok'])                                             # one fridge zone answers
        self.assertEqual((d[1]['ago'], d[2]['note']), (40, 'firmware 1.0.1'))
        self.assertFalse(web_ui.device_list([], [], 600)[0]['ok'])               # the phone silent for 10 min
        self.assertEqual(web_ui.device_list([]), [])

    def test_micro_sensors(self):
        services = [
            ('com.victronenergy.temperature.microsensor_a1b2c3', {'/Mgmt/ProcessName': 'microsensor.py', '/CustomName': 'Van air',
                                                                  '/Temperature': 20.9, '/Humidity': 51, '/CO2': 640, '/Connected': 1}),
            ('com.victronenergy.digitalinput.microsensor_d4e5f6', {'/Mgmt/ProcessName': 'microsensor.py', '/CustomName': 'Presence',
                                                                   '/State': 2}),
        ]
        d = web_ui.dashboard_data(services)
        self.assertEqual(d['air'], [{'name': 'Van air', 'co2': 640, 'c': 20.9, 'rh': 51, 'connected': True}])
        self.assertEqual([(x['group'], x['name'], x['on']) for x in d['inputs']], [('Micro sensor', 'Presence', False)])
        self.assertEqual(web_ui.dashboard_data([])['air'], [])


if __name__ == '__main__':
    unittest.main()


class NoDemoModeTests(AppTestCase):
    def test_demo_mode_is_gone(self):
        self.assertNotIn('demo', body_of(self.get('/api/state')))
        self.assertEqual(self.post('/api/demo', {'demo': 'on'}).status, 404)


class TestVanTests(AppTestCase):
    """The browser tests' van (tests/fake_van.py) behind the real page server: every page has values."""

    def setUp(self):
        AppTestCase.setUp(self)
        import fake_van
        self.fv = fake_van
        self.van = fake_van.seed(self.app)
        self.app.poll_dumps()

    def test_a_whole_van_and_switches_work(self):
        d = body_of(self.get('/api/dashboard'))
        self.assertIsNotNone(d['battery']['soc'])
        self.assertIn('solar', [x['kind'] for x in d['sources']])
        self.assertEqual([t['fluid'] for t in d['tanks']], ['fresh', 'waste', 'lpg'])
        self.assertEqual(d['multi']['mode'], 3)
        self.assertEqual(len(d['bms']['cells']), 4)
        self.assertTrue(d['truma']['live'])
        self.assertEqual(d['inside']['rh'], 54.0)
        st = body_of(self.get('/api/state'))
        self.assertTrue(any('/Hydro/HeightMm' in x['values'] for x in st['devices']))
        self.assertEqual(self.post('/api/ioboard_set', {'output': 'out1', 'value': '1'}).status, 200)
        self.app._dumps.clear()
        io = body_of(self.get('/api/ioboard'))
        self.assertEqual([o['state'] for o in io['outputs'] if o['output'] == 'out1'], [1])
        self.assertEqual(self.post('/api/sender_cmd', {'c': 'grey threshold 800'}).status, 200)
        self.assertEqual(body_of(self.get('/api/sender_cmd'))['result'], 'ok grey threshold 800 mV')

    def test_battery_page_has_an_hour_of_history(self):
        d = body_of(self.get('/api/battery'))
        self.assertTrue(d['service'].startswith('com.victronenergy.battery.'))
        self.assertGreater(len(d['history']['t']), 300)                # an hour at 10 s
        self.assertEqual(len(d['history']['cells']), 4)

    def test_micro_sensors(self):
        d = body_of(self.get('/api/microsensors'))
        self.assertEqual([n['type'] for n in d['nodes']], ['air', 'presence'])
        self.assertTrue(all(n['online'] for n in d['nodes']))
        h = body_of(self.get('/api/microsensor_history', query='id=d4e5f6'))
        self.assertEqual(h['type'], 'presence')
        self.assertTrue(h['points'])

    def test_a_week_of_tank_levels(self):
        for tank in ('fresh', 'grey'):
            d = body_of(self.get('/api/tank_history', query='tank=' + tank))
            self.assertTrue(d['available'], tank)
            self.assertGreater(len(d['rows']), 500)
        g = body_of(self.get('/api/gas_history', query='window=604800'))
        self.assertGreater(len(g['rows']), 500)

    def test_usage(self):
        r = body_of(self.get('/api/usage'))
        self.assertGreater(len(r['rows']), 10)
        self.assertIsNotNone(r['outlook'])

    def test_firmware_lists_its_devices(self):
        names = [r['name'] for r in body_of(self.get('/api/firmware'))['devices']]
        self.assertIn('I/O extension', names)
        self.assertIn('Venus OS mods', names)

    def test_engine_makes_the_orion_charge(self):
        self.van.engine = True
        self.app.poll_dumps()
        orion = [s for s in body_of(self.get('/api/dashboard'))['sources'] if s['kind'] == 'alternator'][0]
        self.assertEqual((orion['charging'], orion['state']), (True, 'Bulk'))
        self.van.engine = False
        self.app.poll_dumps()
        orion = [s for s in body_of(self.get('/api/dashboard'))['sources'] if s['kind'] == 'alternator'][0]
        self.assertEqual((orion['charging'], orion['off_reason']), (False, 'engine off'))


class TestVanPureTests(unittest.TestCase):
    def test_values_move_and_commands_change_the_van(self):
        import fake_van
        van = fake_van.DemoVan(now=1000.0)
        soc = van.soc
        van.state[fake_van.SOLAR]['/Mode'] = 4                     # no sun: the battery only discharges
        van.step(now=1000.0 + 3600)
        self.assertLess(van.soc, soc)
        bus = fake_van.DemoBus(van=van, water_service='com.victronenergy.tank.water1')
        self.assertIn('com.victronenergy.tank.water1', bus.list_names())
        self.assertIn('com.victronenergy.tank.water1_grey', bus.list_names())
        self.assertEqual(bus.call_blocking('com.victronenergy.tank.water1', '/Hydro/Command', None, 'SetValue', 'v',
                                           ['truma set heat=off room=18']), 0)
        self.assertEqual((van.heat['heat'], van.heat['set']), (0, 18))
        self.assertEqual(bus.call_blocking(fake_van.MULTI, '/Mode', None, 'SetValue', 'v', [1]), 0)
        self.assertEqual(bus.get_object(fake_van.MULTI, '/Mode').GetValue(), 1)
        self.assertEqual(bus.call_blocking(fake_van.MULTI, '/Nonsense', None, 'SetValue', 'v', [1]), -1)
        got = []
        bus.get_object(fake_van.BAT, '/').GetValue(reply_handler=got.append)
        self.assertEqual(got[0]['/ProductName'], 'JK BMS')

    def test_micro_sensor_status_and_history(self):
        import fake_van
        air, radar = fake_van.demo_ms_status('air', 1000.0), fake_van.demo_ms_status('presence', 1000.0, armed=True)
        self.assertTrue(air['air']['ok'] and 600 <= air['air']['co2'] <= 680)
        self.assertEqual(radar['alarm']['state'], 'armed')
        self.assertIsNotNone(web_ui.ms.hist_sample(air))
        self.assertIsNotNone(web_ui.ms.hist_sample(radar))
        h = fake_van.demo_ms_history('air', 1700000000.0)
        self.assertEqual(len(h), 7 * 86400 // web_ui.ms.HIST_STEP_S)
        self.assertEqual(len(h[0]), 5)
        self.assertEqual(len(fake_van.demo_ms_history('presence', 1700000000.0)[0]), 4)

    def test_level_history_ends_at_now_and_stays_in_range(self):
        import fake_van
        for kind in ('fresh', 'grey', 'gas'):
            rows = fake_van.demo_level_history(kind, 50, 1000000, 7 * 86400)
            self.assertEqual(len(rows), 7 * 144)
            self.assertEqual(rows[-1][0], 1000000)
            self.assertAlmostEqual(rows[-1][1], 50, places=1)
            lo, hi = fake_van.DEMO_LEVEL[kind][1:3]
            self.assertTrue(all(lo <= r[1] <= hi for r in rows))
        fresh = fake_van.demo_level_history('fresh', 50, 1000000, 86400)
        self.assertGreater(fresh[0][1], fresh[-1][1])             # fresh water goes down over a day
        grey = fake_van.demo_level_history('grey', 50, 1000000, 86400)
        self.assertLess(grey[0][1], grey[-1][1])                  # grey water goes up


class TankHistoryTests(AppTestCase):
    def test_tank_levels(self):
        ours = [{'kind': 'tank', 'values': {'/Hydro/HeightMm': 300, '/Level': 57.04, '/Remaining': 0.057}},
                {'kind': 'tank', 'values': {'/Grey/Rods': 4, '/Level': 25, '/Remaining': None}},
                {'kind': 'tank', 'values': {'/Mopeka/DistanceMm': 100, '/Level': 40}},
                {'kind': 'temperature', 'values': {'/Level': 1}}]
        self.assertEqual(web_ui.tank_levels(ours), {'fresh': (57.0, 57.0), 'grey': (25, None)})

    def test_route_and_recorder(self):
        self.assertEqual(self.get('/api/tank_history', query='tank=black').status, 400)
        self.app.devices = lambda: ([{'kind': 'tank', 'service': 'x', 'values': {'/Hydro/HeightMm': 1, '/Level': 60.0, '/Remaining': 0.06}}], [])
        self.app.record_tanks()
        d = body_of(self.get('/api/tank_history', query='tank=fresh'))
        self.assertTrue(d['available'])
        self.assertEqual(d['rows'][-1][1:], [60.0, 60.0])
        g = body_of(self.get('/api/tank_history', query='tank=grey'))
        self.assertFalse(g['available'])
        self.assertEqual(g['rows'], [])


class FirmwareListTests(unittest.TestCase):
    def test_only_what_the_page_updates(self):
        services = {
            'com.victronenergy.tank.esp32_hydro': {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/FirmwareVersion': '5.6'},
            'com.victronenergy.tank.esp32_hydro_grey': {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/FirmwareVersion': '5.6'},
            'com.victronenergy.switch.io_board': {'/Mgmt/ProcessName': 'io_board.py', '/IoBoard/Firmware': '5.6'},
            'com.victronenergy.solarcharger.ttyS1': {'/ProductName': 'SmartSolar', '/CustomName': 'Solar', '/FirmwareVersion': 0x0163},
            'com.victronenergy.battery.ttyUSB0': {'/Mgmt/ProcessName': 'dbus-serialbattery.py', '/FirmwareVersion': '1.10.0'},
            'com.victronenergy.tank.mopeka_1': {'/Mgmt/ProcessName': 'mopeka_venus.py', '/FirmwareVersion': '1'},
        }
        rows = web_ui.firmware_list(services, {'installed': 'a' * 40, 'latest': 'b' * 40, 'available': True},
                                    '5.8', [{'name': 'Bedroom', 'fw': '1.2'}], '1.2')
        by = {r['name']: r for r in rows}
        # no Venus OS, no Victron devices, no BMS: they are updated elsewhere
        self.assertEqual([r['name'] for r in rows], ['Venus OS mods', 'I/O extension', 'Bedroom'])
        self.assertEqual(by['I/O extension']['state'], 'update')
        self.assertEqual(by['I/O extension']['card'], 'sendercard')
        self.assertEqual(by['Bedroom']['card'], 'msfwcard')
        self.assertEqual(by['Bedroom']['state'], 'ok')
        self.assertEqual(by['Venus OS mods']['state'], 'update')

    def test_board_seen_only_by_its_switch_driver(self):
        rows = web_ui.firmware_list({'s': {'/Mgmt/ProcessName': 'io_board.py', '/IoBoard/Firmware': '5.12'}}, {}, '5.12', [], None)
        self.assertEqual((rows[1]['installed'], rows[1]['state']), ('5.12', 'ok'))

    def test_unknown_latest_and_no_board(self):
        rows = web_ui.firmware_list({}, {}, None, [{'name': 'Air', 'fw': None}], None)
        self.assertEqual([r['state'] for r in rows], ['unknown', 'unknown'])


class OrionChargingTests(unittest.TestCase):
    """The driving view: when the Orion XS charges, by Victron's /Mode, /State and /DeviceOffReason."""
    def orion(self, **v):
        base = {'/ProductName': 'Orion XS', '/Connected': 1, '/Mode': 1, '/State': 0, '/Dc/0/Current': 0.0,
                '/Dc/0/Voltage': 13.2, '/Dc/In/V': 12.4}
        base.update(v)
        d = web_ui.dashboard_data([('com.victronenergy.dcdc.ttyS2', base)])
        return [s for s in d['sources'] if s['kind'] == 'alternator'][0]

    def test_engine_off_running_psu_and_switched_off(self):
        off = self.orion(**{'/DeviceOffReason': 0x80})
        self.assertEqual((off['charging'], off['off_reason']), (False, 'engine off'))
        run = self.orion(**{'/State': 3, '/Dc/0/Current': 30.0, '/Dc/0/Power': 420.0, '/Dc/In/V': 14.1})
        self.assertEqual((run['charging'], run['state'], run['a'], run['in_v'], run['error']), (True, 'Bulk', 30.0, 14.1, 0))
        self.assertFalse(self.orion(**{'/State': 11, '/Dc/0/Current': 5.0})['charging'])      # power supply mode
        self.assertFalse(self.orion(**{'/State': 3, '/Mode': 4})['charging'])                 # switched off
        self.assertEqual(self.orion(**{'/State': 2, '/ErrorCode': 17})['error'], 17)


class PageTransferTests(AppTestCase):
    """Slow phone hotspots: pages go gzip-compressed and are kept by the browser (ETag, 304)."""

    def test_page_gzip_and_etag(self):
        import gzip
        h = dict(basic(self.PASSWORD), **{'Accept-Encoding': 'gzip, deflate'})
        h = {k.lower(): v for k, v in h.items()}
        r = self.call('GET', '/', headers=h)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.headers.get('Content-Encoding'), 'gzip')
        with open(self.app.html, 'rb') as f:
            self.assertEqual(gzip.decompress(r.body), f.read())
        tag = r.headers['ETag']
        again = self.call('GET', '/', headers=dict(h, **{'if-none-match': tag}))
        self.assertEqual(again.status, 304)
        self.assertEqual(again.body, b'')
        plain = self.call('GET', '/', headers={k.lower(): v for k, v in basic(self.PASSWORD).items()})
        self.assertNotIn('Content-Encoding', plain.headers)
        self.assertIn(b'Cache-Control: no-cache', web_ui.build_response(plain))
        self.assertNotIn(b'no-store', web_ui.build_response(plain))

    def test_big_json_is_compressed_small_is_not(self):
        import gzip
        req = web_ui.Request('GET', '/api/x', {}, {'accept-encoding': 'gzip'}, b'', ('9.9.9.9', 1))
        big = web_ui.jsonr({'a': 'x' * 9000})
        out = web_ui.maybe_gzip(req, big)
        self.assertEqual(out.headers['Content-Encoding'], 'gzip')
        self.assertEqual(gzip.decompress(out.body), big.body)
        small = web_ui.jsonr({'a': 1})
        self.assertIs(web_ui.maybe_gzip(req, small), small)
        no = web_ui.Request('GET', '/api/x', {}, {}, b'', ('9.9.9.9', 1))
        self.assertIs(web_ui.maybe_gzip(no, big), big)


class DashboardStyleTests(AppTestCase):
    def test_choose_the_home_style(self):
        self.assertEqual(body_of(self.get('/api/dashboard'))['style'], 'classic')
        self.assertEqual(self.post('/api/dashboard_style', {'style': 'rainbow'}).status, 400)
        self.assertEqual(body_of(self.post('/api/dashboard_style', {'style': 'flow'}))['style'], 'flow')
        self.assertEqual(body_of(self.get('/api/dashboard'))['style'], 'flow')
        self.assertEqual(body_of(self.get('/api/state'))['dashboard_style'], 'flow')
        self.app = self.make_app(self.PASSWORD)
        self.assertEqual(body_of(self.get('/api/dashboard'))['style'], 'flow')      # kept (state/dashboard_style)


IP_OUT = ('1: lo    inet 127.0.0.1/8 scope host lo\n'
          '2: eth0    inet 192.168.1.10/24 brd 192.168.1.255 scope global eth0\n'
          '3: wlan0    inet 172.24.24.1/24 scope global wlan0\n'
          '4: tailscale0    inet 100.79.242.32/32 scope global tailscale0\n')


class AddressTests(AppTestCase):
    """The iPhone link: the page's address on the van network and over Tailscale."""

    def test_van_network_only(self):
        a = web_ui.parse_addresses(IP_OUT.replace('tailscale0    inet 100.79.242.32', 'tun9    inet 10.0.0.1'), 8088)
        self.assertEqual(a, {'local': 'http://192.168.1.10:8088', 'tailscale': None})

    def test_van_network_and_tailscale(self):
        a = web_ui.parse_addresses(IP_OUT, 8088, prefer='172.24.24.1')
        self.assertEqual(a, {'local': 'http://172.24.24.1:8088', 'tailscale': 'http://100.79.242.32:8088'})

    def test_tailscale_range_without_the_interface_name(self):
        a = web_ui.parse_addresses('5: ts9    inet 100.101.2.3/32 scope global ts9\n', 8090)
        self.assertEqual(a, {'local': None, 'tailscale': 'http://100.101.2.3:8090'})
        self.assertFalse(web_ui.is_tailscale_ip('100.128.0.1'))
        self.assertFalse(web_ui.is_tailscale_ip('100.63.0.1'))

    def test_magicdns_name_wins(self):
        a = web_ui.parse_addresses(IP_OUT, 8088, tailscale_host=' venus.tail1234.ts.net ')
        self.assertEqual(a['tailscale'], 'http://venus.tail1234.ts.net:8088')

    def test_state_has_addresses_only_when_unlocked(self):
        self.app._addresses = (time.time() + 1000, web_ui.parse_addresses(IP_OUT, 8088))
        self.assertEqual(body_of(self.get('/api/state'))['addresses']['tailscale'], 'http://100.79.242.32:8088')
        self.assertIsNone(body_of(self.get('/api/state', auth=False))['addresses'])


class BackupWifiTests(AppTestCase):
    """The phone hotspot while the van Wi-Fi is gone (routes_wifi.py)."""

    def setUp(self):
        super(BackupWifiTests, self).setUp()
        with open(self.config, 'a') as f:
            f.write('\n[backup_wifi]\nssid = Van phone\npassword = secret123\n')
        self.connman = os.path.join(self.tmp, 'connman')
        os.makedirs(self.connman)
        self.app.CONNMAN_DIRS = (self.connman,)
        self.nets = [{'name': 'Starlink', 'id': 'wifi_a', 'state': 'online', 'strength': 70, 'security': ['psk']},
                     {'name': 'Van phone', 'id': 'wifi_b', 'state': 'idle', 'strength': 60, 'security': ['psk']}]
        self.app.wifi_services = lambda: self.nets
        self.sent = []
        self.app._notify_send = lambda key, text, cooldown: self.sent.append(text)
        self.app.backup_scan = lambda: None
        self.app.backup_devices = lambda: []

    def test_the_phone_app_sends_its_hotspot(self):
        # Van Display → Settings → Backup Wi-Fi posts exactly this (the section is made when missing)
        with open(self.config, 'w') as f:
            f.write('[web]\nport = 8088\npassword = %s\n' % self.PASSWORD)
        self.assertFalse(body_of(self.get('/api/state', auth=False))['backup']['set'])
        form = {'section': 'backup_wifi', 'f.ssid': 'Redmi hotspot', 'f.password': 'abcd1234', 'f.auto': 'yes'}
        self.assertEqual(self.post('/api/driver_config', form, csrf=False).status, 403)
        r = self.post('/api/driver_config', form)
        self.assertEqual(r.status, 200, body_of(r))
        self.assertTrue(body_of(self.get('/api/state', auth=False))['backup']['set'])
        self.assertEqual(self.post('/api/driver_config', dict(form, **{'f.password': 'short'})).status, 400)

    def test_connman_file_and_van_learned(self):
        self.app.backup_tick(now=1000)
        with open(os.path.join(self.connman, 'vanmods-backup.config')) as f:
            text = f.read()
        self.assertIn('Name = Van phone\n', text)
        self.assertIn('Passphrase = secret123\n', text)
        with open(os.path.join(self.tmp, 'state', 'wifi_van')) as f:
            self.assertEqual(f.read().strip(), 'Starlink')
        # removed again with the setting
        with open(self.config, 'w') as f:
            f.write('[web]\nport = 8088\npassword = %s\n' % self.PASSWORD)
        self.app.backup_tick(now=1030)
        self.assertFalse(os.path.exists(os.path.join(self.connman, 'vanmods-backup.config')))

    def test_on_the_hotspot_and_back(self):
        self.app.backup_tick(now=1000)
        self.nets = [dict(self.nets[1], state='online')]
        self.app.backup_tick(now=1200)
        self.assertEqual(self.sent, ['Van Wi-Fi gone · on the phone hotspot'])
        st = body_of(self.get('/api/state', auth=False))['backup']
        self.assertTrue(st['on'])
        self.assertFalse(st['van_seen'])
        self.assertNotIn('ssid', st)                        # no names without the login
        # the van Wi-Fi in range again: reported after a minute, the Pi moves back after 5
        connected = []
        self.app.backup_connect = connected.append
        self.nets.append({'name': 'Starlink', 'id': 'wifi_a', 'state': 'idle', 'strength': 70, 'security': ['psk']})
        self.app.backup_tick(now=1230)
        self.app.backup_tick(now=1300)
        self.assertTrue(web_ui.backup_wifi.report(self.app._bk, 1300)['van_seen'])
        self.app.backup_tick(now=1230 + web_ui.backup_wifi.BACK_S)
        self.assertEqual(connected, ['Starlink'])
        self.nets = [dict(self.nets[1], state='online')]
        self.app.backup_tick(now=1600)
        self.assertEqual(self.sent[-1], 'Back on the van Wi-Fi')

    def test_devices_get_the_hotspot(self):
        cmds, jobs = [], []
        self.app.send_sender_command = lambda c: cmds.append(c) or (True, None, 200)
        self.app.ms_job = lambda nid, method, path, data=None, token=None, then=None, label='': jobs.append((nid, path, data, token))
        self.app.backup_devices = lambda: [
            {'key': 'io', 'name': 'I/O extension', 'kind': 'io', 'reported': '', 'on': False},
            {'key': 'ms_a1', 'name': 'Air', 'kind': 'ms', 'nid': 'a1', 'token': 'tok', 'reported': 'Old', 'on': False},
            {'key': 'ms_b2', 'name': 'Old one', 'kind': 'ms', 'nid': 'b2', 'token': 't2', 'reported': None, 'on': False}]
        self.app.backup_tick(now=1000)
        self.assertEqual(cmds, ['wifi backup Van phone\tsecret123'])
        self.assertEqual(jobs, [('a1', '/api/cmd', 'c=backup&ssid=Van%20phone&pass=secret123', 'tok')])
        self.app.backup_tick(now=1030)                       # not again within 10 minutes
        self.assertEqual(len(cmds), 1)
        r = body_of(self.get('/api/backup_wifi'))
        self.assertEqual([d['status'] for d in r['devices']], ['ready', 'wait', 'wait', 'old'])
        self.assertEqual(r['van'], 'Starlink')

    def test_setting_checks(self):
        r = self.post('/api/driver_config', {'section': 'backup_wifi', 'f.ssid': 'Phone', 'f.password': 'short'})
        self.assertEqual(r.status, 400)
        r = self.post('/api/driver_config', {'section': 'backup_wifi', 'f.ssid': 'Phone', 'f.password': 'longenough'})
        self.assertEqual(r.status, 200)
        self.assertIn('[backup_wifi]', self.config_text())


class ConnectivityTests(AppTestCase):
    """Settings -> Wi-Fi (routes_wifi.py): the Pi's Wi-Fi, the Venus OS access point."""

    def setUp(self):
        super(ConnectivityTests, self).setUp()
        self.cm = os.path.join(self.tmp, 'connman')
        os.makedirs(self.cm)
        self.app.CONNMAN_DIRS = (self.cm,)
        self.nets = [{'name': 'Starlink', 'id': 'wifi_a', 'path': '/s/wifi_a', 'state': 'online', 'strength': 70, 'saved': True, 'security': ['psk']},
                     {'name': 'Camp', 'id': 'wifi_b', 'path': '/s/wifi_b', 'state': 'idle', 'strength': 30, 'saved': False, 'security': []}]
        self.app.wifi_services = lambda: self.nets
        self.app.net_cable = lambda: False
        self.ap = [1]
        self.app.net_ap = lambda: self.ap[0]
        self.calls = []
        self.app._connman = lambda path, iface, method: self.calls.append((path, method))
        self.app.backup_scan = lambda: self.calls.append(('scan',))
        self.app.backup_connect = lambda name: self.calls.append(('connect', name))
        self.app.backup_devices = lambda: []
        timer = mock.patch.object(web_ui.routes_wifi.GLib, 'timeout_add', lambda ms, f: None, create=True)
        timer.start()
        self.addCleanup(timer.stop)

    def joined(self):
        return [n['ssid'] for n in self.app.joined_networks()]

    def join(self, **form):
        r = self.post('/api/network', dict({'do': 'join'}, **form))
        self.assertEqual(r.status, 200, r.body)
        return self.app._join

    def test_lists_networks_without_passwords(self):
        d = body_of(self.get('/api/network'))
        self.assertEqual(d['pi'], {'name': 'Starlink', 'strength': 70})
        self.assertEqual([(n['name'], n['secure'], n['saved']) for n in d['networks']], [('Starlink', True, True), ('Camp', False, False)])
        self.assertEqual(d['ap'], 1)

    def test_join_writes_connmans_file(self):
        r = self.post('/api/network', {'do': 'join', 'ssid': 'Camp', 'password': 'secret-pw'})
        self.assertEqual(r.status, 200, r.body)
        with open(os.path.join(self.cm, 'vanmods-join.config')) as f:
            text = f.read()
        self.assertIn('Name = Camp', text)
        self.assertIn('Passphrase = secret-pw', text)
        self.assertIn(('connect', 'Camp'), self.calls)
        self.assertNotIn('secret-pw', r.body.decode())
        self.assertEqual(self.post('/api/network', {'do': 'join', 'ssid': 'Camp', 'password': 'short'}).status, 400)

    def test_every_joined_network_stays_saved(self):
        t = self.join(ssid='Camp', password='secret-pw')['start']
        self.nets[1].update(state='ready')
        self.app.join_tick(t + 5)
        self.assertEqual(body_of(self.get('/api/network'))['join'], {'ssid': 'Camp', 'st': 'ok', 'msg': 'Connected to “Camp”.'})
        self.join(ssid='Harbour', password='harbour-pw', hidden='1')
        self.assertEqual(self.joined(), ['Harbour', 'Camp'])
        self.assertEqual(self.post('/api/network', {'do': 'forget', 'ssid': 'Camp'}).status, 200)
        self.assertEqual(self.joined(), ['Harbour'])

    def test_wrong_password_goes_back(self):
        self.app.net_join_file(web_ui.backup_wifi.join_text([{'ssid': 'Camp', 'password': 'the-good-one', 'hidden': False}]))
        t = self.join(ssid='Camp', password='wrong-one')['start']
        self.assertEqual(self.post('/api/network', {'do': 'join', 'ssid': 'Other', 'password': ''}).status, 409)   # one at a time
        self.nets[1].update(state='failure', error='invalid-key')
        self.app.join_tick(t + 8)
        j = body_of(self.get('/api/network'))['join']
        self.assertEqual((j['st'], j['msg']), ('failed', 'Wrong password for “Camp”. Back on “Starlink”.'))
        self.assertEqual(self.app.joined_networks()[0]['password'], 'the-good-one')
        self.assertEqual(self.calls[-1], ('connect', 'Starlink'))

    def test_the_devices_go_first(self):
        cmds, jobs = [], []
        self.app.send_sender_command = lambda c: cmds.append(c) or (True, None, 200)
        self.app.ms_job = lambda nid, method, path, data=None, token=None, then=None, label='': jobs.append((nid, path, data))
        dev = {'reported': '', 'on': False, 'ssid': 'Starlink', 'known': ['Starlink'], 'ok': True, 'add': True}
        self.app.backup_devices = lambda: [
            dict(dev, key='io', name='I/O extension', kind='io'), dict(dev, key='ms_a', name='Air', kind='ms', nid='a', token='t'),
            dict(dev, key='ms_b', name='Old', kind='ms', nid='b', token='t', add=False)]
        j = self.join(ssid='Camp', password='secret-pw', devices='1')
        self.assertEqual(cmds, ['wifi try Camp\tsecret-pw'])
        self.assertEqual(jobs, [('a', '/api/wifi', 'ssid=Camp&try=1&pass=secret-pw')])
        self.assertEqual((j['devices'], self.joined()), (['I/O extension', 'Air'], []))      # the Pi waits for them
        self.app.join_tick(j['start'])
        self.assertEqual(self.joined(), ['Camp'])
        # the devices learn what the Pi knows, one network each at a time, not again within 10 minutes
        j['st'] = 'ok'
        del cmds[:], jobs[:]
        self.app.backup_tick(now=1000)
        self.app.backup_tick(now=1030)
        self.assertEqual(cmds, ['wifi add Camp\tsecret-pw'])
        self.assertEqual(jobs, [('a', '/api/wifi', 'ssid=Camp&add=1&pass=secret-pw')])

    def test_forget_keeps_one_way_in(self):
        self.ap[0] = 0
        self.assertEqual(self.post('/api/network', {'do': 'forget', 'ssid': 'Starlink'}).status, 409)
        self.ap[0] = 1
        self.assertEqual(self.post('/api/network', {'do': 'forget', 'ssid': 'Starlink'}).status, 200)
        self.assertIn(('/s/wifi_a', 'Remove'), self.calls)

    def test_access_point_switch(self):
        sent = []

        class Bus(object):
            def call_blocking(inner, name, path, iface, method, sig, args, timeout=None):
                sent.append((name, path, int(args[0])))
                return 0
        self.app._bus = Bus()
        self.assertEqual(self.post('/api/network', {'do': 'ap', 'on': '0'}).status, 200)
        self.assertEqual(sent, [('com.victronenergy.settings', '/Settings/Services/AccessPoint', 0)])

    def test_needs_the_pin(self):
        self.assertEqual(self.post('/api/network', {'do': 'scan'}, auth=False).status, 401)
