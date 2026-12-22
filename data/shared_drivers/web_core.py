"""
The small HTTP and text helpers every part of the mods page uses: JSON out, forms in, multilog lines,
svstat, the request and response objects. No D-Bus and no GLib, so route modules can import this
without importing web_ui.py. Written out by hand because json/base64/urllib may be missing on Venus OS.
"""

import re
import time
try:
    import zlib                 # gzip for pages over a slow hotspot; without it they go uncompressed
except ImportError:
    zlib = None

BUS_ITEM = 'com.victronenergy.BusItem'
TAI64_OFFSET = 4611686018427387914          # 2**62 + 10, what tai64nlocal subtracts


# ------------------------------------------------------------ small helpers
# (written out here because json/base64/urllib may be missing on Venus OS)

def json_str(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == '\\':
            out.append('\\\\')
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\r':
            out.append('\\r')
        elif ch == '\t':
            out.append('\\t')
        elif o < 0x20 or o in (0x2028, 0x2029):
            out.append('\\u%04x' % o)
        else:
            out.append(ch)
    out.append('"')
    return ''.join(out)


def to_json(obj):
    if obj is None:
        return 'null'
    if obj is True:
        return 'true'
    if obj is False:
        return 'false'
    if isinstance(obj, int):
        return str(obj)
    if isinstance(obj, float):
        if obj != obj or obj in (float('inf'), float('-inf')):
            return 'null'
        return repr(obj)
    if isinstance(obj, str):
        return json_str(obj)
    if isinstance(obj, dict):
        return '{' + ','.join('%s:%s' % (json_str(str(k)), to_json(v)) for k, v in obj.items()) + '}'
    if isinstance(obj, (list, tuple)):
        return '[' + ','.join(to_json(v) for v in obj) + ']'
    return json_str(str(obj))


_B64 = dict((c, i) for i, c in enumerate(
    'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'))


def b64decode(text):
    text = text.strip().rstrip('=')
    bits, nbits, out = 0, 0, bytearray()
    for ch in text:
        if ch not in _B64:
            raise ValueError('bad base64')
        bits = bits << 6 | _B64[ch]
        nbits += 6
        if nbits >= 8:
            nbits -= 8
            out.append(bits >> nbits & 0xFF)
    return bytes(out)


def urldecode(text):
    text = text.replace('+', ' ')
    out = bytearray()
    i = 0
    raw = text.encode('utf-8')
    while i < len(raw):
        if raw[i:i + 1] == b'%' and re.match(rb'^[0-9A-Fa-f]{2}$', raw[i + 1:i + 3]):
            out.append(int(raw[i + 1:i + 3], 16))
            i += 3
        else:
            out.append(raw[i])
            i += 1
    return out.decode('utf-8', 'replace')


def parse_form(data):
    """application/x-www-form-urlencoded -> {key: value} (last one wins)."""
    if isinstance(data, bytes):
        data = data.decode('utf-8', 'replace')
    result = {}
    for part in data.split('&'):
        if not part:
            continue
        key, _, value = part.partition('=')
        result[urldecode(key)] = urldecode(value)
    return result


def tai64n_to_epoch(stamp):
    """'@4000000067...' (multilog) -> unix time."""
    return int(stamp[1:17], 16) - TAI64_OFFSET


def decode_log(raw, limit=80):
    """multilog 'current' text -> ['2026-10-29 12:00:01 message', ...] (last `limit`)."""
    lines = []
    for line in raw.splitlines()[-limit:]:
        if line.startswith('@') and len(line) > 25:
            try:
                t = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(tai64n_to_epoch(line[:25])))
                lines.append('%s %s' % (t, line[26:]))
                continue
            except ValueError:
                pass
        lines.append(line)
    return lines


SVSTAT_RE = re.compile(r'^(\S+): (up|down)(?: \(pid (\d+)\))? (\d+) seconds')


def parse_svstat(text):
    """{'/service/x': {'state': 'up', 'pid': 12, 'seconds': 5}} from svstat output."""
    result = {}
    for line in text.splitlines():
        m = SVSTAT_RE.match(line.strip())
        if m:
            result[m.group(1)] = {'state': m.group(2), 'pid': int(m.group(3)) if m.group(3) else None,
                                  'seconds': int(m.group(4))}
    return result


class Response(object):
    def __init__(self, status=200, body=b'', ctype='application/json', headers=None):
        self.status = status
        self.body = body if isinstance(body, bytes) else body.encode('utf-8')
        self.ctype = ctype
        self.headers = headers or {}


class Later(object):
    """An answer that comes later (a relayed request): start(done) begins the work, done(Response) answers.
    The connection waits (at most its 20 s timeout); the main loop does not."""

    def __init__(self, start):
        self.start = start


def jsonr(obj, status=200, headers=None):
    return Response(status, to_json(obj), 'application/json; charset=utf-8', headers)


class Request(object):
    def __init__(self, method, path, query, headers, body, peer):
        self.method, self.path, self.query, self.headers, self.body, self.peer = \
            method, path, query, headers, body, peer
        # a photo from the alarm camera is the raw JPEG, not a form
        image = headers.get('content-type', '').startswith('image/')
        self.form = parse_form(body) if method == 'POST' and not image else {}


# ------------------------------------------------------- HTTP answers

STATUS = {200: 'OK', 302: 'Found', 304: 'Not Modified', 400: 'Bad Request', 401: 'Unauthorized', 403: 'Forbidden',
          404: 'Not Found', 405: 'Method Not Allowed', 413: 'Payload Too Large',
          429: 'Too Many Requests', 500: 'Internal Server Error'}


def gzip_bytes(data, level=6):
    """gzip format (wbits 31); None when this Python has no zlib."""
    if zlib is None:
        return None
    c = zlib.compressobj(level, zlib.DEFLATED, 31)
    return c.compress(data) + c.flush()


GZIP_MIN = 4096          # smaller answers are not worth the Pi's time
GZIP_TYPES = ('text/', 'application/json', 'application/javascript')


def accepts_gzip(req):
    return 'gzip' in (req.headers.get('accept-encoding') or '').lower()


def maybe_gzip(req, resp):
    """Compress a larger text or JSON answer when the browser accepts gzip (pages shrink to about a fifth: a slow
    phone hotspot then loads them in a fraction of the time)."""
    if (resp.status != 200 or len(resp.body) < GZIP_MIN or 'Content-Encoding' in resp.headers
            or not resp.ctype.startswith(GZIP_TYPES) or not accepts_gzip(req) or zlib is None):
        return resp
    headers = dict(resp.headers, **{'Content-Encoding': 'gzip', 'Vary': 'Accept-Encoding'})
    return Response(resp.status, gzip_bytes(resp.body), resp.ctype, headers)


def build_response(resp):
    cache = [] if 'Cache-Control' in resp.headers else ['Cache-Control: no-store']
    head = ['HTTP/1.1 %d %s' % (resp.status, STATUS.get(resp.status, 'OK')),
            'Content-Type: ' + resp.ctype, 'Content-Length: %d' % len(resp.body)] + cache + [
            'X-Content-Type-Options: nosniff',
            'Content-Security-Policy: default-src \'self\'; style-src \'self\' \'unsafe-inline\'; '
            'script-src \'self\' \'unsafe-inline\'; img-src \'self\' data: blob: https://tile.openstreetmap.org; frame-ancestors \'none\'',
            'Connection: close']
    head += ['%s: %s' % kv for kv in resp.headers.items()]
    return ('\r\n'.join(head) + '\r\n\r\n').encode('latin-1') + resp.body
