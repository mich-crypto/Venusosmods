import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import routes_ioext as rx  # noqa: E402
from web_core import Later  # noqa: E402
from test_web_ui import AppTestCase  # noqa: E402


class Helpers(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(rx.board_path('/ioext/'), '/')
        self.assertEqual(rx.board_path('/ioext'), '/')
        self.assertEqual(rx.board_path('/ioext/api/status'), '/api/status')
        self.assertIsNone(rx.board_path('/api/status'))

    def test_page_gets_the_shim_before_its_script(self):
        out = rx.patch_page(b'<html><body><p>x</p><script>go()</script></body></html>')
        self.assertLess(out.index(b'X-Pin'), out.index(b'go()'))
        self.assertIn(b'u.slice(1)', out)                       # '/api/status' -> 'api/status' under /ioext/

    def test_answer(self):
        self.assertEqual(rx.parse_answer(rx.MARK + b'200 application/json'), (200, 'application/json', b''))
        self.assertEqual(rx.parse_answer(b'')[0], 0)

    def test_config_keeps_the_pin_out_of_argv_and_escapes(self):
        cfg = rx.curl_config('http://10.0.0.5/api/cmd', '123456', 'c=out%201%20on').decode()
        self.assertIn('header = "X-Pin: 123456"', cfg)
        self.assertIn('data-binary = "c=out%201%20on"', cfg)
        self.assertIn('url = "http://10.0.0.5/api/cmd"', rx.curl_config('http://10.0.0.5/api/cmd', None).decode())
        self.assertNotIn('X-Pin', rx.curl_config('http://h/', None).decode())

    def test_board_host(self):
        self.assertEqual(rx.board_host({'sensor_host': ' 10.0.0.9 '}, '/nope'), '10.0.0.9')
        self.assertEqual(rx.board_host(None, '/nope'), '')


class Relay(AppTestCase):
    def req(self, method, path, pin=None, body=None):
        headers = {} if pin is None else {'x-pin': pin}
        return self.call(method, path, form=body, headers=headers)

    def test_the_page_needs_no_pin_its_data_does(self):
        with mock.patch.object(rx, 'board_host', return_value='10.0.0.5'):
            self.assertIsInstance(self.req('GET', '/ioext/'), Later)
            self.assertEqual(self.req('GET', '/ioext/api/status').status, 403)
            self.assertIsInstance(self.req('GET', '/ioext/api/status', pin=self.PASSWORD), Later)
            self.assertEqual(self.req('GET', '/ioext/api/status', pin='000000').status, 403)

    def test_only_known_paths_and_a_post_needs_the_header(self):
        with mock.patch.object(rx, 'board_host', return_value='10.0.0.5'):
            self.assertEqual(self.req('POST', '/ioext/update', pin=self.PASSWORD).status, 404)
            self.assertEqual(self.req('GET', '/ioext/api/../etc', pin=self.PASSWORD).status, 404)
            self.assertEqual(self.req('POST', '/ioext/api/cmd', body={'c': 'out 1 on'}).status, 403)
            self.assertIsInstance(self.req('POST', '/ioext/api/cmd', pin=self.PASSWORD, body={'c': 'out 1 on'}), Later)

    def test_no_address_yet(self):
        with mock.patch.object(rx, 'board_host', return_value=''):
            self.assertEqual(self.req('GET', '/ioext/api/status', pin=self.PASSWORD).status, 502)

    def test_relays_with_curl_and_patches_the_page(self):
        seen = {}

        def fake_run(argv, cb, input_bytes=None, timeout=10):
            seen['argv'], seen['cfg'] = argv, input_bytes
            with open(argv[argv.index('-o') + 1], 'wb') as f:
                f.write(b'<html><script>x()</script></html>')
            cb(0, rx.MARK + b'200 text/html')
        with mock.patch.object(rx, 'board_host', return_value='10.0.0.5'), mock.patch.object(rx, 'run_async', fake_run):
            later = self.req('GET', '/ioext/')
            got = []
            later.start(got.append)
        self.assertEqual(got[0].status, 200)
        self.assertIn(b'X-Pin', got[0].body)
        self.assertIn(b'url = "http://10.0.0.5/"', seen['cfg'])
        self.assertNotIn(self.PASSWORD, ' '.join(seen['argv']))


if __name__ == '__main__':
    unittest.main()
