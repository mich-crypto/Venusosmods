"""
One change for the Truma heater, from the first tap on a page until the heater shows it.

All pages (dashboard / Van Display app, mods page) send their heater taps to the Pi (POST /api/truma). The Pi
collects taps for a moment, sends ONE "truma set ..." to the I/O extension, and follows the change step by step:

    sending   the Pi collects taps, then hands the command to the water driver
    board     waiting for the I/O extension's "ok truma ..."
    cp_plus   the I/O extension has it, waiting for the CP plus to fetch it (the CP plus decides when)
    accepted  the CP plus took it, waiting for the heater's own status to show it
    confirmed the heater's status shows it          failed  with `why`: the step that did not happen

The pages draw the change and its `text` from here, so every screen says the same. Each finished change goes into
the response-time log (`record()`): seconds from the first tap to each step, plus the steps the I/O extension timed
itself (firmware 5.20+, the "tr" object of its truma answer: CP plus asked, fetched, accepted, heater showed it).

Pure: times come in as arguments. The glue (timers, D-Bus) is in routes_truma.py.
"""

WATER = ('off', 'eco', 'hot', 'boost')
FAN = ('eco', 'high')
ROOM_MIN, ROOM_MAX = 5, 30

# What every screen offers, with the same words (the I/O extension's own page has a copy: a test compares them).
# the Heater row: Off and these set points (a tap = heating on at it, the fan stays as it is)
HEAT_STEPS = (8, 17, 21, 23)
PRESETS = (
    {'key': 'comfort', 'label': 'Comfort 21°', 'icon': 'home', 'heat': True, 'room': 21, 'fan': 'eco'},
    {'key': 'night', 'label': 'Night 17°', 'icon': 'moon', 'heat': True, 'room': 17, 'fan': 'eco'},
    {'key': 'warmup', 'label': 'Warm up 23°', 'icon': 'fan', 'heat': True, 'room': 23, 'fan': 'high'},
    {'key': 'frost', 'label': 'Frost 8°', 'icon': 'snow', 'heat': True, 'room': 8, 'fan': 'eco', 'water': 'off'},
    {'key': 'dishes', 'label': 'Dishes', 'icon': 'tap', 'water': 'eco'},
    {'key': 'off', 'label': 'All off', 'icon': 'power', 'heat': False, 'water': 'off'},
)
WATER_LABELS = (('off', 'Off'), ('eco', 'Eco 40°'), ('hot', 'Hot 60°'), ('boost', 'Boost'))
FAN_LABELS = (('eco', 'Eco'), ('high', 'High'))
UI = {'presets': PRESETS, 'heat_steps': HEAT_STEPS, 'water': WATER_LABELS, 'fan': FAN_LABELS,
      'room_min': ROOM_MIN, 'room_max': ROOM_MAX}

STEPS = ('pi', 'board', 'asked', 'fetched', 'accepted', 'shown')
STEP_NAMES = {'pi': 'Pi sent it', 'board': 'I/O extension has it', 'asked': 'CP plus asked',
              'fetched': 'CP plus fetched it', 'accepted': 'CP plus took it', 'shown': 'heater shows it'}


def clean(form):
    """Page form -> {'heat': bool, 'room': int, 'water': str, 'fan': str} (only what was given), or ValueError."""
    out = {}
    preset = (form.get('preset') or '').strip()
    if preset:
        p = next((x for x in PRESETS if x['key'] == preset), None)
        if p is None:
            raise ValueError('unknown preset')
        out.update({k: p[k] for k in ('heat', 'room', 'water', 'fan') if k in p})
    heat = (form.get('heat') or '').strip().lower()
    if heat:
        if heat not in ('on', 'off'):
            raise ValueError('heat must be on or off')
        out['heat'] = heat == 'on'
    room = (form.get('room') or '').strip()
    if room:
        try:
            r = int(round(float(room)))
        except ValueError:
            raise ValueError('room must be a number')
        if not ROOM_MIN <= r <= ROOM_MAX:
            raise ValueError('room is %d to %d °C' % (ROOM_MIN, ROOM_MAX))
        out['room'] = r
    for key, allowed in (('water', WATER), ('fan', FAN)):
        v = (form.get(key) or '').strip().lower()
        if v:
            if v not in allowed:
                raise ValueError('%s must be one of %s' % (key, ', '.join(allowed)))
            out[key] = v
    if not out:
        raise ValueError('nothing to change')
    return out


GAP_S = 60             # heater off: the CP plus talks in bursts ~15 s apart; a gap shorter than this is not a loss


def ride_gap(d, now, last_ok):
    """The board's truma answer, with a short LIN gap not counted as a loss (firmware before 5.21 says
    "LIN silent" after 10 s, which the CP plus's standby rhythm passes every 15 s). Returns (d, last_ok):
    `last_ok` is when lin was last "ok"; a short gap keeps lin "ok" and puts the board's text in lin_board."""
    if not isinstance(d, dict):
        return d, last_ok
    if d.get('lin') == 'ok':
        return d, now
    if d.get('lin') == 'LIN silent' and last_ok is not None and now - last_ok < GAP_S:
        return dict(d, lin='ok', lin_board=d['lin']), last_ok
    return d, last_ok


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def shows(want, d):
    """True when the heater's status d (the board's truma answer) shows every value of `want`."""
    if not isinstance(d, dict):
        return False
    if 'heat' in want and bool(d.get('heat')) != want['heat']:
        return False
    if want.get('heat', bool(d.get('heat'))) and 'room' in want:
        s = _num(d.get('set'))
        if s is None or int(round(s)) != want['room']:
            return False
    # without heating there is no fan level (the CP plus drops it)
    return all(d.get(k) == want[k] for k in ('water', 'fan') if k in want and (k != 'fan' or d.get('heat')))


class TrumaJob(object):
    COLLECT_S = 0.6        # taps within this time go out as one command
    BOARD_S = 25           # no "ok" from the I/O extension within this: failed
    TOTAL_S = 120          # not shown by the heater within this: failed
    SHOW_DONE_S = 6        # a finished change stays on the screens this long

    def __init__(self, now, current=None):
        self.t0 = now
        self.last_tap = now
        self.want = {}
        self.current = current if isinstance(current, dict) else {}
        self.stage = 'sending'
        self.why = ''
        self.cmd = None
        self.at = {}                    # step -> seconds after t0
        self.done_at = None
        self.tr_base = (0, 0)           # the board's last trace (id, merged) before this change
        self.tr = None                  # the board's trace of this change
        self.board_t0 = None            # when the board queued it (on the Pi's clock)
        self.poll = None

    # ------------------------------------------------------------ input
    def add(self, values, now):
        self.want.update(values)
        self.last_tap = now

    def due(self, now):
        """True when the taps are collected and the command should go now."""
        return self.stage == 'sending' and self.cmd is None and now - self.last_tap >= self.COLLECT_S

    def command(self):
        """'truma set heat=on room=21 fan=eco [water=eco]': heating, room and fan always together (the CP plus
        takes them together), filled in from the heater's status."""
        cur, w = self.current, self.want
        heat = w.get('heat', bool(cur.get('heat')))
        room = w.get('room')
        if room is None:
            s = _num(cur.get('set'))
            room = int(round(s)) if s is not None and ROOM_MIN <= s <= ROOM_MAX else 20
        fan = w.get('fan') or (cur.get('fan') if cur.get('fan') in FAN else 'eco')
        cmd = 'truma set heat=%s room=%d fan=%s' % ('on' if heat else 'off', room, fan)
        if 'water' in w:
            cmd += ' water=%s' % w['water']
        return cmd

    def sent(self, now, ok=True, error=''):
        """The command went to the water driver (or could not: error)."""
        self.cmd = self.command()
        tr = self.current.get('tr') if isinstance(self.current.get('tr'), dict) else {}
        self.tr_base = (tr.get('id') or 0, tr.get('merged') or 0)
        if not ok:
            return self.fail(now, error or 'the Pi could not send it')
        self._step('pi', now)
        self.stage = 'board'

    def board_answer(self, text, now):
        """The I/O extension's answer to the command (the driver's /Hydro/CommandResult)."""
        if self.stage != 'board' or not text:
            return
        if text.startswith('ok truma'):
            self._step('board', now)
            self.stage = 'cp_plus'
        else:
            self.fail(now, 'the I/O extension said: %s' % text)

    def heater(self, d, now):
        """A heater status from the I/O extension (its truma answer)."""
        if not isinstance(d, dict) or self.stage in ('sending', 'confirmed', 'failed'):
            return
        if isinstance(d.get('poll'), dict):
            self.poll = d['poll']
        tr = d.get('tr') if isinstance(d.get('tr'), dict) else None
        if tr and self.stage != 'board' and (
                (tr.get('id') or 0) > self.tr_base[0] or
                ((tr.get('id') or 0) == self.tr_base[0] and (tr.get('merged') or 0) > self.tr_base[1])):
            self.tr = tr
            if isinstance(tr.get('age'), (int, float)):
                self.board_t0 = now - tr['age'] / 1000.0
            st = tr.get('st') or []
            for k, name in enumerate(('asked', 'fetched', 'accepted', 'shown')):
                if k < len(st) and st[k] and self.board_t0 is not None and name not in self.at:
                    self.at[name] = round(self.board_t0 + st[k] / 1000.0 - self.t0, 2)
            if 'accepted' in self.at and self.stage == 'cp_plus':
                self.stage = 'accepted'
            res = tr.get('res')
            if res == 'refused':
                return self.fail(now, 'the CP plus refused it (code %s)' % tr.get('code'))
            if res == 'none':
                return self.fail(now, 'the CP plus fetched it but never answered')
        if self.stage in ('cp_plus', 'accepted') and shows(self.want, d) and not d.get('pend'):
            self._step('shown', now)
            self.stage = 'confirmed'
            self.done_at = now

    def tick(self, now):
        if self.stage == 'board' and now - self.t0 - self.at.get('pi', 0) > self.BOARD_S:
            self.fail(now, 'no answer from the I/O extension')
        elif self.stage in ('cp_plus', 'accepted') and now - self.t0 > self.TOTAL_S:
            self.fail(now, 'the heater did not show it within %d s (%s)' % (
                self.TOTAL_S, 'the CP plus took it' if self.stage == 'accepted'
                else 'the CP plus never fetched it' if 'fetched' not in self.at else 'the CP plus never answered'))

    def fail(self, now, why):
        self.stage, self.why, self.done_at = 'failed', why, now

    def replaced(self, now):
        """A newer change took over before this one finished."""
        if self.done_at is None:
            self.stage, self.why, self.done_at = 'replaced', 'a newer change took over', now

    def finished(self):
        return self.done_at is not None

    def gone(self, now):
        return self.done_at is not None and now - self.done_at > self.SHOW_DONE_S

    # ------------------------------------------------------------ output
    def _step(self, name, now):
        self.at.setdefault(name, round(now - self.t0, 2))

    def text(self, now):
        s = int(now - self.t0)
        if self.stage == 'sending':
            return 'Sending…'
        if self.stage == 'board':
            return 'Sent to the I/O extension…'
        if self.stage == 'cp_plus':
            return 'Waiting for the CP plus · %d s' % s if 'fetched' not in self.at else 'CP plus is taking it · %d s' % s
        if self.stage == 'accepted':
            return 'CP plus took it · waiting for the heater · %d s' % s
        if self.stage == 'confirmed':
            return '✓ The heater has it (%s s)' % self.at.get('shown')
        if self.stage == 'failed':
            return 'Not changed: %s' % self.why
        return ''

    def view(self, now):
        """For the pages: what was asked, how far it got, in words."""
        return {'id': round(self.t0, 2), 'values': dict(self.want), 'stage': self.stage, 'since': round(now - self.t0, 1), 'steps': dict(self.at),
                'text': self.text(now), 'why': self.why}

    def record(self, wall):
        """For the response-time log (wall: the wall-clock time of the first tap)."""
        return {'t': int(wall), 'cmd': self.cmd, 'result': {'confirmed': 'ok'}.get(self.stage, self.stage), 'why': self.why,
                'steps': dict(self.at), 'total': self.at.get('shown'),
                'offers': (self.tr or {}).get('offers'), 'merged': (self.tr or {}).get('merged'), 'poll': self.poll}


def summary(records):
    """Median and slowest seconds per step, and counts of results, over the logged changes."""
    out = {'count': len(records), 'results': {}, 'steps': {}}
    for r in records:
        out['results'][r.get('result')] = out['results'].get(r.get('result'), 0) + 1
    prev = None
    for name in STEPS:
        vals = []
        for r in records:
            st = r.get('steps') or {}
            if name in st and (prev is None or prev in st):
                vals.append(st[name] - (st[prev] if prev else 0))
        vals.sort()
        if vals:
            out['steps'][name] = {'median': round(vals[len(vals) // 2], 2), 'max': round(vals[-1], 2), 'n': len(vals)}
        prev = name
    return out
