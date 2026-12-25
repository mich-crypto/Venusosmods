"""
The I/O extension over the Wi-Fi network instead of Bluetooth.

The sensor's own web server already answers everything the Bluetooth link does:
  GET  /api/status?pi=1        the reading (level, litres, temperatures, ...) - replaces the broadcast
  POST /api/cmd?pi=1  c=...    any serial command, the answer as text - replaces the link frames
  POST /update                 a firmware file (multipart) - replaces the Bluetooth update
'pi=1' tells the sensor the Pi is there (like a Bluetooth check-in).

WifiClient has the interface of ble_gatt.GattClient (exchange / finish / busy / keep_connected),
so the water driver's check-ins, commands, live view, logs and heater work unchanged over it.

Venus OS ships a trimmed Python (no urllib / threading guaranteed), so the requests are made
with curl, or busybox wget when curl is missing, as child processes (starlink_hub.run_async):
the GLib main loop never waits for the network.
"""

import json
import os
import socket
import time

from starlink_hub import run_async

EOT = b'\x04'
TIMEOUT_S = 6


def quote(text):
    """Percent-encode for a form body (urllib is not on every Venus OS)."""
    safe = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~'
    return ''.join(c if c in safe else ''.join('%%%02X' % b for b in c.encode('utf-8')) for c in text)


def request_argv(url, post_file=None, post_data=None, content_type=None, timeout=TIMEOUT_S, header=None):
    """sh script: curl, else wget; the answer on stdout, exit code != 0 on failure.
    header: one extra request header ("X-Pin: 123456"), passed as an argument, never in the script."""
    ct = content_type or 'application/x-www-form-urlencoded'
    if post_file:
        c = 'curl -fsS -m %d -H "Content-Type: %s" --data-binary @"$2" "$1"' % (timeout, ct)
        w = 'wget -q -T %d -O - --header "Content-Type: %s" --post-file "$2" "$1"' % (timeout, ct)
        arg = post_file
    elif post_data is not None:
        c = 'curl -fsS -m %d -H "Content-Type: %s" --data-binary "$2" "$1"' % (timeout, ct)
        w = 'wget -q -T %d -O - --header "Content-Type: %s" --post-data "$2" "$1"' % (timeout, ct)
        arg = post_data
    else:
        c = 'curl -fsS -m %d "$1"' % timeout
        w = 'wget -q -T %d -O - "$1"' % timeout
        arg = ''
    if header:
        c = c.replace('curl ', 'curl -H "$3" ', 1)
        w = w.replace('wget ', 'wget --header "$3" ', 1)
    script = ('if command -v curl >/dev/null 2>&1; then %s; else %s; fi' % (c, w))
    return ['sh', '-c', script, 'http', url, arg] + ([header] if header else [])


def http(callback, url, timeout=TIMEOUT_S, **kw):
    """callback(ok, text) from the main loop."""
    def done(rc, out):
        text = (out or b'').decode('utf-8', 'replace')
        if rc is None:
            callback(False, 'no answer within %d s' % timeout)
        elif rc != 0:
            callback(False, text.strip().splitlines()[-1] if text.strip() else 'request failed (%d)' % rc)
        else:
            callback(True, text)
    run_async(request_argv(url, timeout=timeout, **kw), done, timeout=timeout + 2, with_errors=False)


def multipart_file(path, out_path):
    """The firmware as a multipart/form-data body (field "fw", like the sensor's page): content type."""
    boundary = '----venusosmods%d' % int(time.time() * 1000)
    with open(path, 'rb') as f:
        data = f.read()
    with open(out_path, 'wb') as f:
        f.write(('--%s\r\nContent-Disposition: form-data; name="fw"; filename="%s"\r\n'
                 'Content-Type: application/octet-stream\r\n\r\n' % (boundary, os.path.basename(path))).encode())
        f.write(data)
        f.write(('\r\n--%s--\r\n' % boundary).encode())
    return 'multipart/form-data; boundary=' + boundary


class WifiClient(object):
    """Stand-in for GattClient over HTTP. Frames: b'C<command>' each become one request,
    b'Cauth ...' is skipped (the sensor's web server has no password), data frames
    (Bluetooth update) are refused: over Wi-Fi the whole file goes to /update instead."""

    def __init__(self, host, on_notify, pins=None):
        """pins: callable -> (PIN, previous PIN), sent as X-Pin (firmware 5.1+ needs it for changes)."""
        self.host = host
        self.pins = pins or (lambda: ('', ''))
        self._use_old = False                    # the sender still has the previous PIN
        self._retry = None
        self.mac = 'WIFI'
        self._on_notify = on_notify
        self.busy = False
        self.keep_connected = False
        self.frames_sent = 0
        self.trace = None
        self._done_cb = None
        self._t0 = 0
        self._frames = []

    def _t(self, text):
        if self.trace is not None:
            try:
                self.trace('%5.1fs %s' % (time.monotonic() - self._t0, text))
            except Exception:
                pass

    def exchange(self, frames, done_cb):
        if self.busy:
            done_cb(False, 'busy')
            return
        self.busy = True
        self._done_cb = done_cb
        self.frames_sent = 0
        self._t0 = time.monotonic()
        self._frames = list(frames)
        self._next()

    def _next(self):
        if not self.busy:
            return
        while self._frames and self._frames[0].startswith(b'Cauth '):
            self._frames.pop(0)
            self.frames_sent += 1
        if not self._frames:
            self._end(True, None)
            return
        f = self._frames.pop(0)
        if not f.startswith(b'C'):
            self._end(False, 'Bluetooth data packets cannot go over Wi-Fi')
            return
        cmd = f[1:].decode('utf-8', 'replace')
        self.frames_sent += 1
        self._post(cmd, self._use_old)

    def _post(self, cmd, old):
        pin, prev = self.pins()
        use = prev if old else pin
        self._retry = (cmd, not old) if (pin and prev and pin != prev) else None
        http(self._answer, 'http://%s/api/cmd?pi=1' % self.host, post_data='c=' + quote(cmd),
             header=('X-Pin: ' + use) if use else None)

    def _answer(self, ok, text):
        if not self.busy:
            return
        if not ok:
            self._end(False, 'Wi-Fi: %s' % text)
            return
        if text.startswith('denied: PIN needed') and self._retry:
            cmd, old = self._retry               # the PIN was just changed on the Pi: try the other one once
            self._retry = None
            self._use_old = old
            pin, prev = self.pins()
            http(self._answer, 'http://%s/api/cmd?pi=1' % self.host, post_data='c=' + quote(cmd),
                 header='X-Pin: ' + (prev if old else pin))
            return
        self._on_notify(text.encode('utf-8') + EOT)      # may call finish()
        self._next()

    def finish(self):
        self._end(True, None)

    def _end(self, ok, error):
        if self.busy:
            self.busy = False
            self._frames = []
            self._t('done' if ok else 'failed: %s' % error)
            cb, self._done_cb = self._done_cb, None
            if cb:
                cb(ok, error)

    def close(self):
        self.busy = False


class StatusPoller(object):
    """Reads /api/status every interval s, every FAST_S s while fast is set (the tank is
    filling); on_status(dict) or on_error(text) in the main loop."""
    FAST_S = 1

    def __init__(self, host, interval, on_status, on_error):
        self.host, self.interval = host, interval
        self.on_status, self.on_error = on_status, on_error
        self._running = False
        self.fast = False
        self._last = 0.0

    def start(self, glib):
        glib.timeout_add_seconds(self.FAST_S, self._beat)
        glib.timeout_add(500, lambda: (self.tick(), False)[1])

    def _beat(self):
        if self.fast or time.monotonic() - self._last >= self.interval - 0.2:
            self.tick()
        return True

    def tick(self):
        if not self._running:
            self._running = True
            self._last = time.monotonic()
            http(self._done, 'http://%s/api/status?pi=1' % self.host)
        return True

    def _done(self, ok, text):
        self._running = False
        if not ok:
            self.on_error(text)
            return
        try:
            d = json.loads(text)
        except ValueError:
            self.on_error('not a sensor answer')
            return
        self.on_status(d)


# ---------------------------------------------------------------- change notices from the board (firmware 5.19+)
NOTICE_PORT_IO = 41236          # "vom-io io": an output, input, EBL state or wall switch changed
NOTICE_PORT_WATER = 41237       # "vom-io water": the heater status changed


def is_ip(host):
    try:
        socket.inet_aton(host)
        return host.count('.') == 3
    except (OSError, ValueError):
        return False


class NoticeListener(object):
    """Listens for the board's UDP change notices and calls on_notice() in the main loop, so the driver reads
    the board at once instead of on its next poll. A notice carries nothing but "something changed": the
    driver still reads over the PIN-checked link. Notices from another address than the board's are ignored
    when the board's address is known (a name like watertank.local: any local sender)."""

    def __init__(self, port, kind, host_of, on_notice):
        self.port, self.kind = port, kind
        self.host_of, self.on_notice = host_of, on_notice
        self.on_hello = None            # called with the address of a board that says hello (firmware 5.29+)
        self.sock = None

    def start(self, glib):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.setblocking(False)
            s.bind(('0.0.0.0', self.port))
        except OSError:
            return False                # another process has the port: polling alone, as before 5.19
        self.sock = s
        glib.io_add_watch(s.fileno(), glib.IO_IN, self._readable)
        return True

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    def accept(self, data, addr):
        if data.strip() != ('vom-io ' + self.kind).encode('ascii'):
            return False
        host = self.host_of() or ''
        return not is_ip(host) or addr[0] == host

    def _readable(self, fd, cond):
        wanted = False
        while True:
            try:
                data, addr = self.sock.recvfrom(64)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
            if data.strip() == b'vom-io hello':
                if self.on_hello is not None:
                    self.on_hello(addr[0])
                continue
            wanted = self.accept(data, addr) or wanted
        if wanted:
            self.on_notice()
        return True
