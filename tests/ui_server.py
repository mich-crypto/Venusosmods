#!/usr/bin/env python3
"""
Serve the real mods page for the browser test (tests/ui_smoke.mjs), without Venus OS or D-Bus.

It uses the unit tests' App (test_web_ui.AppTestCase: a fake D-Bus, a temporary config.ini, password
pw-XYZ-123) on the test van (fake_van.py), so every page has its values. The login is real: requests
without the password are locked, like on the Pi.

  python3 tests/ui_server.py [PORT]      # PORT 0 (default): a free port; prints "listening on <port>"
"""

import http.server
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fake_van           # noqa: E402
import test_web_ui as T   # noqa: E402
import web_ui            # noqa: E402


FAKE_IP = ('1: lo    inet 127.0.0.1/8 scope host lo\n'
           '2: wlan0    inet 192.168.1.10/24 brd 192.168.1.255 scope global wlan0\n'
           '3: tailscale0    inet 100.79.242.32/32 scope global tailscale0\n')


def make_app():
    tc = T.AppTestCase('setUp')
    tc.setUp()
    app = tc.app
    fake_van.seed(app)
    app.poll_dumps()
    # the CP plus takes a change after a few seconds (on a van: up to about a minute), so the pages show the steps
    app._bus.van.cp_delay = float(os.environ.get('CP_DELAY', '4'))
    # the Pi's addresses as `ip -o -4 addr show` would give them: the van network and Tailscale
    app._addresses = (time.time() + 10 ** 9, web_ui.parse_addresses(FAKE_IP, 8088, '192.168.1.10'))
    return app, tc.PASSWORD


def main():
    app, password = make_app()

    class Handler(http.server.BaseHTTPRequestHandler):
        def go(self, method):
            path, _, query = self.path.partition('?')
            n = int(self.headers.get('content-length') or 0)
            body = self.rfile.read(n) if n else b''
            headers = {k.lower(): v for k, v in self.headers.items()}
            if getattr(app, '_tjob', None) is not None:
                app.poll_dumps()                     # the Pi's GLib poll and timer: no loop here, so on each request
                app.truma_job_tick()
            r = app.handle(web_ui.Request(method, path, web_ui.parse_form(query), headers, body, ('127.0.0.1', 1)))
            self.send_response(r.status)
            self.send_header('Content-Type', r.ctype)
            for k, v in r.headers.items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(r.body)
            except (BrokenPipeError, ConnectionResetError):
                pass                                 # the browser moved on to the next page

        def do_GET(self):
            self.go('GET')

        def do_POST(self):
            self.go('POST')

        def log_message(self, *a):
            pass

    # one request at a time, like the GLib loop on the Pi
    server = http.server.HTTPServer(('127.0.0.1', int(sys.argv[1]) if len(sys.argv) > 1 else 0), Handler)
    print('listening on %d password %s' % (server.server_address[1], password), flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
