"""
The I/O extension's own page inside Venus OS mods: /ioext/ relays the board's web page and its API through the Pi.

The board serves its page on the van Wi-Fi only; over Tailscale (or from the Android display) the phone cannot reach
it. The Pi can: /ioext/<path> goes to http://<board>/<path> with curl (a child process, so the main loop never
waits) and the answer comes back to the browser. Devices -> I/O extension -> Settings shows it in a frame.

What is relayed (nothing else): the page, its status and its commands. Firmware uploads go through Settings ->
Updates instead. The board page sends the PIN as the X-Pin header with every request (the relay adds it to the
page's own reads too): with the login on, the Pi checks it against its own PIN (the board has the same one) and
passes it on to the board, which checks it again for changes. A POST needs the X-Pin header to be there at all,
so a foreign web site cannot post to the board through the Pi (the header forces the browser to ask first).

A mixin of web_ui.App (self.sender_section, self.password, self.login, self.note_failure, self.throttled,
self.state_dir). The pure helpers are module functions, tested in tests/test_routes_ioext.py.
"""

import os

from starlink_hub import run_async
from web_core import Later, Response, jsonr

GETS = ('/', '/api/status', '/api/io', '/api/pins', '/api/wifiscan', '/api/dlog')
POSTS = ('/api/cmd', '/api/password')
TIMEOUT_S = 12
MARK = b'\n@@ioext@@ '

# put in front of the board page's own script: every request carries the PIN and goes to /ioext/... (the page
# uses absolute paths like '/api/status'); and the page knows it runs inside Venus OS mods
SHIM = (b'<script>(function(){var f=window.fetch;window.fetch=function(u,o){o=o||{};var h={};try{h["X-Pin"]='
        b'sessionStorage.getItem("pin")||""}catch(e){}o.headers=Object.assign(h,o.headers||{});'
        b'if(typeof u==="string"&&u.charAt(0)==="/")u=u.slice(1);return f(u,o)};'
        b'document.documentElement.classList.add("in-mods")})();</script>')


def note_page(text):
    """What the frame shows when the board cannot be reached (a page, not an error: the frame stays tidy)."""
    return Response(200, ('<!doctype html><meta name="viewport" content="width=device-width"><body style="margin:0;padding:24px;'
                          'background:#000;color:#8b949e;font:15px system-ui,sans-serif">%s</body>' % text), 'text/html; charset=utf-8',
                    {'Cache-Control': 'no-store'})


def board_host(section, state_dir):
    """The board's address: [esp32] sensor_host, or the one the water driver learned (state/<service>.ip)."""
    if not section:
        return ''
    host = (section.get('sensor_host') or '').strip()
    if host:
        return host
    try:
        with open(os.path.join(state_dir, '%s.ip' % (section.get('service') or 'esp32_hydro'))) as f:
            return f.read().strip()
    except OSError:
        return ''


def board_path(path):
    """/ioext/api/status -> /api/status; None for anything that is not relayed."""
    if path in ('/ioext', '/ioext/'):
        return '/'
    if not path.startswith('/ioext/'):
        return None
    return path[len('/ioext'):]


def patch_page(html):
    """The board page, made to work under /ioext/: the shim goes in before its first script."""
    i = html.find(b'<script')
    return html + SHIM if i < 0 else html[:i] + SHIM + html[i:]


def curl_config(url, pin, body=None):
    """curl -K - config: the PIN stays out of the process list."""
    esc = lambda s: s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')
    lines = ['url = "%s"' % esc(url), 'compressed']
    if pin is not None:
        lines.append('header = "X-Pin: %s"' % esc(pin))
    if body is not None:
        lines += ['header = "Content-Type: application/x-www-form-urlencoded"', 'data-binary = "%s"' % esc(body)]
    return ('\n'.join(lines) + '\n').encode('utf-8')


def parse_answer(out):
    """curl's output with `-w MARK%{http_code} %{content_type}` -> (status, content type, body); status 0 = none."""
    out = out or b''
    i = out.rfind(MARK)
    if i < 0:
        return 0, '', b''
    code, _, ctype = out[i + len(MARK):].decode('latin-1').strip().partition(' ')
    try:
        status = int(code)
    except ValueError:
        status = 0
    return status, ctype or 'text/plain', out[:i]


class IoextRoutes(object):
    def ioext_proxy(self, req, ip):
        path = board_path(req.path)
        if path is None:
            return None
        if not ((req.method == 'GET' and path in GETS) or (req.method == 'POST' and path in POSTS)):
            return Response(404, 'Not relayed: use Settings -> Updates for the firmware.', 'text/plain')
        pin = req.headers.get('x-pin')
        if req.method == 'POST' and pin is None:
            return Response(403, 'denied: missing request header', 'text/plain')
        if path != '/' and self.login and self.password:
            if self.throttled(ip):
                return Response(429, 'denied: too many wrong tries, wait 5 minutes', 'text/plain')
            given = pin or ''
            ok = len(given) == len(self.password) and all(a == b for a, b in zip(given, self.password))
            if not ok:
                if given:
                    self.note_failure(ip, 'x-pin:' + given)   # one wrong PIN counts once, like a wrong login
                return Response(403, 'denied: PIN needed', 'text/plain')
        host = board_host(self.sender_section(), self.state_dir)
        if not host:
            if path == '/':
                return note_page('The Pi does not know the I/O extension\'s address yet. Is it on the van Wi-Fi?')
            return Response(502, 'The Pi does not know the I/O extension\'s address yet (is it on the van Wi-Fi?)', 'text/plain')
        body = req.body.decode('utf-8', 'replace') if req.method == 'POST' else None
        cfg = curl_config('http://%s%s' % (host, path), pin, body)

        self._ioext_n = getattr(self, '_ioext_n', 0) + 1
        tmp = os.path.join(self.state_dir, 'ioext-%d.tmp' % (self._ioext_n % 8))   # the page is ~45 kB: not through a pipe
        try:
            os.makedirs(self.state_dir, exist_ok=True)
        except OSError:
            pass

        def start(done):
            def finished(rc, out):
                status, ctype, _ = parse_answer(out)
                try:
                    with open(tmp, 'rb') as f:
                        data = f.read()
                    os.remove(tmp)
                except OSError:
                    data = b''
                if not status:
                    done(note_page('The I/O extension does not answer at %s. Is it on the van Wi-Fi?' % host) if path == '/'
                         else Response(502, 'No answer from the I/O extension at %s.' % host, 'text/plain'))
                    return
                if path == '/' and status == 200:
                    data = patch_page(data)
                done(Response(status, data, ctype, {'Cache-Control': 'no-store'}))
            run_async(['curl', '-s', '-m', str(TIMEOUT_S - 2), '-K', '-', '-o', tmp, '-w', MARK.decode() + '%{http_code} %{content_type}'],
                      finished, input_bytes=cfg, timeout=TIMEOUT_S)
        return Later(start)
