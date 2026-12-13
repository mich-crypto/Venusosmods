"""
Usage of the van, day by day: battery energy in and out, solar and alternator, the state of charge, water used,
grey water added and gas used. One sample a minute from the dashboard's data (web_ui.record_usage), kept per hour
and per day for 90 days in state/usage.json.

From it: the energy outlook on Home ("at this rate: 40 % by tomorrow 08:00") and the statistics in History
(per day, averages, days left). Everything here is pure (no D-Bus, no files except Ledger.load/save), with tests in
tests/test_usage_stats.py.
"""

import json
import math
import os
import time

KEEP_DAYS = 90
MAX_GAP_S = 180            # a longer gap between samples (the Pi was off) is not counted as energy
WATER_STEP_L = 1.0         # fresh water must drop this much before it counts as used (sloshing, noise)
FILL_STEP_L = 3.0          # and rise this much to count as filled up
GREY_STEP_L = 1.0
GAS_STEP_PCT = 1.0
MORNING_HOUR = 8           # "by tomorrow morning" means 08:00
LOW_SOC = 20.0             # "days left" counts down to this state of charge


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def day_key(t):
    return time.strftime('%Y-%m-%d', time.localtime(t))


def sample_from_dashboard(d):
    """The dashboard data (web_ui.dashboard_data) -> one usage sample, or None without a battery."""
    b = d.get('battery') or {}
    soc, w = _num(b.get('soc')), _num(b.get('w'))
    if soc is None and w is None:
        return None
    solar = alt = 0.0
    for s in d.get('sources') or []:
        sw = _num(s.get('w')) or 0.0
        if s.get('kind') == 'solar':
            solar += max(0.0, sw)
        elif s.get('kind') == 'alternator':
            alt += max(0.0, sw)
    out = {'soc': soc, 'w': w, 'solar_w': solar, 'alt_w': alt, 'ttg': _num(b.get('ttg'))}
    for t in d.get('tanks') or []:
        fluid, litres, level = t.get('fluid'), _num(t.get('litres')), _num(t.get('level'))
        if t.get('connected') is False:
            continue
        if fluid == 'fresh' and litres is not None and 'fresh_l' not in out:
            out['fresh_l'], out['fresh_cap'] = litres, _num(t.get('capacity'))
        elif fluid in ('waste', 'grey') and litres is not None and 'grey_l' not in out:
            out['grey_l'], out['grey_cap'] = litres, _num(t.get('capacity'))
        elif fluid == 'lpg' and level is not None and 'gas_pct' not in out:
            out['gas_pct'] = level
    return out


def _new_day():
    return {'in_wh': 0.0, 'out_wh': 0.0, 'solar_wh': 0.0, 'alt_wh': 0.0, 'soc_min': None, 'soc_max': None,
            'soc_down': 0.0, 'water_l': 0.0, 'grey_l': 0.0, 'gas_pct': 0.0, 'minutes': 0,
            'h': [[0.0, 0.0] for _ in range(24)]}          # per hour: [net Wh into the battery, minutes]


class Ledger(object):
    """The days, plus what the next sample needs (the last sample and the level anchors)."""

    def __init__(self, data=None):
        data = data if isinstance(data, dict) else {}
        self.days = data.get('days') if isinstance(data.get('days'), dict) else {}
        self.last = data.get('last') if isinstance(data.get('last'), dict) else None
        self.anchor = data.get('anchor') if isinstance(data.get('anchor'), dict) else {}

    def to_json(self):
        return {'days': self.days, 'last': self.last, 'anchor': self.anchor}

    @classmethod
    def load(cls, path):
        try:
            with open(path) as f:
                return cls(json.load(f))
        except (OSError, ValueError):
            return cls()

    def save(self, path):
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(self.to_json(), f, separators=(',', ':'))
        os.replace(tmp, path)

    def add(self, t, s):
        """One sample s (sample_from_dashboard) at time t."""
        day = self.days.setdefault(day_key(t), _new_day())
        last = self.last
        hour = time.localtime(last['t'] if last and t - last['t'] <= MAX_GAP_S else t).tm_hour   # where the minute began
        dt = t - last['t'] if last else None
        if dt is not None and 0 < dt <= MAX_GAP_S:
            h = dt / 3600.0
            w = s.get('w')
            if w is not None and last.get('w') is not None:
                avg = (w + last['w']) / 2.0
                if avg >= 0:
                    day['in_wh'] += avg * h
                else:
                    day['out_wh'] += -avg * h
                day['h'][hour][0] += avg * h
                day['h'][hour][1] += dt / 60.0
            day['solar_wh'] += (s.get('solar_w', 0) + last.get('solar_w', 0)) / 2.0 * h
            day['alt_wh'] += (s.get('alt_w', 0) + last.get('alt_w', 0)) / 2.0 * h
            day['minutes'] += dt / 60.0
            if s.get('soc') is not None and last.get('soc') is not None and s['soc'] < last['soc']:
                day['soc_down'] += last['soc'] - s['soc']
        soc = s.get('soc')
        if soc is not None:
            day['soc_min'] = soc if day['soc_min'] is None else min(day['soc_min'], soc)
            day['soc_max'] = soc if day['soc_max'] is None else max(day['soc_max'], soc)
        self._levels(day, s)
        self.last = dict(s, t=t)
        self._trim(t)

    def _levels(self, day, s):
        """Water used, grey added, gas used: counted against an anchor, so sloshing and noise add nothing."""
        a = self.anchor
        f = s.get('fresh_l')
        if f is not None:
            ref = a.get('fresh')
            if ref is None or f > ref + FILL_STEP_L:
                a['fresh'] = f                         # first sample, or filled up
            elif f < ref - WATER_STEP_L:
                day['water_l'] += ref - f
                a['fresh'] = f
        g = s.get('grey_l')
        if g is not None:
            ref = a.get('grey')
            if ref is None or g < ref - FILL_STEP_L:
                a['grey'] = g                          # first sample, or emptied
            elif g > ref + GREY_STEP_L:
                day['grey_l'] += g - ref
                a['grey'] = g
        p = s.get('gas_pct')
        if p is not None:
            ref = a.get('gas')
            if ref is None or p > ref + 10:
                a['gas'] = p                           # first sample, or a new bottle
            elif p < ref - GAS_STEP_PCT:
                day['gas_pct'] += ref - p
                a['gas'] = p

    def _trim(self, t):
        cut = day_key(t - KEEP_DAYS * 86400)
        for k in [k for k in self.days if k < cut]:
            del self.days[k]


# ------------------------------------------------------------------ what the pages show

def capacity_wh(ledger, soc=None, w=None, ttg=None):
    """The usable battery energy for 100 % SOC: from time-to-go (Venus OS knows the capacity) when the battery is
    discharging, else from the days (Wh in and out against the SOC moved). None when unknown."""
    if None not in (soc, w, ttg) and w < -5 and ttg > 0 and soc > 5:
        return ttg * -w / 3600.0 / (soc / 100.0)
    wh = dsoc = 0.0
    for d in ledger.days.values():
        if d.get('soc_down', 0) >= 5:
            wh += d['out_wh']
            dsoc += d['soc_down']
    if dsoc >= 10:
        return wh / dsoc * 100.0
    return None


def hourly_profile(ledger, now, days=3):
    """Average net Wh into the battery for each hour of the day, from the last `days` full days (None: no data)."""
    sums, counts = [0.0] * 24, [0] * 24
    for i in range(1, days + 1):
        d = ledger.days.get(day_key(now - i * 86400))
        if not d:
            continue
        for hr, (wh, minutes) in enumerate(d['h']):
            if minutes >= 45:
                sums[hr] += wh * 60.0 / minutes        # scale a nearly full hour up to a full one
                counts[hr] += 1
    return [sums[h] / counts[h] if counts[h] else None for h in range(24)]


def next_morning(now):
    lt = time.localtime(now)
    base = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, MORNING_HOUR, 0, 0, 0, 0, -1))
    return base if base > now + 3600 else time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, MORNING_HOUR, 0, 0, 0, 0, -1))


def outlook(ledger, now, soc, w, ttg=None):
    """{'soc_morning', 'morning', 'days_left', 'net_w', 'basis'} or None without a battery reading.
    The next hours follow the last days' pattern per hour (it holds the sun and the usual use); hours without
    history use the battery power now. days_left: until LOW_SOC at the last 24 h's average (None while charging)."""
    if soc is None:
        return None
    cap = capacity_wh(ledger, soc, w, ttg)
    if not cap:
        return {'soc_morning': None, 'morning': next_morning(now), 'days_left': None, 'net_w': w, 'basis': 'none'}
    prof = hourly_profile(ledger, now)
    known = sum(1 for p in prof if p is not None)
    end = next_morning(now)
    level, t = float(soc), float(now)
    while t < end:
        step = min(3600.0 - (t % 3600.0), end - t)
        hr = time.localtime(t).tm_hour
        wh = prof[hr] * step / 3600.0 if prof[hr] is not None else (w or 0.0) * step / 3600.0
        level = max(0.0, min(100.0, level + wh / cap * 100.0))
        t += step
    net = day_net_w(ledger, now)
    days_left = None
    if net is not None and net < -1 and soc > LOW_SOC:
        days_left = (soc - LOW_SOC) / 100.0 * cap / (-net * 24.0)
    return {'soc_morning': round(level), 'morning': int(end), 'days_left': round(days_left, 1) if days_left is not None else None,
            'net_w': round(net, 1) if net is not None else None, 'basis': 'pattern' if known >= 12 else 'now',
            'capacity_wh': round(cap)}


def day_net_w(ledger, now):
    """Average power into the battery over the last 24 h (None with less than 6 h of data)."""
    wh = minutes = 0.0
    for i in range(0, 2):
        d = ledger.days.get(day_key(now - i * 86400))
        if not d:
            continue
        for hr, (hwh, hmin) in enumerate(d['h']):
            ts = _hour_start(now - i * 86400, hr)
            if now - 86400 <= ts < now:
                wh += hwh
                minutes += hmin
    if minutes < 360:
        return None
    return wh / (minutes / 60.0)


def _hour_start(t, hr):
    lt = time.localtime(t)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hr, 0, 0, 0, 0, -1))


def stats(ledger, now, levels=None, days=14):
    """The History statistics: the last `days` days (newest first) and a summary with averages and days left.
    levels: {'fresh_l', 'fresh_cap', 'grey_l', 'grey_cap', 'gas_pct'} now, for the days-left estimates."""
    rows = []
    for i in range(days):
        k = day_key(now - i * 86400)
        d = ledger.days.get(k)
        if not d:
            continue
        rows.append({'day': k, 'today': i == 0, 'solar_kwh': round(d['solar_wh'] / 1000.0, 2),
                     'alt_kwh': round(d['alt_wh'] / 1000.0, 2), 'used_kwh': round(d['out_wh'] / 1000.0, 2),
                     'charged_kwh': round(d['in_wh'] / 1000.0, 2), 'soc_min': d['soc_min'], 'soc_max': d['soc_max'],
                     'water_l': round(d['water_l'], 1), 'grey_l': round(d['grey_l'], 1), 'gas_pct': round(d['gas_pct'], 1),
                     'hours': round(d['minutes'] / 60.0, 1)})
    full = [r for r in rows if not r['today'] and r['hours'] >= 20]
    avg = lambda key: round(sum(r[key] for r in full) / len(full), 2) if full else None
    summary = {'days': len(full), 'solar_kwh': avg('solar_kwh'), 'used_kwh': avg('used_kwh'), 'water_l': avg('water_l'),
               'grey_l': avg('grey_l'), 'gas_pct': avg('gas_pct'),
               'cycles': round(sum(d.get('soc_down', 0) for d in ledger.days.values()) / 100.0, 1)}
    lv = levels or {}
    left = lambda amount, per_day: round(amount / per_day, 1) if amount is not None and per_day else None
    summary['water_days'] = left(lv.get('fresh_l'), summary['water_l'])
    room = lv['grey_cap'] - lv['grey_l'] if None not in (lv.get('grey_cap'), lv.get('grey_l')) else None
    summary['grey_days'] = left(room, summary['grey_l'])
    summary['gas_days'] = left(lv.get('gas_pct'), summary['gas_pct'])
    return {'rows': rows, 'summary': summary}


def demo_ledger(now, soc=75.0, fresh_l=57.0, grey_l=20.0, gas_pct=46.0):
    """A made-up fortnight for demo mode: sunny days, a drive on day 4, water and gas going down. Pure."""
    led = Ledger()
    t0 = int(now) - 14 * 86400
    t0 -= t0 % 600
    level, fresh, grey, gas = 70.0, 95.0, 5.0, 70.0
    for t in range(t0, int(now), 600):
        lt = time.localtime(t)
        hr = lt.tm_hour + lt.tm_min / 60.0
        day = (t - t0) // 86400
        sun = max(0.0, math.sin((hr - 6) / 14.0 * math.pi)) * (380 if day % 5 else 150)
        load = 70 + (180 if 18 <= hr < 22 else 0) + (120 if 7 <= hr < 8 else 0)
        alt = 600.0 if day == 4 and 10 <= hr < 13 else 0.0
        w = sun + alt - load
        level = max(15.0, min(100.0, level + w / 3600.0 / 3600.0 * 100.0 * 600))
        if 7 <= hr < 22:
            fresh -= 0.45
            grey += 0.35
        if 7 <= hr < 9 or 18 <= hr < 19.5:
            gas -= 0.12
        if fresh < 15:
            fresh = 100.0
        if grey > 75:
            grey = 4.0
        for sub in (0, 60, 120, 180, 240, 300, 360, 420, 480, 540):
            led.add(t + sub, {'soc': round(level, 1), 'w': w, 'solar_w': sun, 'alt_w': alt,
                              'fresh_l': round(fresh, 1), 'grey_l': round(grey, 1), 'gas_pct': round(gas, 1)})
    return led
