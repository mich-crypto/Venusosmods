"""
Heater schedules: "06:30 - 08:30, Mo-Fr, 21 °C". They run on the Pi, which knows the weekday and the
time zone (the Truma CP plus clock the I/O board sees has no weekday). At the start of a schedule the Pi
sends "truma set heat=on room=<set>" to the I/O board, at its end "truma set heat=off" - only for a
schedule it started itself, so switching the heater off by hand in between is respected.

A mixin of web_ui.App (self.state_dir, self.send_sender_command). ROUTES maps "METHOD /path" to a method.
The pure helpers are module functions, tested in tests/test_routes_truma.py.
"""

import json
import os
import re
import time

from web_core import jsonr

ROUTES = {
    'GET /api/truma_schedules': 'api_truma_schedules',
    'POST /api/truma_schedules': 'api_truma_schedules_save',
}

MAX_SCHEDULES = 8
TICK_S = 30
HHMM = re.compile(r'^([01]\d|2[0-3]):([0-5]\d)$')


# ------------------------------------------------------------------ pure helpers (tested)

def minutes(hhmm):
    m = HHMM.match(hhmm or '')
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def clean_schedules(raw):
    """A list from the page -> the list to store, or ValueError with a text for the page.
    Each: {'days': [0..6] (Monday = 0), 'start': 'HH:MM', 'end': 'HH:MM', 'room': 5..30, 'on': bool}."""
    if not isinstance(raw, list):
        raise ValueError('schedules must be a list')
    if len(raw) > MAX_SCHEDULES:
        raise ValueError('at most %d schedules' % MAX_SCHEDULES)
    out = []
    for i, s in enumerate(raw):
        if not isinstance(s, dict):
            raise ValueError('schedule %d is not an object' % (i + 1))
        days = s.get('days')
        if not isinstance(days, list) or not days or any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in days):
            raise ValueError('schedule %d: pick at least one day' % (i + 1))
        start, end = minutes(s.get('start')), minutes(s.get('end'))
        if start is None or end is None:
            raise ValueError('schedule %d: times are HH:MM' % (i + 1))
        if start == end:
            raise ValueError('schedule %d: start and end are the same' % (i + 1))
        room = s.get('room')
        if not isinstance(room, (int, float)) or isinstance(room, bool) or not 5 <= room <= 30:
            raise ValueError('schedule %d: room temperature is 5 to 30 °C' % (i + 1))
        out.append({'days': sorted(set(days)), 'start': s['start'], 'end': s['end'], 'room': int(round(room)),
                    'on': s.get('on') is not False})
    return out


def active_schedule(schedules, weekday, minute):
    """The schedule running at this weekday (Monday = 0) and minute of the day, or None.
    A schedule that ends before it starts runs over midnight; its day is the day it starts."""
    for s in schedules:
        if not s.get('on'):
            continue
        start, end = minutes(s['start']), minutes(s['end'])
        if start < end:
            if weekday in s['days'] and start <= minute < end:
                return s
        elif (weekday in s['days'] and minute >= start) or ((weekday - 1) % 7 in s['days'] and minute < end):
            return s
    return None


def schedule_key(s):
    return None if s is None else '%s-%s-%s-%s' % (s['start'], s['end'], s['room'], ''.join(map(str, s['days'])))


class TrumaRoutes(object):

    def truma_sched_file(self):
        return os.path.join(self.state_dir, 'truma_schedules.json')

    def truma_schedules(self):
        try:
            with open(self.truma_sched_file()) as f:
                return clean_schedules(json.load(f))
        except (OSError, ValueError):
            return []

    def truma_sched_active(self, now=None):
        t = time.localtime(now if now is not None else time.time())
        return active_schedule(self.truma_schedules(), t.tm_wday, t.tm_hour * 60 + t.tm_min)

    def truma_sched_view(self):
        """For the dashboard's Truma panel: {'active', 'until', 'set'} while a schedule runs."""
        s = self.truma_sched_active()
        return {'active': 1, 'until': s['end'], 'set': s['room']} if s else {'active': 0}

    def truma_sched_tick(self):
        """Every TICK_S from the main loop: start or end the heater at a schedule's edges."""
        try:
            s = self.truma_sched_active()
            key, running = schedule_key(s), getattr(self, '_sch_running', None)
            if key and key != running:
                ok, _, _ = self.send_sender_command('truma set heat=on room=%d' % s['room'])
                if ok:
                    self._sch_running = key
            elif not key and running:
                ok, _, _ = self.send_sender_command('truma set heat=off')
                if ok:
                    self._sch_running = None
        except Exception:                                   # noqa: BLE001 - the timer must keep running
            pass
        return True

    def api_truma_schedules(self, req):
        return jsonr({'ok': True, 'schedules': self.truma_schedules(), 'active': self.truma_sched_view()})

    def api_truma_schedules_save(self, req):
        try:
            items = clean_schedules(json.loads(req.form.get('schedules') or '[]'))
        except ValueError as e:
            return jsonr({'ok': False, 'error': str(e)}, 400)
        os.makedirs(self.state_dir, exist_ok=True)
        tmp = self.truma_sched_file() + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(items, f)
        os.replace(tmp, self.truma_sched_file())
        self.truma_sched_tick()
        return jsonr({'ok': True, 'schedules': items, 'active': self.truma_sched_view(), 'message': 'Schedules saved'})
