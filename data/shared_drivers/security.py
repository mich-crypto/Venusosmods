#!/usr/bin/env python3
"""
The van's alarm: modes, triggers and the alarm itself (pure logic, no D-Bus), plus the iPhone search.

Modes
  off   no alarm
  on    armed
  auto  armed while the owner's iPhone is away: not seen on the van Wi-Fi for `phone_away_min` minutes

Where the iPhone is comes from three places; any one of them seeing it means "in the van":
  Bluetooth  the I/O extension recognises the paired iPhone (works while it sleeps)
  Wi-Fi      an ARP search for its Wi-Fi address every minute
  Shortcuts  the iPhone calls /api/presence?token=..&event=arrive|leave when it joins or leaves the van Wi-Fi
             (an automation in the Shortcuts app). "arrive" counts as "in the van" for `webhook_hold_h` hours
             or until "leave"; this covers a sleeping or switched-off iPhone in the van.

Triggers while armed (each can be switched off in [security])
  movement  the dashboard phone's front camera sees movement (camera_store / CameraWatch)
  engine    the Orion XS starts charging from the alternator: the engine was started
  geofence  the van moved: further than the geofence distance from where it was when the alarm was armed

The alarm runs until it is disarmed (the mods page, the dashboard, or "disarm" to the Telegram bot):
every `interval_s` seconds a photo is asked from the dashboard phone and the position goes to Telegram.

The iPhone search runs as its own process (python3 security.py scan <MAC>) so the page never waits on it:
an ARP request to every address of the Pi's network; iPhones answer ARP even with the screen off.
"""

import json
import os
import re
import socket
import struct
import sys
import time

MODES = ('off', 'on', 'auto')
TRIGGERS = ('movement', 'engine', 'geofence', 'presence')
REASON_TEXT = {'movement': 'movement (camera)', 'engine': 'Orion XS (engine started)', 'geofence': 'movement (geofence)',
               'presence': 'someone in the van (presence sensor)', 'test': 'test'}
DEFAULT_CODE = '123456'
MAC_RE = re.compile(r'^([0-9a-f]{2}:){5}[0-9a-f]{2}$')


def norm_mac(text):
    """'AA-BB-cc:dd:ee:ff' -> 'aa:bb:cc:dd:ee:ff', or '' when it is not a MAC address."""
    t = (text or '').strip().lower().replace('-', ':')
    return t if MAC_RE.match(t) else ''


class Security(object):
    PHONE_LOG = 20                         # comings and goings kept

    def __init__(self, state_file, cfg=None, clock=time.time):
        self.state_file = state_file
        self.clock = clock
        self.mode = 'off'
        self.alarm = None                  # {'since', 'reason'} while the alarm runs
        self.phone_seen = None             # when the iPhone was last on the Wi-Fi
        self.phone_scanned = None          # when the last search finished
        self.phone_ip = None
        self.phone_present = None          # the result of the last search
        self.phone_ble = False             # the I/O extension knows the iPhone over Bluetooth (firmware 5.4)
        self.phone_how = None              # 'bluetooth' / 'wifi': what found it last
        self.last_report = 0               # last photo request / position report of a running alarm
        self.tg_offset = 0                 # Telegram updates already read
        self.live_message = None           # the Telegram live location of the running alarm
        self.arm_pos = None                # where the van was when the alarm was armed (the geofence trigger)
        self.hook_until = None             # a Shortcuts "arrive": the iPhone counts as in the van until then
        self.hook_last = None              # the last Shortcuts call: {'event', 'time'}
        self.phone_log = []                # the iPhone came or left: [[time, 'here' | 'away'], ...], oldest first
        self.configure(cfg or {})
        try:
            with open(state_file) as f:
                st = json.load(f)
            self.mode = st.get('mode') if st.get('mode') in MODES else 'off'
            self.alarm = st.get('alarm') if isinstance(st.get('alarm'), dict) else None
            self.tg_offset = int(st.get('tg_offset') or 0)
            self.live_message = st.get('live_message')
            self.arm_pos = st.get('arm_pos') if isinstance(st.get('arm_pos'), list) else None
            self.hook_until = st.get('hook_until') if isinstance(st.get('hook_until'), (int, float)) else None
            self.hook_last = st.get('hook_last') if isinstance(st.get('hook_last'), dict) else None
            log = st.get('phone_log') if isinstance(st.get('phone_log'), list) else []
            self.phone_log = [x for x in log if isinstance(x, list) and len(x) == 2 and x[1] in ('here', 'away')][-self.PHONE_LOG:]
        except (OSError, ValueError, TypeError):
            pass

    def configure(self, cfg):
        yes = lambda k, d: str(cfg.get(k, d)).strip().lower() in ('1', 'yes', 'true', 'on')
        num = lambda k, d, lo, hi: max(lo, min(hi, int(cfg.get(k, d) or d))) if str(cfg.get(k, d) or d).strip().isdigit() else d
        self.phone_mac = norm_mac(cfg.get('phone_mac', ''))
        self.away_s = num('phone_away_min', 10, 2, 120) * 60
        self.interval_s = num('interval_s', 30, 15, 600)
        self.triggers = {t: yes('trigger_' + t, 'yes') for t in TRIGGERS}
        self.code = str(cfg.get('disarm_code') or DEFAULT_CODE).strip()
        self.fence_m = num('fence_m', 200, 20, 100000)  # the geofence: how far the van may move while armed
        self.hook_token = str(cfg.get('webhook_token') or '').strip()
        self.track_token = str(cfg.get('track_token') or '').strip()     # the iPhone's position (OwnTracks)
        self.hook_hold_s = num('webhook_hold_h', 12, 0, 48) * 3600

    def code_ok(self, given):
        """The disarm code (dashboard and mods page; Telegram needs none: only the owner's chat counts)."""
        given = str(given or '').strip()
        ok = len(given) == len(self.code)
        for a, b in zip(given.ljust(len(self.code)), self.code):
            ok = ok and a == b            # no early exit on the first wrong digit
        return ok

    def save(self):
        os.makedirs(os.path.dirname(self.state_file) or '.', exist_ok=True)
        tmp = self.state_file + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'mode': self.mode, 'alarm': self.alarm, 'tg_offset': self.tg_offset,
                       'live_message': self.live_message, 'arm_pos': self.arm_pos,
                       'hook_until': self.hook_until, 'hook_last': self.hook_last,
                       'phone_log': self.phone_log}, f)
        os.replace(tmp, self.state_file)

    # ---------------------------------------------------------- armed or not
    def set_mode(self, mode):
        if mode not in MODES:
            raise ValueError('mode must be off, on or auto')
        self.mode = mode
        if mode == 'off':
            self.alarm = None
            self.live_message = None
            self.arm_pos = None
        self.save()

    def phone_held(self):
        """A Shortcuts "arrive" still counts: the iPhone is in the van whatever the searches say."""
        return bool(self.hook_token and self.hook_until and self.clock() < self.hook_until)

    def phone_away(self):
        """True: the iPhone has not been seen for phone_away_min; None: unknown (no MAC, no search yet)."""
        if not self.phone_set():
            return None
        if self.phone_held():
            return False
        if self.phone_scanned is None:
            return None
        seen = max(self.phone_seen or 0, (self.hook_until or 0) if self.hook_token else 0)  # a hold that ran out
        return self.clock() - seen >= self.away_s

    def phone_set(self):
        """Is there a way to find the iPhone: Bluetooth (paired with the I/O extension), its Wi-Fi address or Shortcuts?"""
        return bool(self.phone_ble or self.phone_mac or self.hook_token)

    def webhook(self, event):
        """The iPhone's Shortcuts automation: 'arrive' (joined the van Wi-Fi) or 'leave' (left it).
        'arrive' holds "in the van" for webhook_hold_h (0 = only this moment) or until 'leave';
        'leave' ends the hold: the away time counts from now. Returns 'back' when it stopped an auto alarm."""
        if event not in ('arrive', 'leave'):
            raise ValueError('event must be arrive or leave')
        now = self.clock()
        self.hook_last = {'event': event, 'time': int(now)}
        if event == 'arrive':
            self.hook_until = now + self.hook_hold_s if self.hook_hold_s else None
            back = self.scanned(True, how='shortcut')
        else:
            self.hook_until = None
            self.phone_seen = max(self.phone_seen or 0, now)
            self.phone_present = False
            if self.phone_scanned is None:
                self.phone_scanned = now
            back = None
        self.save()
        return back

    def phone_track(self):
        """Note when the iPhone came or left. Seen = here; away only after phone_away_min, with the time it was last
        seen. In between, or after a restart before the first search finds it, nothing is noted. True: a new entry."""
        if not self.phone_set():
            return False
        away = self.phone_away()
        what = 'away' if away else 'here' if self.phone_held() or (away is False and self.phone_present) else None
        if what is None or (self.phone_log and self.phone_log[-1][1] == what):
            return False
        t = (self.phone_seen or self.clock()) if what == 'away' else self.clock()
        self.phone_log = (self.phone_log + [[int(t), what]])[-self.PHONE_LOG:]
        self.save()
        return True

    def armed(self):
        if self.mode == 'on':
            return True
        if self.mode == 'auto':
            return self.phone_away() is True
        return False

    def scanned(self, present, ip=None, how=None):
        """A search finished (Bluetooth and / or Wi-Fi)."""
        now = self.clock()
        if present:
            self.phone_how = how
        first = self.phone_scanned is None
        self.phone_scanned = now
        self.phone_present = bool(present)
        if first and not present:
            self.phone_seen = now           # after a restart the away time counts from the first search
        if present:
            self.phone_seen = now
            self.phone_ip = ip or self.phone_ip
            if self.mode == 'auto' and self.alarm:
                self.alarm = None           # the owner is back: auto mode stops a running alarm
                self.live_message = None
                self.save()
                return 'back'
        return None

    def moved(self, gps, limit_m=None):
        """The geofence trigger: True when the van is further than fence_m from where it was when the alarm was armed.
        The spot is taken at the first GPS position while armed and forgotten when the alarm is not armed."""
        if not self.armed():
            if self.arm_pos is not None and not self.alarm:
                self.arm_pos = None
                self.save()
            return False
        if not gps or gps.get('lat') is None or gps.get('lon') is None:
            return False
        if self.arm_pos is None:
            self.arm_pos = [round(gps['lat'], 6), round(gps['lon'], 6)]
            self.save()
            return False
        from notifier import distance_m
        return distance_m(self.arm_pos[0], self.arm_pos[1], gps['lat'], gps['lon']) > (limit_m or self.fence_m)

    # ---------------------------------------------------------- the alarm
    def trigger(self, reason):
        """A trigger happened. True when it starts the alarm (armed, trigger switched on, not running yet)."""
        if self.alarm or not self.armed():
            return False
        if reason in self.triggers and not self.triggers[reason]:
            return False
        self.alarm = {'since': int(self.clock()), 'reason': reason}
        self.last_report = 0
        self.live_message = None
        self.save()
        return True

    def start(self, reason='test'):
        """Start the alarm whatever the mode (the test button). Runs until disarmed."""
        if self.alarm:
            return False
        self.alarm = {'since': int(self.clock()), 'reason': reason}
        self.last_report = 0
        self.live_message = None
        self.save()
        return True

    def disarm(self):
        """Stop a running alarm and switch off (in auto mode it would arm again at once while the phone is away)."""
        running = self.alarm is not None
        self.set_mode('off')
        return running

    def report_due(self):
        """A running alarm: time for the next photo and position?"""
        if not self.alarm or self.clock() - self.last_report < self.interval_s:
            return False
        self.last_report = self.clock()
        return True

    def view(self):
        away = self.phone_away()
        return {'mode': self.mode, 'armed': self.armed(), 'alarm': self.alarm,
                'reason_text': REASON_TEXT.get((self.alarm or {}).get('reason'), (self.alarm or {}).get('reason')),
                'phone_mac': self.phone_mac, 'phone_ble': self.phone_ble, 'phone_how': self.phone_how,
                'phone_set': self.phone_set(), 'phone_away': away, 'phone_ip': self.phone_ip,
                'phone_here': True if self.phone_held() else self.phone_present,
                'webhook': bool(self.hook_token), 'webhook_hold_h': self.hook_hold_s // 3600,
                'webhook_until_in': int(self.hook_until - self.clock()) if self.phone_held() else None,
                'webhook_last': None if not self.hook_last else {'event': self.hook_last.get('event'),
                                                                 'ago': int(self.clock() - (self.hook_last.get('time') or 0))},
                'phone_log': self.phone_log[::-1],
                'phone_seen_ago': None if not self.phone_seen else int(self.clock() - self.phone_seen),
                'away_min': self.away_s // 60, 'fence_m': self.fence_m, 'code_default': self.code == DEFAULT_CODE,
                'arm_pos': None if not self.arm_pos else {'lat': self.arm_pos[0], 'lon': self.arm_pos[1]}, 'interval_s': self.interval_s, 'triggers': self.triggers}


    def status_text(self):
        """One line for Telegram's "status"."""
        t = time.strftime('%H:%M', time.localtime(self.alarm['since'])) if self.alarm else ''
        if self.alarm:
            head = '🚨 ALARM since %s: %s.' % (t, REASON_TEXT.get(self.alarm['reason'], self.alarm['reason']))
        elif self.armed():
            head = '🔒 Armed%s.' % (' (auto: iPhone away)' if self.mode == 'auto' else '')
        elif self.mode == 'auto':
            head = '🔓 Auto: not armed, %s.' % (
                'iPhone not set up' if not self.phone_set() else 'iPhone not searched yet' if self.phone_scanned is None
                else 'your iPhone is in the van' if self.phone_present or self.phone_held()
                else 'your iPhone left the Wi-Fi, arms after %d min away' % (self.away_s // 60))
        else:
            head = '🔓 Alarm off.'
        return head + ' Commands: arm, auto, disarm, status, code.'


# ---------------------------------------------------------------- the iPhone over Bluetooth (I/O extension 5.4+)
PHONE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'state', 'phone_ble.json')


def write_phone(phone, path=None, now=None):
    """The board's "phone" object (io / status / info) -> state/phone_ble.json, which the alarm reads (atomic).
    Written by the I/O board driver and the water driver, whichever talks to the board."""
    if not isinstance(phone, dict):
        return
    path = path or PHONE_FILE
    st = {'time': int(now if now is not None else time.time()), 'paired': bool(phone.get('paired')),
          'pairing': bool(phone.get('pairing')), 'seen': phone.get('seen'), 'rssi': phone.get('rssi'),
          'msg': phone.get('msg')}
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + '.tmp', 'w') as f:
            json.dump(st, f)
        os.replace(path + '.tmp', path)
    except OSError:
        pass


# ---------------------------------------------------------------- the iPhone's position (the OwnTracks app)
def parse_position(d, now):
    """An OwnTracks message (or lat / lon from a Shortcut) -> {'lat', 'lon', 'time', 'acc', 'batt'}; None when it is
    another kind of message; ValueError when it is a position with wrong numbers."""
    if not isinstance(d, dict) or d.get('_type', 'location') != 'location':
        return None

    def num(key, lo, hi):
        try:
            v = float(d.get(key))
        except (TypeError, ValueError):
            return None
        return v if lo <= v <= hi else None            # nan is in no range
    lat, lon = num('lat', -90, 90), num('lon', -180, 180)
    if lat is None or lon is None:
        raise ValueError('lat and lon are needed')
    t, acc, batt = num('tst', 1, 1e11), num('acc', 0, 1e6), num('batt', 0, 100)
    return {'lat': round(lat, 6), 'lon': round(lon, 6), 'time': int(min(t or now, now)),
            'acc': None if acc is None else int(acc), 'batt': None if batt is None else int(batt)}


class PhonePosition(object):
    """The last known position only, no trail. In its own file: not part of the settings backup."""

    def __init__(self, path):
        self.path = path
        self.pos = None
        try:
            with open(path) as f:
                p = json.load(f)
            self.pos = dict(parse_position(p, time.time()), time=int(p['time']))
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def put(self, pos, now):
        """True when it is news: posts that waited on the iPhone without internet can arrive late."""
        if self.pos and pos['time'] < self.pos['time'] <= now + 60:      # later than now: the Pi's clock was wrong then
            return False
        self.pos = pos
        os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
        with open(self.path + '.tmp', 'w') as f:
            json.dump(pos, f)
        os.replace(self.path + '.tmp', self.path)
        return True

    def clear(self):
        self.pos = None
        try:
            os.remove(self.path)
        except OSError:
            pass


ARMED_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'state', 'van_armed')


def write_armed(armed, path=None):
    """Whether the van alarm is armed -> state/van_armed ('1' or '0', atomic). Written by web_ui.py; the I/O board
    driver reads it: its "Van moving" (tilt sensor) only counts while the alarm is armed."""
    path = path or ARMED_FILE
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + '.tmp', 'w') as f:
            f.write('1' if armed else '0')
        os.replace(path + '.tmp', path)
        return True
    except OSError:
        return False


def read_armed(path=None):
    """True while the van alarm is armed; False when not, or when nothing was written yet."""
    try:
        with open(path or ARMED_FILE) as f:
            return f.read().strip() == '1'
    except OSError:
        return False


# ---------------------------------------------------------------- the engine trigger
def engine_started(previous, units):
    """Orion XS readings -> (states to keep, True when one started charging: the engine runs).
    The same rule as the notifier's "charging switched on"; the first reading is never a start."""
    from notifier import ORION_ACTIVE, ORION_OFF
    now, started = {}, False
    for u in units or []:
        name = u.get('name') or 'Orion'
        state, mode = u.get('state'), u.get('mode')
        now[name] = (state, mode)
        old = (previous or {}).get(name)
        if old is None:
            continue
        was_off = old[1] == 4 or old[0] in ORION_OFF
        if was_off and mode != 4 and state in ORION_ACTIVE:
            started = True
    return now, started


# ---------------------------------------------------------------- Telegram commands
COMMANDS = {'disarm': 'disarm', '/disarm': 'disarm', 'off': 'disarm', 'stop': 'disarm',
            'arm': 'arm', '/arm': 'arm', 'auto': 'auto', '/auto': 'auto', 'status': 'status', '/status': 'status',
            'code': 'code', '/code': 'code'}


def telegram_commands(updates, chat_id, newer_than=0):
    """getUpdates result -> (next offset, [command]) for messages from the owner's chat only.
    Messages older than newer_than (a Unix time) are skipped: no old "disarm" acts after a restart."""
    offset, out = None, []
    for u in updates if isinstance(updates, list) else []:
        if isinstance(u.get('update_id'), int):
            offset = max(offset or 0, u['update_id'] + 1)
        msg = u.get('message') or {}
        if str((msg.get('chat') or {}).get('id')) != str(chat_id):
            continue                         # somebody else writing to the bot: ignored
        if (msg.get('date') or 0) < newer_than:
            continue
        word = (msg.get('text') or '').strip().lower().split('@')[0]
        if word in COMMANDS:
            out.append(COMMANDS[word])
    return offset, out


# ---------------------------------------------------------------- the iPhone search (ARP)
def _routes(text):
    """/proc/net/route -> [(interface, network, netmask)] of the directly connected networks (no gateway)."""
    out = []
    for line in text.splitlines()[1:]:
        f = line.split()
        if len(f) < 8 or f[0] == 'lo' or f[1] == '00000000' or f[2] != '00000000':
            continue
        le = lambda h: socket.inet_ntoa(struct.pack('<I', int(h, 16)))
        out.append((f[0], le(f[1]), le(f[7])))
    return out


def default_interface():
    """(interface, own IP, netmask, own MAC bytes) of the Pi's local network: the one the internet goes through,
    else the first one. Read from /proc and /sys (no ioctl)."""
    with open('/proc/net/route') as f:
        routes = _routes(f.read())
    try:
        with open('/proc/net/route') as f:
            default = [l.split()[0] for l in f.read().splitlines()[1:] if l.split()[1:2] == ['00000000']]
    except OSError:
        default = []
    routes.sort(key=lambda r: (r[0] not in default, not r[0].startswith(('wlan', 'eth'))))
    for iface, net, mask in routes:
        first = socket.inet_ntoa(struct.pack('!I', struct.unpack('!I', socket.inet_aton(net))[0] + 1))
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect((first, 9))                          # no packet is sent: only picks the source address
            own = s.getsockname()[0]
        except OSError:
            continue
        finally:
            s.close()
        try:
            with open('/sys/class/net/%s/address' % iface) as f:
                mac = bytes(int(x, 16) for x in f.read().strip().split(':'))
        except (OSError, ValueError):
            continue
        if len(mac) == 6:
            return iface, own, mask, mac
    return None


def arp_request(src_mac, src_ip, dst_ip):
    """An Ethernet broadcast frame: who has dst_ip?"""
    eth = b'\xff' * 6 + src_mac + b'\x08\x06'
    arp = struct.pack('!HHBBH6s4s6s4s', 1, 0x0800, 6, 4, 1, src_mac, socket.inet_aton(src_ip), b'\0' * 6, socket.inet_aton(dst_ip))
    return eth + arp


def parse_arp_reply(frame):
    """(sender MAC 'aa:bb:..', sender IP) of an ARP reply frame, or None."""
    if len(frame) < 42 or frame[12:14] != b'\x08\x06':
        return None
    op = struct.unpack('!H', frame[20:22])[0]
    if op != 2:
        return None
    mac = ':'.join('%02x' % b for b in frame[22:28])
    return mac, socket.inet_ntoa(frame[28:32])


def hosts(ip, mask):
    """The addresses to ask: the Pi's subnet, at most a /24 around the Pi (a big network is not swept)."""
    ipn, maskn = struct.unpack('!I', socket.inet_aton(ip))[0], struct.unpack('!I', socket.inet_aton(mask))[0]
    if bin(maskn).count('1') < 24:
        maskn = 0xFFFFFF00
    net = ipn & maskn
    return [socket.inet_ntoa(struct.pack('!I', net + i)) for i in range(1, (~maskn & 0xFFFFFFFF)) if net + i != ipn]


def scan(target_mac, wait_s=3.0, tries=2):
    """{'present', 'ip', 'seen'}: is target_mac on the Pi's network? (root: a raw socket)"""
    info = default_interface()
    if not info:
        return {'present': False, 'ip': None, 'seen': 0, 'error': 'no network'}
    iface, ip, mask, mac = info
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0806))
    s.bind((iface, 0))
    s.settimeout(0.2)
    seen = {}
    for _ in range(tries):
        for h in hosts(ip, mask):
            try:
                s.send(arp_request(mac, ip, h))
            except OSError:
                pass
        end = time.time() + wait_s
        while time.time() < end:
            try:
                r = parse_arp_reply(s.recv(128))
            except socket.timeout:
                continue
            if r:
                seen[r[0]] = r[1]
        if target_mac in seen:
            break
    s.close()
    return {'present': target_mac in seen, 'ip': seen.get(target_mac), 'seen': len(seen)}


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'scan':
        try:
            print(json.dumps(scan(norm_mac(sys.argv[2]))))
        except (OSError, PermissionError) as e:
            print(json.dumps({'present': False, 'ip': None, 'seen': 0, 'error': str(e)}))
    else:
        sys.exit('usage: security.py scan <MAC of the phone>')
