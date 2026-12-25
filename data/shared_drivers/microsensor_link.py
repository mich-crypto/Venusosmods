"""
Micro sensors (firmware/microsensor in this repository): small ESP32-C3 nodes with one sensor each,
on the van Wi-Fi.
  presence  HLK-LD2410C radar: someone in the van, and the alarm trigger "presence"
  air       Sensirion SCD40: CO2, temperature, humidity

How they find Venus Mods:
  1. Not added yet, the node broadcasts a UDP "hello" to port 41900 every 10 s (every 60 s once added):
       {"microsensor":1,"id":"a1b2c3","type":"air","name":"Air quality","fw":"1.0.0","ip":"192.168.1.50","paired":false}
  2. web_ui.py listens (Listener below) and the mods page shows "New micro sensor found".
  3. Add: web_ui POSTs a random key to http://<node>/api/pair (token=..&port=8088). Then it writes the
     config section [microsensor_<id>] and starts the driver (microsensor.py).
  4. The driver polls http://<node>/api/status?pi=1&armed=0|1 every few seconds (header X-Token),
     publishes the values on D-Bus and sends the alarm state with every poll.
  5. The node pushes an intrusion or a CO2 level change at once to POST /api/microsensor (id, token, event)
     on the mods page. The driver forwards what it sees too.

Only pure helpers live here (tested in tests/test_microsensor.py), plus the UDP listener.
"""
import json
import os
import re
import socket
import time

HELLO_PORT = 41900
ID_RE = re.compile(r'^[0-9a-f]{6}$')
TYPES = ('presence', 'air')
TYPE_LABEL = {'presence': 'Presence sensor (radar)', 'air': 'Air quality sensor (CO₂)'}
SEEN_TTL_S = 120                 # a node not heard for this long drops out of the "found" list
CHIP_ESP32C3 = 5                 # byte 12 of an ESP32 app image: the chip it is built for
FW_REPO = 'mich-crypto/Venusosmods'
FW_BRANCH = 'master'
FW_BASE = 'https://raw.githubusercontent.com/%s/%s/firmware/microsensor/bin/' % (FW_REPO, FW_BRANCH)
FW_VERSION_URL = FW_BASE + 'VERSION'
FW_IMAGE_URL = FW_BASE + 'microsensor.bin'


def section_for(node_id):
    return 'microsensor_%s' % node_id


def id_of_section(section):
    """'microsensor_a1b2c3' -> 'a1b2c3', anything else -> None."""
    if not section.lower().startswith('microsensor_'):
        return None
    nid = section[len('microsensor_'):].lower()
    return nid if ID_RE.match(nid) else None


def valid_ip(text):
    parts = (text or '').split('.')
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 and str(int(p)) == p for p in parts)


def parse_hello(data, sender_ip=None):
    """One UDP datagram -> dict(id, type, name, fw, ip, paired) or None. The sender's address wins over
    the one inside (a node can report an old one right after its Wi-Fi changed)."""
    if not data or len(data) > 1024:
        return None
    try:
        d = json.loads(data.decode('utf-8') if isinstance(data, bytes) else data)
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(d, dict) or d.get('microsensor') != 1:
        return None
    nid = str(d.get('id') or '').lower()
    typ = str(d.get('type') or '')
    if not ID_RE.match(nid) or typ not in TYPES + ('unknown',):
        return None
    ip = sender_ip if valid_ip(sender_ip) else str(d.get('ip') or '')
    if not valid_ip(ip):
        return None
    name = str(d.get('name') or '')[:32].strip() or TYPE_LABEL.get(typ, 'Micro sensor')
    fw = str(d.get('fw') or '')[:16]
    return {'id': nid, 'type': typ, 'name': name, 'fw': fw, 'ip': ip, 'paired': bool(d.get('paired'))}


class Seen(object):
    """The nodes heard lately: id -> hello + 'time'."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self.nodes = {}

    def add(self, hello):
        if not hello:
            return False
        new = hello['id'] not in self.nodes
        self.nodes[hello['id']] = dict(hello, time=self.clock())
        return new

    def fresh(self):
        now = self.clock()
        return [dict(n, ago=int(now - n['time'])) for n in self.nodes.values() if now - n['time'] < SEEN_TTL_S]

    def get(self, nid):
        n = self.nodes.get(nid)
        return n if n and self.clock() - n['time'] < SEEN_TTL_S else None

    def new_ones(self, configured, ignored=()):
        """Heard, not added here, not ignored. A node that says it is paired but isn't in our config
        (another Pi, or our config was lost) is shown too: adding it needs its factory reset then."""
        return sorted([n for n in self.fresh() if n['id'] not in configured and n['id'] not in ignored],
                      key=lambda n: n['id'])


def new_token():
    return os.urandom(16).hex()


def check_image(data):
    """'' when data looks like a micro sensor firmware (ESP32-C3 app image), else why not."""
    if len(data) < 100000:
        return 'file too small'
    if data[0] != 0xE9:
        return 'not an ESP32 firmware file'
    if data[12] | (data[13] << 8) != CHIP_ESP32C3:
        return 'firmware for another chip (not the ESP32-C3 of the micro sensors)'
    return ''


def version_tuple(v):
    out = []
    for part in str(v or '').strip().split('.'):
        m = re.match(r'\d+', part)
        out.append(int(m.group(0)) if m else 0)
    return tuple(out)


def newer(latest, current):
    return bool(latest) and version_tuple(latest) > version_tuple(current)


# ------------------------------------------------------------------ following a firmware update

UPDATE_GIVE_UP_S = 300          # no result after 5 minutes: failed
UPDATE_SILENT_S = 150           # no answer for 2.5 minutes after it was installing: failed
UPDATE_TRIES = 3                # fwget sent at most 3 times (a stalled download is asked again)


def update_track(from_fw, now):
    """The state of one sensor's update, for update_step."""
    return {'from': from_fw, 'last': None, 'started': now, 'heard': now, 'tries': 1, 'quiet_said': False, 'result': None}


def update_step(tr, code, status, now):
    """One status poll of a sensor that is updating: (lines for the log, outcome).
    outcome: None = keep following, 'done', 'retry' (send fwget again), 'failed'.
    The sensor answers while it downloads (firmware 1.0.16+) and not while it restarts."""
    lines = []
    if code == 200 and isinstance(status, dict):
        tr['heard'] = now
        fw = status.get('fw')
        ota = status.get('ota') or {}
        st = ota.get('state') or 'idle'
        if fw and tr['from'] and fw != tr['from']:
            return ['now on firmware %s' % fw], 'done'
        if st != tr['last']:
            was, tr['last'] = tr['last'], st
            if st.startswith('installing') or st == 'downloading':
                lines.append(st)
            elif st == 'failed':
                err = ota.get('err') or 'unknown error'
                if tr['tries'] < UPDATE_TRIES:
                    tr['tries'] += 1
                    tr['last'] = None
                    return ['failed (%s), trying again' % err], 'retry'
                return ['failed: %s' % err], 'failed'
            elif st == 'idle' and was is not None and tr['quiet_said']:
                return ['restarted, but still on firmware %s (the new one did not start)' % fw], 'failed'
    else:
        if not tr['quiet_said'] and tr['last'] is not None and tr['last'] != 'idle':
            tr['quiet_said'] = True
            lines.append('restarting ...')
        if tr['quiet_said'] and now - tr['heard'] > UPDATE_SILENT_S:
            return ['no answer for %d minutes after the restart' % (UPDATE_SILENT_S // 60)], 'failed'
    if now - tr['started'] > UPDATE_GIVE_UP_S:
        return lines + ['no result after %d minutes' % (UPDATE_GIVE_UP_S // 60)], 'failed'
    return lines, None


# ------------------------------------------------------------------ what goes to D-Bus

STATE_OFF, STATE_ON = 2, 3                 # digitalinput /State "Off" / "On"
CO2_LEVELS = {'good': 0, 'warn': 1, 'bad': 2}


def air_values(status):
    """Node status -> (temperature, {extra D-Bus paths}) or None when the sensor has no reading."""
    a = (status or {}).get('air') or {}
    if not a.get('ok') or a.get('co2') is None:
        return None
    return a.get('t'), {'/Humidity': a.get('rh'), '/CO2': a.get('co2'),
                        '/Microsensor/Level': a.get('level'), '/Microsensor/Firmware': status.get('fw')}


def drop_unused(values, unused):
    """air_values() without the parts set to "not used" on the sensor (firmware 1.0.21): 'climate' -> no
    temperature and humidity, 'co2' -> no CO2 and level."""
    t, extra = values
    extra = dict(extra)
    if 'climate' in unused:
        t, extra['/Humidity'] = None, None
    if 'co2' in unused:
        extra['/CO2'], extra['/Microsensor/Level'] = None, None
    return t, extra


def co2_alarm_level(status, mode):
    """The CO2 input's /Alarm: mode 'off' -> 0, 'warning' -> 1 while red, 'alarm' -> 2 while red."""
    a = (status or {}).get('air') or {}
    if mode not in ('warning', 'alarm') or not a.get('ok') or a.get('level') != 'bad':
        return 0
    return 1 if mode == 'warning' else 2


def presence_values(status):
    """Node status -> dict of D-Bus values for the presence input, or None when the radar is silent."""
    r = (status or {}).get('radar') or {}
    al = (status or {}).get('alarm') or {}
    if not r.get('ok'):
        return None
    dist = r.get('mv_cm') if r.get('moving') else r.get('st_cm') if r.get('still') else None
    return {'/State': STATE_ON if r.get('present') else STATE_OFF,
            '/Microsensor/Distance': None if dist is None else round(dist / 100.0, 2),
            '/Microsensor/Armed': int(bool(al.get('armed'))),
            '/Microsensor/Intrusion': int(bool(al.get('intrusion'))),
            '/Microsensor/AlarmState': al.get('state'),
            '/Microsensor/Firmware': status.get('fw')}


def node_summary(status):
    """Short text for lists: '612 ppm · 21.4 °C · 48 %' or 'nobody · armed'."""
    if not status:
        return ''
    if status.get('type') == 'air':
        a = status.get('air') or {}
        if not a.get('ok'):
            return 'waiting for the sensor'
        return '%s ppm · %.1f °C · %s %%' % (a.get('co2'), a.get('t') or 0, a.get('rh'))
    if status.get('type') == 'presence':
        r, al = status.get('radar') or {}, status.get('alarm') or {}
        if not r.get('ok'):
            return 'radar not answering'
        who = 'someone there' if r.get('present') else 'nobody'
        st = {'disarmed': 'disarmed', 'exit_delay': 'arming', 'armed': 'armed', 'intrusion': 'INTRUSION'}.get(al.get('state'), '')
        return '%s · %s' % (who, st)
    return 'no sensor found'


# ------------------------------------------------------------------ state files (driver <-> web_ui)

def state_path(state_dir, nid):
    return os.path.join(state_dir, 'microsensor_%s.json' % nid)


def write_json(path, obj):
    tmp = path + '.tmp'
    try:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        with open(tmp, 'w') as f:
            json.dump(obj, f)
        os.replace(tmp, path)
    except OSError:
        pass


def read_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


ARM_FILE = 'microsensor_arm.json'          # web_ui writes {'armed': bool, 'alt': m|None}: sent along with every poll

# ------------------------------------------------------------------ 7-day history (the cards' charts)
HIST_STEP_S = 900                           # one point per 15 min
HIST_KEEP_S = 7 * 24 * 3600


def hist_path(state_dir, nid):
    return os.path.join(state_dir, 'microsensor_%s_hist.json' % nid)


def hist_sample(status):
    """The values one poll adds: air [co2, t, rh], presence [someone seen, intrusion]; None = nothing usable."""
    a = status.get('air')
    if a is not None:
        if not a.get('ok') or not isinstance(a.get('co2'), (int, float)):
            return None
        return [float(a['co2']), a.get('t'), a.get('rh')]
    r, al = status.get('radar'), status.get('alarm') or {}
    if r is not None:
        if not r.get('ok'):
            return None
        return [1.0 if r.get('present') else 0.0, 1.0 if al.get('intrusion') else 0.0]
    return None


def hist_add(points, now, sample, kind):
    """Add one poll to the 15-min points [[t, values..., n], ...] (air: averages; presence: max),
    drop points older than 7 days. Returns the list (changed in place)."""
    if sample is None:
        return points
    t = int(now // HIST_STEP_S * HIST_STEP_S)
    if points and points[-1][0] == t:
        p = points[-1]
        n = p[-1]
        for i, v in enumerate(sample):
            if v is None:
                continue
            old = p[1 + i]
            if kind == 'air':
                p[1 + i] = v if old is None else round((old * n + v) / (n + 1), 1)
            else:
                p[1 + i] = max(old or 0.0, v)
        p[-1] = n + 1
    else:
        points.append([t] + [None if v is None else round(float(v), 1) for v in sample] + [1])
    cut = now - HIST_KEEP_S
    while points and points[0][0] < cut:
        points.pop(0)
    return points


ACT_KEEP_S = 7 * 24 * 3600
ACT_MAX = 1000                              # events kept at most (a busy week stays well below)


def clock_arg(now):
    """'&t=<Unix s>' for the status poll: the sensor has no clock of its own. Nothing while the Pi's own clock is
    not set yet (before GPS or the internet set it, it starts in 1970 or at the image's build date)."""
    return '&t=%d' % int(now) if now >= CLOCK_MIN else ''


CLOCK_MIN = 1735689600   # 2025-01-01: a clock before that is not set


def activity_path(state_dir, nid):
    return os.path.join(state_dir, 'microsensor_%s_activity.json' % nid)


def activity_add(events, state, now, sample):
    """The presence log: [[t, 'seen' | 'empty' | 'intrusion'], ...], one event per change.
    state = {'present': bool, 'intrusion': bool} from the poll before (changed in place);
    sample = hist_sample() of a presence node. Returns True when an event was added."""
    if sample is None:
        return False
    present, intrusion = bool(sample[0]), bool(sample[1])
    t = int(now)
    added = False
    if present != state.get('present', False):
        events.append([t, 'seen' if present else 'empty'])
        added = True
    if intrusion and not state.get('intrusion', False):
        events.append([t, 'intrusion'])
        added = True
    state['present'], state['intrusion'] = present, intrusion
    cut = now - ACT_KEEP_S
    while events and (events[0][0] < cut or len(events) > ACT_MAX):
        events.pop(0)
    return added


# ------------------------------------------------------------------ requests that keep the answer on errors

def request_argv(url, method='GET', data=None, token=None, timeout=5):
    """curl (body + status code on the last line), else busybox wget (body only; exit code on errors)."""
    hdr = 'X-Token: ' + (token or '')
    c = 'curl -sS -m %d -H "$3" -w "\\n%%{http_code}"' % timeout
    w = 'wget -q -T %d -O - --header "$3"' % timeout
    if method == 'POST':
        c += ' -H "Content-Type: application/x-www-form-urlencoded" --data-binary "$2"'
        w += ' --header "Content-Type: application/x-www-form-urlencoded" --post-data "$2"'
    script = 'if command -v curl >/dev/null 2>&1; then %s "$1"; else %s "$1" && printf "\\n200"; fi' % (c, w)
    return ['sh', '-c', script, 'ms', url, data or '', hdr]


def parse_answer(rc, out):
    """(http code or 0, text) from request_argv's output."""
    text = (out or b'').decode('utf-8', 'replace') if isinstance(out, bytes) else (out or '')
    if rc is None:
        return 0, 'no answer (is the sensor on the Wi-Fi?)'
    body, _, code = text.rstrip('\n').rpartition('\n')
    if code.strip().isdigit():
        return int(code), body
    return 0, text.strip().splitlines()[-1] if text.strip() else 'request failed'


def form(values):
    safe = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~'
    q = lambda s: ''.join(ch if ch in safe else ''.join('%%%02X' % b for b in ch.encode('utf-8')) for ch in str(s))
    return '&'.join('%s=%s' % (q(k), q(v)) for k, v in values.items())


# ------------------------------------------------------------------ UDP listener (web_ui)

class Listener(object):
    """Hears the hellos on UDP 41900 from the GLib main loop; on_hello(dict) for each valid one."""

    def __init__(self, on_hello, port=HELLO_PORT):
        self.on_hello = on_hello
        self.port = port
        self.sock = None

    def start(self, glib):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.bind(('', self.port))
            s.setblocking(False)
        except OSError as e:
            return 'UDP port %d: %s' % (self.port, e)
        self.sock = s
        glib.io_add_watch(s.fileno(), glib.IO_IN, self._readable)
        return None

    def _readable(self, fd, cond):
        for _ in range(20):
            try:
                data, addr = self.sock.recvfrom(1500)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
            hello = parse_hello(data, addr[0] if addr else None)
            if hello:
                try:
                    self.on_hello(hello)
                except Exception:                    # never stop listening
                    pass
        return True
