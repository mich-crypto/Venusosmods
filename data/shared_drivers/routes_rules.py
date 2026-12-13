"""
The mods page's rules routes ("when … then …", rules.py): list and save them, and the timer that runs them.

A mixin of web_ui.App. rules_tick() runs every RULES_TICK_S (a GLib timer in web_ui.main).
"""

import json
import logging
import os
import time

import rules as rl
from web_core import jsonr

log = logging.getLogger('web_ui')

ROUTES = {
    'GET /api/rules': 'api_rules',
    'POST /api/rules': 'api_rules_save',
}

RULES_TICK_S = 30
LOG_KEEP = 50


class _Form(object):
    """A request with only a form, to reuse a route's checks."""
    def __init__(self, form):
        self.form = form


class RulesRoutes(object):
    """Mixin for web_ui.App."""
    _rules = None              # {'rules': [...], 'log': [...]}
    _rules_state = None        # {id: {'since', 'fired'}}

    def rules_path(self):
        return os.path.join(self.state_dir, 'rules.json')

    def rules_data(self):
        if self._rules is None:
            data = {}
            try:
                with open(self.rules_path()) as f:
                    data = json.load(f)
            except (OSError, ValueError):
                pass
            clean, err = rl.validate_all(data.get('rules') or [])
            self._rules = {'rules': clean or [], 'log': (data.get('log') or [])[-LOG_KEEP:]}
        return self._rules

    def rules_save(self):
        os.makedirs(self.state_dir, exist_ok=True)
        tmp = self.rules_path() + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(self._rules, f, indent=1)
        os.replace(tmp, self.rules_path())

    def rules_choices(self, d):
        return {'conditions': [{'what': k, 'label': v[0], 'unit': v[1], 'kind': v[2]} for k, v in rl.CONDITIONS.items()],
                'actions': [{'do': k, 'label': v} for k, v in rl.ACTIONS.items()],
                'targets': rl.targets_from_dashboard(d),
                'inputs': [i.get('name') for i in d.get('inputs') or [] if i.get('name')],
                'heater': d.get('truma') is not None}

    def api_rules(self, req):
        d = self.usage_now()
        data = self.rules_data()
        names = {t['id']: t['name'] for t in rl.targets_from_dashboard(d)}
        state = self._rules_state or {}
        rows = [dict(r, text=rl.describe(r, names), waiting=bool((state.get(r['id']) or {}).get('since')) and not (state.get(r['id']) or {}).get('fired'),
                     active=bool((state.get(r['id']) or {}).get('fired'))) for r in data['rules']]
        return jsonr({'ok': True, 'rules': rows, 'log': list(reversed(data['log'][-20:])), 'choices': self.rules_choices(d),
                      'values': rl.values_from_dashboard(d)})

    def api_rules_save(self, req):
        try:
            rules = json.loads(req.form.get('rules', ''))
        except ValueError:
            return jsonr({'ok': False, 'error': 'not a list of rules'}, 400)
        clean, err = rl.validate_all(rules)
        if err:
            return jsonr({'ok': False, 'error': err}, 400)
        data = self.rules_data()
        data['rules'] = clean
        try:
            self.rules_save()
        except OSError as e:
            return jsonr({'ok': False, 'error': 'could not save: %s' % e}, 500)
        return jsonr({'ok': True, 'rules': clean, 'message': 'Saved %d rule%s' % (len(clean), '' if len(clean) == 1 else 's')})

    # ------------------------------------------------ running them

    def rules_tick(self, now=None):
        """Timer: look at the van, run what the rules say. Not in demo mode (the van is made up)."""
        if self.demo:
            return True
        try:
            data = self.rules_data()
            if not data['rules']:
                return True
            if self._rules_state is None:
                self._rules_state = {}
            d = self.usage_now()
            now = now or time.time()
            names = {t['id']: t['name'] for t in rl.targets_from_dashboard(d)}
            for rule, action, why in rl.step(data['rules'], self._rules_state, rl.values_from_dashboard(d, now), now):
                ok, msg = self.rule_run(action)
                text = rl.describe(rule, names) if why == 'start' else 'Over: ' + rl.describe(rule, names)
                data['log'].append({'t': int(now), 'id': rule['id'], 'text': text, 'ok': ok, 'msg': msg})
                log.info('rule %s (%s): %s%s', rule['id'], why, 'done' if ok else 'FAILED ', '' if ok else msg)
            if len(data['log']) > LOG_KEEP:
                del data['log'][:-LOG_KEEP]
            self.rules_save()
        except Exception:                                   # noqa: BLE001 - never stop the timer
            log.exception('rules failed')
        return True

    def rule_run(self, action):
        """Run one action: (ok, message)."""
        do = action['do']
        if do == 'switch':
            target, raw = action['target'], '1' if action['value'] == 'on' else '0'
            if target.startswith('io:'):
                r = self.api_ioboard_set(_Form({'output': target[3:], 'value': raw}))
            elif target.startswith('relay:'):
                r = self._dashboard_switch('relay', 'relay', target[6:], raw)
            else:
                service, _, output = target[3:].partition('|')
                r = self._dashboard_switch('switch', service, output, raw)
            return r.status == 200, '' if r.status == 200 else json.loads(r.body).get('error', '')
        if do == 'heater':
            cmd = 'truma set heat=off' if action['value'] == 'off' else 'truma set heat=on room=%s' % action['value']
            ok, error, _ = self.send_sender_command(cmd)
            return ok, error or ''
        if do == 'telegram':
            self._notify_record('🤖 ' + action['value'])
            sent = self._notify_send('rule:%d' % int(time.time()), '🤖 ' + action['value'], 0)
            return True, '' if sent else 'Telegram is not set up'
        return False, 'unknown action'
