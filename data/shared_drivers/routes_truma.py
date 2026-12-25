"""
Heater schedules: "06:30 - 08:30, Mo-Fr, 21 °C". They run on the Pi, which knows the weekday and the
time zone (the Truma CP plus clock the I/O board sees has no weekday). At the start of a schedule the Pi
sends "truma set heat=on room=<set>" to the I/O board, at its end "truma set heat=off" - only for a
schedule it started itself, so switching the heater off by hand in between is respected.

Heater taps from the pages: POST /api/truma. One TrumaJob (truma_job.py) collects them, sends one command and
follows it until the heater shows it; every page draws `truma.want` from it. Each finished change goes into the
response-time log (state/truma_timing.json, GET /api/truma_timing).

A mixin of web_ui.App (self.state_dir, self.send_sender_command). ROUTES maps "METHOD /path" to a method.
The pure helpers are module functions, tested in tests/test_routes_truma.py.
"""

import json
import os
import re
import time

from gi.repository import GLib

import truma_job as tj
from starlink_hub import run_async
from web_core import jsonr

ROUTES = {
    'GET /api/truma_schedules': 'api_truma_schedules',
    'POST /api/truma_schedules': 'api_truma_schedules_save',
    'POST /api/truma': 'api_truma',
    'POST /api/truma_clock': 'api_truma_clock',
    'GET /api/truma_timing': 'api_truma_timing',
}
TIMING_KEEP = 50
JOB_TICK_MS = 250

MAX_SCHEDULES = 8
TICK_S = 30
CLOCK_OFF_MIN = 2       # the CP plus's clock is set when it is more than this off
CLOCK_URL = 'https://raw.githubusercontent.com/'   # only the time in its answer is used
CLOCK_RETRY_S = 1800    # and not more often than this
MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
SCHED_TRIES = 5        # a schedule's change the heater did not take is sent again this often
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


def clock_off(hhmm, now_min):
    """Minutes between the CP plus's clock 'HH:MM' and now (minutes of the day), over midnight too; None = not known."""
    m = minutes(hhmm)
    if m is None:
        return None
    d = abs(m - now_min) % 1440
    return min(d, 1440 - d)


def http_date(head):
    """The time in a web server's answer ("Date: ..."), in seconds since 1970, or None."""
    m = re.search(r'^date: *\w+, (\d+) (\w{3}) (\d{4}) (\d\d):(\d\d):(\d\d) GMT', head or '', re.I | re.M)
    if not m or m.group(2).title() not in MONTHS:
        return None
    day, year, mon = int(m.group(1)), int(m.group(3)), MONTHS.index(m.group(2).title()) + 1
    # days since 1970, by hand: Venus OS may lack the calendar and email modules
    y = year - (mon < 3)
    days = 365 * y + y // 4 - y // 100 + y // 400 + (153 * ((mon + 9) % 12) + 2) // 5 + day - 1 - 719468
    return days * 86400 + int(m.group(4)) * 3600 + int(m.group(5)) * 60 + int(m.group(6))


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
            job = self._sch_job
            if job and job[0].finished():
                self._sch_job = None
                # the heater never took it: again, unless someone changed the heater since
                if job[0].stage != 'failed' or self._tjob not in (None, job[0]):
                    self._sch_tries = 0
                elif self._sch_tries < SCHED_TRIES:
                    self._sch_tries += 1
                    self._sch_running = job[1]
            key, running = schedule_key(s), getattr(self, '_sch_running', None)
            if key and key != running:
                job = self.truma_change({'heat': True, 'room': s['room']}, send_now=True)
                if job.stage != 'failed':
                    self._sch_running, self._sch_job = key, (job, running)
            elif not key and running:
                job = self.truma_change({'heat': False}, send_now=True)
                if job.stage != 'failed':
                    self._sch_running, self._sch_job = None, (job, running)
        except Exception:                                   # noqa: BLE001 - the timer must keep running
            pass
        try:
            self.truma_clock_tick()
        except Exception:                                   # noqa: BLE001
            pass
        return True

    def truma_clock_auto(self):
        """'' when the CP plus's clock can be set by itself, else why not."""
        if os.environ.get('TZ', 'UTC') in ('UTC', 'Etc/UTC'):
            return 'set the time zone in Venus OS first'
        return self._clock_why

    def _clock_wrong(self, now):
        """The CP plus takes a new time and its clock is off from `now` (seconds since 1970)."""
        d = self.truma_status()
        t = time.localtime(now)
        off = clock_off(d.get('clock'), t.tm_hour * 60 + t.tm_min)
        return (d.get('lin') == 'ok' and not d.get('sim') and d.get('clkset') not in (None, 'wait')
                and off is not None and off > CLOCK_OFF_MIN)

    def truma_clock_tick(self, mono=None):
        """The CP plus's clock is off: set it, to the time of the internet. A Pi has no clock of its own: after a restart
        without internet it can be hours behind, and must not spoil a clock that was right."""
        mono = time.monotonic() if mono is None else mono
        if self._tjob and not self._tjob.finished():
            return                                          # a heater change first
        if ((self._clock_at is not None and mono - self._clock_at < CLOCK_RETRY_S)
                or os.environ.get('TZ', 'UTC') in ('UTC', 'Etc/UTC') or not self._clock_wrong(time.time())):
            return
        self._clock_at = mono

        def got(rc, out):
            now = http_date((out or b'').decode('latin-1')) if rc == 0 else None
            self._clock_why = '' if now else 'no internet to check the time with'
            if now and self._clock_wrong(now) and not (self._tjob and not self._tjob.finished()):
                self.send_sender_command(time.strftime('truma clock %H:%M:%S', time.localtime(now)))
        run_async(['curl', '-sI', '-m', '10', CLOCK_URL], got, timeout=12)

    # ------------------------------------------------------------ the heater job (truma_job.py)
    _tjob = None
    _tjob_timer = None
    _sch_job = None                 # a schedule's change on its way: (job, what was running before it)
    _sch_tries = 0
    _clock_at = None                # when the CP plus's clock was last checked
    _clock_why = ''

    def truma_service(self):
        sec = self.sender_section() or {}
        return 'com.victronenergy.tank.%s' % (sec.get('service') or 'esp32_hydro')

    def truma_status(self):
        """The heater's last status as the I/O extension reported it (the board's truma answer), or {}."""
        try:
            raw = self.dbus_dump(self.truma_service()).get('/Hydro/Truma')
            d = json.loads(raw) if raw else {}
        except Exception:                                   # noqa: BLE001 - no driver, no heater: nothing
            return {}
        return d if isinstance(d, dict) else {}

    def truma_change(self, values, send_now=False, now=None):
        """A change from a page, a schedule or the response-time test. Returns the job."""
        now = time.monotonic() if now is None else now
        job = self._tjob
        if job is None or job.cmd is not None:            # none yet, or the last one is already sent: a new one
            if job is not None and not job.finished():
                job.replaced(now)
                self.truma_log_job(job)
            job = self._tjob = tj.TrumaJob(now, self.truma_status())
            job.wall0 = time.time()
        job.add(values, now)
        if send_now:
            job.last_tap = now - job.COLLECT_S - 1          # (exactly COLLECT_S can round to just under it)
        self.truma_job_tick(now)
        if self._tjob_timer is None and not job.finished():
            self._tjob_timer = GLib.timeout_add(JOB_TICK_MS, self._truma_job_timer)
        self.notify_change(self.truma_service())
        return job

    def _truma_job_timer(self):
        self.truma_job_tick()
        if self._tjob is None:
            self._tjob_timer = None
            return False
        return True

    def truma_job_tick(self, now=None):
        """Send when the taps are collected, then follow the change through the board's answers."""
        job = self._tjob
        if job is None:
            return
        now = time.monotonic() if now is None else now
        stage = job.stage
        if job.due(now):
            ok, error, _ = self.send_sender_command(job.command())
            job.sent(now, ok, error)
        elif not job.finished():
            try:
                v = self.dbus_dump(self.truma_service())
            except Exception:                               # noqa: BLE001
                v = {}
            job.board_answer(v.get('/Hydro/CommandResult') or '', now)
            try:
                d = json.loads(v.get('/Hydro/Truma') or '{}')
            except ValueError:
                d = {}
            job.heater(d, now)
            job.tick(now)
        if job.finished() and not getattr(job, 'logged', False):
            self.truma_log_job(job)
        if job.gone(now):
            self._tjob = None
        if job.stage != stage or self._tjob is None:
            self.notify_change(self.truma_service())

    def truma_heat_on(self):
        """Heating on, or on its way."""
        job = self._tjob
        if job and not job.finished() and 'heat' in job.want:
            return job.want['heat']
        return bool(self.truma_status().get('heat', True))     # not known: let it through

    def truma_want(self, now=None):
        """For the pages: the change on its way (or just finished), or None."""
        job = self._tjob
        return job.view(time.monotonic() if now is None else now) if job else None

    # ------------------------------------------------------------ response-time log
    def truma_timing_file(self):
        return os.path.join(self.state_dir, 'truma_timing.json')

    def truma_timing(self):
        try:
            with open(self.truma_timing_file()) as f:
                rows = json.load(f)
            return rows if isinstance(rows, list) else []
        except (OSError, ValueError):
            return []

    def truma_log_job(self, job):
        job.logged = True
        if not job.cmd:
            return                                          # replaced before it was sent: nothing to time
        rows = ([job.record(getattr(job, 'wall0', time.time()))] + self.truma_timing())[:TIMING_KEEP]
        try:
            os.makedirs(self.state_dir, exist_ok=True)
            tmp = self.truma_timing_file() + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(rows, f)
            os.replace(tmp, self.truma_timing_file())
        except OSError:
            pass

    def api_truma(self, req):
        if (req.form.get('test') or '') == '1':             # the response-time test: send what the heater has now
            d = self.truma_status()
            if d.get('lin') != 'ok':
                return jsonr({'ok': False, 'error': 'no heater data: ' + str(d.get('lin') or 'nothing from the I/O extension')}, 409)
            s = d.get('set')
            values = {'heat': bool(d.get('heat')), 'fan': d.get('fan') if d.get('fan') in tj.FAN else 'eco',
                      'room': int(round(s)) if isinstance(s, (int, float)) and tj.ROOM_MIN <= s <= tj.ROOM_MAX else 20}
            job = self.truma_change(values, send_now=True)
        else:
            try:
                values = tj.clean(req.form)
            except ValueError as e:
                return jsonr({'ok': False, 'error': str(e)}, 400)
            if set(values) == {'fan'} and not self.truma_heat_on():
                return jsonr({'ok': False, 'error': 'the fan level needs the heating on: turn it on first'}, 409)
            job = self.truma_change(values)
        if job.stage == 'failed':
            return jsonr({'ok': False, 'error': job.why, 'want': self.truma_want()}, 502)
        return jsonr({'ok': True, 'want': self.truma_want()})

    def api_truma_clock(self, req):
        """Set the CP plus's clock to the Pi's local time (it only runs the CP plus's own timer)."""
        d = self.truma_status()
        if d.get('lin') != 'ok':
            return jsonr({'ok': False, 'error': 'the heater is not connected'}, 409)
        if 'clkset' not in d:
            return jsonr({'ok': False, 'error': 'needs I/O extension 5.29 or newer (Settings → Updates)'}, 409)
        if time.gmtime().tm_year < 2025:
            return jsonr({'ok': False, 'error': 'the Raspberry Pi does not know the time yet'}, 409)
        ok, error, status = self.send_sender_command(time.strftime('truma clock %H:%M:%S'))
        return jsonr({'ok': True} if ok else {'ok': False, 'error': error}, status)

    def api_truma_timing(self, req):
        rows = self.truma_timing()
        return jsonr({'ok': True, 'rows': rows, 'summary': tj.summary([r for r in rows if r.get('result') == 'ok']),
                      'poll': (self.truma_status().get('poll') or None), 'names': tj.STEP_NAMES, 'steps': tj.STEPS,
                      'want': self.truma_want()})

    def api_truma_schedules(self, req):
        return jsonr({'ok': True, 'schedules': self.truma_schedules(), 'active': self.truma_sched_view(),
                      'clock_auto': self.truma_clock_auto()})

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
