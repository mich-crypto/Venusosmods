#!/usr/bin/env python3
"""
Serve the real mods page for the browser test (tests/ui_smoke.mjs), without Venus OS or D-Bus.

It uses the unit tests' App (test_web_ui.AppTestCase: a fake D-Bus, a temporary config.ini, password
pw-XYZ-123) with demo mode on, so every page has the demo van's values. The login is real: requests
without the password are locked, like on the Pi.

  python3 tests/ui_server.py [PORT]      # PORT 0 (default): a free port; prints "listening on <port>"
"""

import http.server
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import test_web_ui as T   # noqa: E402
import web_ui            # noqa: E402


def make_app():
    tc = T.AppTestCase('setUp')
    tc.setUp()
    app = tc.app
    app.demo = True
    app._demo_bus = None
    app.poll_dumps()
    return app, tc.PASSWORD


def main():
    app, password = make_app()

    class Handler(http.server.BaseHTTPRequestHandler):
        def go(self, method):
            path, _, query = self.path.partition('?')
            n = int(self.headers.get('content-length') or 0)
            body = self.rfile.read(n) if n else b''
            headers = {k.lower(): v for k, v in self.headers.items()}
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
