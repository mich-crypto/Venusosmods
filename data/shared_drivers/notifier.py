"""
The camper's Telegram notifications: any alarm, frost (and an optional low battery, off by default). (The geofence and the
Orion XS / engine start are part of the alarm: security.py.)

Pure Python without D-Bus or network. The page's server reads the Victron devices into a
snapshot every few seconds and hands it to `Notifier.check`; the messages go out through the
`send(key, text, cooldown)` function it was given (the Starlink hub's Telegram queue).

snapshot = {
    'batteries': [{'name': 'JK BMS', 'soc': 63.0}],
    'alarms':    [{'device': 'JK BMS', 'path': '/Alarms/LowVoltage', 'value': 1}],
    'gps':       {'lat': 52.1, 'lon': 5.2} or None,
    'dcdc':      [{'name': 'Orion XS', 'state': 3, 'mode': 1, 'volts': 13.8, 'amps': 20.0}],
    'outdoor':   12.5 or None,                       # a temperature sensor set to "outdoor"
    'forecast':  {'now': 1.0, 'min': -3.0, 'at': '2026-10-31T04:00'} or None,   # at the camper's position
}
"""

import math
import re
import time

try:
    import json
except ImportError:         # not verified on every Venus OS image: then there is no forecast
    json = None

REPEAT_ALARM_S = 3 * 3600           # a battery that stays at "alarm" is repeated this often
REPEAT_WARN_S = 12 * 3600
FROST_REPEAT_S = 24 * 3600          # frost / cold messages: at most one a day (also across restarts)
COLD_HOURS = 2                      # below freezing this long: a warning
FREEZE_C = 0.0
CONFIRM = 2                         # a reading must hold for this many looks (a few seconds each)
ALARM_QUIET_S = 600                 # "back to normal" only after the alarm stayed away this long (no flapping)
ALARM_REPEAT_S = 1800               # the same alarm again within this time stays quiet (also across restarts)

# what the Orion XS reports in /State (the VE.Direct charger states): security.py's engine trigger uses them
ORION_STATES = {0: 'off', 1: 'low power', 2: 'fault', 3: 'bulk', 4: 'absorption', 5: 'float', 6: 'storage',
                7: 'equalize', 11: 'power supply', 245: 'starting up', 252: 'external control'}
ORION_ACTIVE = (3, 4, 5, 6, 7, 11, 252)
ORION_OFF = (0, 1, None)


# Every kind of Telegram message, by where it comes from: (group, id, label, key prefixes). The page shows one tick
# per kind; a kind that is ticked off ([telegram] mute = id,id,...) is never sent. Kinds with their own setting
# (field) use that setting instead of the mute list.
TG_KINDS = [
    ('Alarm', 'alarm', 'Intrusion alarm (photos, position)', ('security-alarm', 'security-note'), None),
    ('Alarm', 'arm', 'Armed / disarmed by the iPhone', ('security-auto', 'security-back'), None),
    ('Alarm', 'alarmcmd', 'Alarm switched off, answers to commands', ('security-mode', 'security-cmd'), None),
    ('Alarm', 'codes', 'Wrong alarm codes', ('security-code',), None),
    ('Victron devices', 'victron', 'Alarms and warnings of any Victron device', ('alarm-',), 'alert_alarms'),
    ('Victron devices', 'battery', 'Battery low (extra warning)', ('battery-',), 'alert_battery'),
    ('Weather', 'freeze', 'Frost forecast', ('freeze-',), 'alert_freeze'),
    ('Weather', 'cold', 'Below 0 °C for 2 hours', ('cold-',), 'alert_cold'),
    ('Gas sensor (Mopeka)', 'mopeka-battery', 'Battery low', ('mopeka-battery',), 'alert_sensor'),
    ('Gas sensor (Mopeka)', 'mopeka-silent', 'Not heard (silent)', ('health:dev:mopeka', 'health:dev:gas'), None),
    ('Fridge', 'fridge-silent', 'Not heard (silent)', ('health:dev:fridge',), None),
    ('I/O extension', 'ioext-silent', 'Not heard (silent)', ('health:dev:ioext', 'health:dev:esp32', 'health:dev:water'), None),
    ('Micro sensors', 'co2', 'CO₂ high', ('co2-',), None),
    ('Micro sensors', 'micro-silent', 'Not heard (silent)', ('health:dev:micro',), None),
    ('Wi-Fi', 'wifi-weak', 'A device has weak Wi-Fi', ('health:rssi:',), None),
    ('Raspberry Pi', 'driver', 'A driver is down or keeps restarting', ('health:svc:', 'health:rst:'), None),
    ('Raspberry Pi', 'pi', 'SD card full, memory, too hot', ('health:disk', 'health:mem', 'health:temp'), None),
    ('Raspberry Pi', 'other-silent', 'Another device not heard', ('health:dev:',), None),
    ('Starlink', 'offline', 'Offline and back', ('offline', 'online'), 'alert_offline'),
    ('Starlink', 'drop', 'Packet loss', ('drop',), 'alert_drop'),
    ('Starlink', 'hardware', 'Hardware alerts', ('hw-',), 'alert_hardware'),
    ('Starlink', 'wan', 'Public IP changed', ('wan',), 'alert_wan'),
    ('Starlink', 'test', 'Speed test failed', ('test',), 'alert_test'),
]


def tg_kind(key):
    """The kind id of a message key ('health:rssi:Kitchen' -> 'wifi-weak'), or None. The first match wins, so the
    specific kinds come before the catch-all ones."""
    key = str(key or '')
    if key.startswith('health-ok:'):
        key = 'health:' + key[len('health-ok:'):]       # "back to normal" follows its problem
    for _g, kid, _l, prefixes, _f in TG_KINDS:
        if any(key == p or key.startswith(p) for p in prefixes):
            return kid
    return None


def muted(key, mute):
    """True when the message key belongs to a kind in the mute list (a set of ids)."""
    k = tg_kind(key)
    return k is not None and k in mute


def parse_mute(text):
    ids = set(k for _g, k, _l, _p, _f in TG_KINDS)
    return set(x.strip() for x in str(text or '').split(',') if x.strip() in ids)


def _bool(v, default):
    if v is None or v == '':
        return default
    return str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _num(v, default, lo=None, hi=None):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if lo is not None:
        x = max(lo, x)
    if hi is not None:
        x = min(hi, x)
    return x


def parse_forecast(text):
    """Open-Meteo answer (current + the next 24 hours) -> {'now': C, 'min': C, 'at': local time of the minimum}."""
    if json is None:
        return None
    try:
        d = json.loads(text)
        times, temps = d['hourly']['time'], d['hourly']['temperature_2m']
        rows = [(t, x) for t, x in zip(times, temps) if isinstance(x, (int, float))]
        now = (d.get('current') or {}).get('temperature_2m')
        if not rows:
            return None
        low = min(rows, key=lambda r: r[1])
        return {'now': now if isinstance(now, (int, float)) else rows[0][1], 'min': low[1], 'at': low[0]}
    except (ValueError, KeyError, TypeError):
        return None


def parse_weather(text):
    """Open-Meteo answer -> the dashboard's weather: {'now': {'c', 'code', 'wind'}, 'days': [{'date', 'code', 'max', 'min',
    'rain'}, ...]} (today first), or None. code = WMO weather code; wind in km/h; rain = chance in %."""
    if json is None:
        return None
    try:
        d = json.loads(text)
        cur, day = d.get('current') or {}, d['daily']
        num = lambda x: x if isinstance(x, (int, float)) and not isinstance(x, bool) else None
        days = [{'date': t, 'code': num(c), 'max': num(hi), 'min': num(lo), 'rain': num(r)}
                for t, c, hi, lo, r in zip(day['time'], day['weather_code'], day['temperature_2m_max'],
                                           day['temperature_2m_min'], day.get('precipitation_probability_max') or [None] * 9)]
        if not days:
            return None
        return {'now': {'c': num(cur.get('temperature_2m')), 'code': num(cur.get('weather_code')),
                        'wind': num(cur.get('wind_speed_10m'))}, 'days': days}
    except (ValueError, KeyError, TypeError):
        return None


def distance_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000.0 * math.asin(min(1.0, math.sqrt(a)))


def pretty(path):
    """'/Alarms/LowVoltage' -> 'Low voltage'."""
    last = str(path).rstrip('/').rsplit('/', 1)[-1] or str(path)
    words = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', last).replace('_', ' ').strip()
    return words[:1].upper() + words[1:].lower() if words else str(path)


def map_link(lat, lon):
    return 'https://maps.google.com/?q=%.6f,%.6f' % (lat, lon)


class Notifier(object):
    def __init__(self, cfg, send, clock=time.time, record=None):
        self.send = send
        self.clock = clock
        self.record = record                     # called with the text of every message that was handed on
        self.configure(cfg)
        self.battery = {}                        # name -> [level, time of the last message]
        self.alarms = {}                         # (device, path) -> {'sent': severity, 'seen': n}
        self.cold = {'since': None, 'sent': False}
        self.freeze_last = None                  # time of the last frost warning
        self.last = {'battery': None, 'gps': None, 'temp': None, 'temp_from': None, 'forecast': None}

    def configure(self, cfg):
        cfg = dict(cfg or {})
        self.on = {'battery': _bool(cfg.get('alert_battery'), False), 'alarms': _bool(cfg.get('alert_alarms'), True),
                   'freeze': _bool(cfg.get('alert_freeze'), True), 'cold': _bool(cfg.get('alert_cold'), True)}
        self.warn_pct = _num(cfg.get('battery_warn_pct'), 20, 1, 99)
        self.alarm_pct = min(_num(cfg.get('battery_alarm_pct'), 10, 1, 99), self.warn_pct)

    def _say(self, key, text, cooldown=0):
        sent = self.send(key, text, cooldown)
        if self.record and sent is not False:
            self.record(text)
        return sent

    # ----------------------------------------------------------------- rules
    def check(self, snap):
        snap = snap or {}
        if self.on['battery']:
            self._batteries(snap.get('batteries') or [])
        if self.on['alarms']:
            self._alarms(snap.get('alarms') or [])
        gps = snap.get('gps')
        self.last['gps'] = gps
        forecast = snap.get('forecast')
        self.last['forecast'] = forecast
        if self.on['freeze']:
            self._freeze(forecast)
        if self.on['cold']:
            self._cold(snap.get('outdoor'), forecast)

    def _batteries(self, batteries):
        now = self.clock()
        for b in batteries:
            soc, name = b.get('soc'), b.get('name') or 'Battery'
            if soc is None:
                continue
            self.last['battery'] = soc
            level = 'alarm' if soc <= self.alarm_pct else ('warn' if soc <= self.warn_pct else 'ok')
            old, sent_at = self.battery.get(name, ['ok', 0])
            if level == 'ok' and old != 'ok' and soc < self.warn_pct + 5:
                continue                                         # not clear of the limit yet: no flapping
            if level == 'ok':
                self.battery[name] = ['ok', 0]
                continue
            worse = old == 'ok' or (level == 'alarm' and old == 'warn')
            repeat = REPEAT_ALARM_S if level == 'alarm' else REPEAT_WARN_S
            if worse or now - sent_at >= repeat:
                if level == 'alarm':
                    text = '🔴 %s is almost empty: %d %%. Charge it now.' % (name, round(soc))
                else:
                    text = '🟠 %s is getting low: %d %%.' % (name, round(soc))
                self._say('battery-' + name, text)
                self.battery[name] = [level, now]
            else:
                self.battery[name] = [level, sent_at]

    def _alarms(self, alarms):
        active = {}
        for a in alarms:
            try:
                value = int(a.get('value') or 0)
            except (TypeError, ValueError):
                continue
            if value > 0:
                active[(a.get('device') or 'Device', a.get('path') or '')] = value
        now = self.clock()
        for key, value in active.items():
            st = self.alarms.setdefault(key, {'sent': 0, 'seen': 0, 'told': False, 'gone': None})
            st['seen'] += 1
            st['gone'] = None                                   # back before the quiet time: no messages
            if st['seen'] >= CONFIRM and value > st['sent']:
                st['sent'] = value
                text = '%s %s: %s' % ('🔴' if value >= 2 else '🟠', key[0], pretty(key[1]) + (' (alarm)' if value >= 2 else ' (warning)'))
                if self._say('alarm-%s-%s-%d' % (key[0], key[1], value), text, cooldown=ALARM_REPEAT_S) is not False:
                    st['told'] = True
        for key in list(self.alarms):
            if key in active:
                continue
            st = self.alarms[key]
            if not st['sent']:
                self.alarms.pop(key)
                continue
            if st['gone'] is None:
                st['gone'] = now
            if now - st['gone'] >= ALARM_QUIET_S:
                self.alarms.pop(key)
                if st['told']:
                    self._say('alarm-%s-%s-clear' % key, '✅ %s: %s is back to normal' % (key[0], pretty(key[1])))

    def _freeze(self, forecast):
        if not forecast or forecast.get('min') is None:
            return
        # The 24-hour forecast window moves every hour, so its minimum swings around 0 °C:
        # warn once, then not again for a day (the sender keeps the time across restarts too).
        low, now = forecast['min'], self.clock()
        if low <= FREEZE_C and (self.freeze_last is None or now - self.freeze_last >= FROST_REPEAT_S):
            self.freeze_last = now
            when = str(forecast.get('at') or '')
            when = ' around %s' % when[11:16] if len(when) >= 16 else ''
            self._say('freeze-forecast', '❄️ Frost is coming: down to %.0f °C%s at the camper within 24 hours. Protect the water.' % (low, when),
                      cooldown=FROST_REPEAT_S)

    def _cold(self, outdoor, forecast):
        temp, source = outdoor, 'the outdoor sensor'
        if temp is None and forecast and forecast.get('now') is not None:
            temp, source = forecast['now'], 'the forecast service'
        self.last['temp'], self.last['temp_from'] = temp, (source if temp is not None else None)
        if temp is None:
            return
        c, now = self.cold, self.clock()
        if temp < FREEZE_C:
            if c['since'] is None:
                c['since'] = now
            elif not c['sent'] and now - c['since'] >= COLD_HOURS * 3600:
                c['sent'] = True
                self._say('cold-2h', '🥶 It has been below 0 °C at the camper for %d hours (now %.1f °C, from %s).' % (COLD_HOURS, temp, source),
                          cooldown=FROST_REPEAT_S)
        elif temp >= FREEZE_C + 1:
            c['since'], c['sent'] = None, False

    # ------------------------------------------------------------- for the page
    def view(self):
        return {'battery_soc': self.last['battery'], 'gps': self.last['gps'], 'temp': self.last['temp'], 'temp_from': self.last['temp_from'], 'forecast': self.last['forecast'],
                'warn_pct': self.warn_pct, 'alarm_pct': self.alarm_pct, 'on': dict(self.on),
                'active_alarms': sorted('%s: %s' % (k[0], pretty(k[1])) for k, v in self.alarms.items() if v['sent'] and v.get('gone') is None)}
