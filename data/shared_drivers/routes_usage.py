"""
The mods page's usage routes: the energy outlook on Home and the statistics in History (usage_stats.py).

A mixin of web_ui.App. record_usage() runs every minute (a GLib timer set up in web_ui.main).
"""

import logging
import os
import time

import usage_stats as us
from web_core import jsonr

log = logging.getLogger('web_ui')

ROUTES = {
    'GET /api/usage': 'api_usage',
}

SAVE_EVERY = 10            # samples between writes to the SD card


class UsageRoutes(object):
    """Mixin for web_ui.App."""
    _usage = None
    _usage_n = 0
    _usage_demo = None     # (time made, ledger)

    def usage_path(self):
        return os.path.join(self.state_dir, 'usage.json')

    def usage_ledger(self):
        if self._usage is None:
            self._usage = us.Ledger.load(self.usage_path())
        return self._usage

    def usage_now(self):
        """The dashboard data now (the same the dashboard shows)."""
        import web_ui
        return web_ui.dashboard_data(self.dashboard_services(), self.relay_settings())

    def record_usage(self, now=None):
        """Timer (60 s): one sample into the ledger. Not in demo mode: no history from made-up values."""
        if self.demo:
            return True
        try:
            s = us.sample_from_dashboard(self.usage_now())
        except Exception:                          # noqa: BLE001 - never stop the timer
            log.debug('usage sample', exc_info=True)
            return True
        if s is None:
            return True
        led = self.usage_ledger()
        led.add(int(now or time.time()), s)
        self._usage_n += 1
        if self._usage_n % SAVE_EVERY == 0:
            self.save_usage()
        return True

    def save_usage(self):
        if self._usage is None:
            return
        try:
            os.makedirs(self.state_dir, exist_ok=True)
            self._usage.save(self.usage_path())
        except OSError as e:
            log.warning('could not save the usage: %s', e)

    def api_usage(self, req):
        now = time.time()
        d = self.usage_now()
        s = us.sample_from_dashboard(d) or {}
        if self.demo:
            made, led = self._usage_demo or (0, None)
            if led is None or now - made > 600:
                led = us.demo_ledger(now, s.get('soc') or 75, s.get('fresh_l') or 57, s.get('grey_l') or 20, s.get('gas_pct') or 46)
                self._usage_demo = (now, led)
        else:
            led = self.usage_ledger()
        levels = {k: s.get(k) for k in ('fresh_l', 'fresh_cap', 'grey_l', 'grey_cap', 'gas_pct')}
        out = us.stats(led, now, levels, days=min(31, max(1, int(req.query.get('days', '14') or 14)
                                                           if str(req.query.get('days', '14')).isdigit() else 14)))
        out['outlook'] = us.outlook(led, now, s.get('soc'), s.get('w'), s.get('ttg'))
        out['ok'] = True
        out['since'] = min(led.days) if led.days else None
        return jsonr(out)
