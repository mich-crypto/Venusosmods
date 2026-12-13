"""
"When … then …" rules of the Automations section: one condition on what the van reports, one action.

A rule: {'id', 'name', 'enabled', 'when': {'what', 'op', 'value'}, 'for_min', 'then': {'do', 'target', 'value'},
'undo'}. It fires when its condition has held for `for_min` minutes (once, until the condition is over); with
`undo` the opposite action follows when the condition is over (numbers with a small margin, so it does not flicker).

Pure: values_from_dashboard(), validate(), step(), describe(). The page's timer (routes_rules.py) runs the actions.
Tests in tests/test_rules.py.
"""

import re
import time

MAX_RULES = 30

# what -> (label, unit, kind, hysteresis): kind 'num' takes < or >, 'bool' takes is / is not
CONDITIONS = {
    'soc': ('Battery', '%', 'num', 3.0),
    'battery_v': ('Battery voltage', 'V', 'num', 0.2),
    'solar_w': ('Solar power', 'W', 'num', 20.0),
    'co2': ('CO₂ inside', 'ppm', 'num', 100.0),
    'inside_c': ('Inside temperature', '°C', 'num', 0.5),
    'outside_c': ('Outside temperature', '°C', 'num', 0.5),
    'fresh_pct': ('Fresh water', '%', 'num', 3.0),
    'grey_pct': ('Grey water', '%', 'num', 3.0),
    'gas_pct': ('Gas', '%', 'num', 2.0),
    'moving': ('The van is moving', '', 'bool', 0),
    'input': ('An input is active', '', 'input', 0),
    'time': ('The time is', '', 'time', 0),
}
ACTIONS = {
    'switch': 'Switch',
    'heater': 'Heater',
    'telegram': 'Send to Telegram',
}


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def values_from_dashboard(d, now=None):
    """The dashboard data (web_ui.dashboard_data) -> {what: value} for the rules."""
    b = d.get('battery') or {}
    tanks = {t.get('fluid'): t for t in d.get('tanks') or [] if t.get('connected') is not False}
    air = [a for a in d.get('air') or [] if a.get('connected') and _num(a.get('co2')) is not None]
    ins, out = d.get('inside') or {}, d.get('outside') or {}
    lt = time.localtime(now if now is not None else time.time())
    return {
        'soc': _num(b.get('soc')), 'battery_v': _num(b.get('v')),
        'solar_w': sum(_num(s.get('pv_w') if s.get('pv_w') is not None else s.get('w')) or 0.0
                       for s in d.get('sources') or [] if s.get('kind') == 'solar') if d.get('sources') else None,
        'co2': max(_num(a['co2']) for a in air) if air else None,
        'inside_c': _num(ins.get('c')) if ins.get('c') is not None else (_num(air[0].get('c')) if air else None),
        'outside_c': _num(out.get('c')),
        'fresh_pct': _num((tanks.get('fresh') or {}).get('level')),
        'grey_pct': _num((tanks.get('waste') or tanks.get('grey') or {}).get('level')),
        'gas_pct': _num((tanks.get('lpg') or {}).get('level')),
        'moving': bool((d.get('level') or {}).get('moving')) if d.get('level') else None,
        'inputs': {i.get('name'): bool(i.get('on')) for i in d.get('inputs') or [] if i.get('name')},
        'time': '%02d:%02d' % (lt.tm_hour, lt.tm_min),
    }


def targets_from_dashboard(d):
    """The switches a rule can use: [{'id', 'name'}]. io:<output> (I/O board), vs:<service>|<output> (Venus OS)."""
    out = [{'id': 'io:' + s['output'], 'name': s.get('name') or s['output']} for s in d.get('switches') or [] if s.get('output')]
    for s in d.get('vswitches') or []:
        if s.get('service') == 'relay':
            out.append({'id': 'relay:%s' % s.get('output'), 'name': s.get('name') or 'Relay'})
        elif s.get('service') and s.get('output') is not None:
            out.append({'id': 'vs:%s|%s' % (s['service'], s['output']), 'name': s.get('name') or 'Switch'})
    return out


def validate(rule, n=0):
    """(clean rule, None) or (None, reason)."""
    if not isinstance(rule, dict):
        return None, 'not a rule'
    when, then = rule.get('when') or {}, rule.get('then') or {}
    what = when.get('what')
    if what not in CONDITIONS:
        return None, 'unknown condition'
    kind = CONDITIONS[what][2]
    clean_when = {'what': what}
    if kind == 'num':
        if when.get('op') not in ('<', '>'):
            return None, 'choose below or above'
        try:
            clean_when['value'] = round(float(when.get('value')), 2)
        except (TypeError, ValueError):
            return None, 'the value must be a number'
        clean_when['op'] = when['op']
    elif kind == 'bool':
        clean_when['op'] = 'is' if when.get('op') != 'not' else 'not'
    elif kind == 'input':
        name = str(when.get('value') or '').strip()
        if not name or len(name) > 60:
            return None, 'choose an input'
        clean_when.update(value=name, op='is' if when.get('op') != 'not' else 'not')
    elif kind == 'time':
        v = str(when.get('value') or '')
        if not re.match(r'^([01]\d|2[0-3]):[0-5]\d$', v):
            return None, 'the time must be HH:MM'
        clean_when.update(value=v, op='at')
    do = then.get('do')
    if do not in ACTIONS:
        return None, 'unknown action'
    clean_then = {'do': do}
    if do == 'switch':
        target = str(then.get('target') or '')
        if not re.match(r'^(io:[a-z0-9_]{1,20}|relay:[01]|vs:com\.victronenergy\.switch\.[A-Za-z0-9_.]{1,60}\|[A-Za-z0-9_]{1,40})$', target):
            return None, 'choose a switch'
        if then.get('value') not in ('on', 'off'):
            return None, 'choose on or off'
        clean_then.update(target=target, value=then['value'])
    elif do == 'heater':
        v = str(then.get('value') or '')
        if v != 'off':
            try:
                t = int(float(v))
            except ValueError:
                return None, 'the heater takes off or a temperature'
            if not 5 <= t <= 30:
                return None, 'the heater takes 5 - 30 °C'
            v = str(t)
        clean_then['value'] = v
    elif do == 'telegram':
        text = str(then.get('value') or '').strip()
        if not text or len(text) > 300:
            return None, 'write the message (up to 300 characters)'
        clean_then['value'] = text
    try:
        for_min = int(rule.get('for_min') or 0)
    except (TypeError, ValueError):
        return None, 'minutes must be a whole number'
    if not 0 <= for_min <= 1440:
        return None, 'minutes: 0 - 1440'
    rid = str(rule.get('id') or '')
    if not re.match(r'^[a-z0-9]{1,16}$', rid):
        rid = 'r%d' % (n + 1)
    name = str(rule.get('name') or '').strip()[:60]
    return {'id': rid, 'name': name, 'enabled': rule.get('enabled', True) is not False, 'when': clean_when,
            'for_min': 0 if kind == 'time' else for_min, 'then': clean_then,
            'undo': bool(rule.get('undo')) and do in ('switch', 'heater') and kind != 'time'}, None


def validate_all(rules):
    if not isinstance(rules, list) or len(rules) > MAX_RULES:
        return None, 'up to %d rules' % MAX_RULES
    out, ids = [], set()
    for i, r in enumerate(rules):
        clean, err = validate(r, i)
        if err:
            return None, 'rule %d: %s' % (i + 1, err)
        while clean['id'] in ids:
            clean['id'] = 'r%d' % (len(ids) + i + 2)
        ids.add(clean['id'])
        out.append(clean)
    return out, None


def holds(when, values, active):
    """True / False, or None when the value is unknown. An active numeric rule lets go only past the margin."""
    what = when['what']
    kind, hyst = CONDITIONS[what][2], CONDITIONS[what][3]
    if kind == 'num':
        v = values.get(what)
        if v is None:
            return None
        limit = when['value']
        if active:
            limit = limit + hyst if when['op'] == '<' else limit - hyst
        return v < limit if when['op'] == '<' else v > limit
    if kind == 'bool':
        v = values.get(what)
        return None if v is None else (v if when['op'] == 'is' else not v)
    if kind == 'input':
        v = (values.get('inputs') or {}).get(when['value'])
        return None if v is None else (v if when['op'] == 'is' else not v)
    if kind == 'time':
        return values.get('time') == when['value']
    return None


def opposite(then):
    if then['do'] == 'switch':
        return dict(then, value='off' if then['value'] == 'on' else 'on')
    if then['do'] == 'heater':
        return dict(then, value='off')
    return None


def step(rules, state, values, now):
    """One look at the van. state: {id: {'since', 'fired'}} (changed in place).
    -> [(rule, action, 'start' | 'undo')] to run now."""
    todo = []
    for r in rules:
        st = state.setdefault(r['id'], {'since': None, 'fired': False})
        if not r.get('enabled', True):
            st.update(since=None, fired=False)
            continue
        ok = holds(r['when'], values, st['fired'])
        if ok is None:
            continue                                  # unknown: keep the state as it is
        if ok:
            if st['since'] is None:
                st['since'] = now
            if not st['fired'] and now - st['since'] >= r.get('for_min', 0) * 60:
                st['fired'] = True
                todo.append((r, r['then'], 'start'))
        else:
            if st['fired'] and r.get('undo'):
                back = opposite(r['then'])
                if back:
                    todo.append((r, back, 'undo'))
            st.update(since=None, fired=False)
    for rid in [k for k in state if k not in {r['id'] for r in rules}]:
        del state[rid]
    return todo


def describe(rule, names=None):
    """The rule as a sentence, for the page and the log."""
    names = names or {}
    w, t = rule['when'], rule['then']
    label, unit = CONDITIONS[w['what']][0], CONDITIONS[w['what']][1]
    kind = CONDITIONS[w['what']][2]
    if kind == 'num':
        cond = '%s %s %s%s' % (label.lower() if w['what'] != 'co2' else label, 'below' if w['op'] == '<' else 'above',
                                ('%g' % w['value']), (' ' + unit) if unit else '')
    elif kind == 'bool':
        cond = 'the van is moving' if w['op'] == 'is' else 'the van is parked'
    elif kind == 'input':
        cond = '%s is %s' % (w['value'], 'active' if w['op'] == 'is' else 'not active')
    else:
        cond = 'it is %s' % w['value']
    if rule.get('for_min'):
        cond += ' for %d min' % rule['for_min']
    if t['do'] == 'switch':
        act = 'switch %s %s' % (names.get(t['target'], t['target'].split(':', 1)[-1]), t['value'])
    elif t['do'] == 'heater':
        act = 'heater off' if t['value'] == 'off' else 'heater to %s °C' % t['value']
    else:
        act = 'send “%s”' % t['value']
    return 'When %s → %s%s' % (cond, act, ' (and back when it is over)' if rule.get('undo') else '')
