"""
routes_updates.py: "Update all" on the Updates page, always in the same order, one thing at a time.

  1. Venus OS mods: new mods work with older firmware, so nothing stops working while the devices still wait.
  2. the I/O extension
  3. the micro sensors, one by one

The next one starts only when the one before runs its new version and answers again. A device that is not connected
is skipped; when an update fails the run stops, so never more than one device is away. The run is kept in
state/update_all.json: the mods update restarts this page's server, which then goes on with the devices.

The buttons per device follow the same order (update_blocked): the server refuses one that is not next.
"""

import json
import logging
import os
import time

from gi.repository import GLib

import microsensor_link as ms
from web_core import jsonr

log = logging.getLogger('web_ui')

TICK_S = 3
MAX_AGE_S = 3600           # an older run is not picked up again
MODS_WAIT_S = 300          # after the restart: update.sh writes its last lines
CHECK_WAIT_S = 90
AWAY_S = 60                # a device that does not answer this long is skipped


def newer(latest, installed):
    """'5.29' > '5.9'; False when one of them is not known."""
    try:
        return [int(x) for x in latest.split('.')] > [int(x) for x in installed.split('.')]
    except (AttributeError, ValueError):
        return False


def blocked(kind, running, mods_available, io_waiting):
    """Why an update of kind 'mods' | 'io' | 'ms' may not start now, or None.
    running: what is being updated already; io_waiting: the I/O extension is connected and has an update."""
    if running:
        return '%s is being updated: one at a time.' % running
    if kind != 'mods' and mods_available:
        return 'Update Venus OS mods first.'
    if kind == 'ms' and io_waiting:
        return 'Update the I/O extension first.'
    return None


ROUTES = {
    'POST /api/update_all': 'api_update_all',
    'POST /api/update_all_stop': 'api_update_all_stop',
}


class _Req(object):
    def __init__(self, query=None, form=None):
        self.query, self.form = query or {}, form or {}


class UpdateRoutes(object):
    _upd_all = None
    _upd_all_from_run = False      # the run itself calls the same routes as the buttons

    # ------------------------------------------------------------- the order, also for the buttons per device
    def mods_available(self):
        info, installed = self.update_info or {}, self.installed_version()
        return bool(installed and info.get('latest') and installed != info['latest'])

    def any_update_running(self):
        return bool(self.update_all_running() or self.update_running() or self.sender_update_running()
                    or self.ms_update_running())

    def ms_update_running(self):
        return bool((self.ms_fw_view() or {}).get('running'))

    def io_state(self):
        """(installed, latest, connected) of the I/O extension, or None without one."""
        sec = self.sender_section()
        if not sec:
            return None
        v = self.sender_device(sec)[1]
        return (v.get('/FirmwareVersion'), (getattr(self, 'sender_fw_info', None) or {}).get('latest'),
                v.get('/Hydro/LinkStatus') == 'ok')

    def update_blocked(self, kind):
        if self.update_all_running() and not self._upd_all_from_run:
            return 'Update all is running.'
        if self.join_running():
            return 'The Wi-Fi is being changed: wait until that is done.'
        running = ('Venus OS mods' if self.update_running() else 'The I/O extension' if self.sender_update_running()
                   else 'A micro sensor' if self.ms_update_running() else None)
        io_waiting = False
        if kind == 'ms' and not running and not (self.fw_job and self.fw_job['state'] == 'failed'):
            io = self.io_state()
            io_waiting = bool(io and io[2] and newer(io[1], io[0]))
        return blocked(kind, running, self.mods_available(), io_waiting)

    def update_waits(self):
        """Why each button waits, for the page: {'mods': None | reason, 'io': ..., 'ms': ...}."""
        return {k: self.update_blocked(k) for k in ('mods', 'io', 'ms')}

    # ------------------------------------------------------------- the run
    def _upd_path(self):
        return os.path.join(self.state_dir, 'update_all.json')

    def _upd_save(self):
        ms.write_json(self._upd_path(), self._upd_all)

    def update_all_running(self):
        return bool(self._upd_all and self._upd_all['state'] == 'running')

    def update_all_view(self):
        r = self._upd_all
        return r and {'state': r['state'], 'msg': r['msg'], 'done': r['done']}

    def _upd_go(self, step, msg, now):
        self._upd_all.update(step=step, msg=msg, at=now, asked=False)
        log.info('update all: %s', msg)
        self._upd_save()

    def _upd_end(self, state, msg):
        self._upd_all.update(state=state, msg=msg)
        log.info('update all: %s', msg)
        self._upd_save()
        return False

    def api_update_all(self, req):
        why = self.update_blocked('mods')
        if not why and not (self.update_info or {}).get('latest'):
            why = 'The newest version is not known yet: press Check for updates.'
        if why:
            return jsonr({'ok': False, 'error': why}, 409)
        self._upd_all = {'state': 'running', 'done': [], 'started': time.time(), 'was': self.installed_version()}
        self._upd_go('mods' if self.mods_available() else 'check', 'Venus OS mods…' if self.mods_available() else
                     'Looking for firmware…', time.time())
        GLib.timeout_add_seconds(TICK_S, self.update_all_tick)
        return jsonr({'ok': True, 'message': 'Updating: Venus OS mods, the I/O extension, then the sensors.'})

    def api_update_all_stop(self, req):
        if self.update_all_running():
            self._upd_end('stopped', 'Stopped. What is being updated now still finishes.')
        return jsonr({'ok': True, 'message': 'No further device is updated.'})

    def update_all_resume(self):
        """At the start of the server: go on with a run that the mods update interrupted."""
        r = ms.read_json(self._upd_path(), None)
        if not isinstance(r, dict) or r.get('state') not in ('running', 'done', 'failed', 'stopped'):
            return
        self._upd_all = r
        if r['state'] != 'running':
            return
        if time.time() - r.get('started', 0) > MAX_AGE_S or r.get('step') not in ('mods', 'check'):
            self._upd_end('failed', 'Interrupted. Press Update all to go on.')
            return
        r['at'] = time.time()                              # a slow download does not count for MODS_WAIT_S
        GLib.timeout_add_seconds(TICK_S, self.update_all_tick)

    def update_all_tick(self, now=None):
        if not self.update_all_running():
            return False
        self._upd_all_from_run = True
        try:
            return self._upd_step(time.time() if now is None else now)
        except Exception:                                  # noqa: BLE001
            log.exception('update all')
            return self._upd_end('failed', 'Stopped by an error: see the log of the settings page.')
        finally:
            self._upd_all_from_run = False

    def _upd_ask(self, answer, name):
        """Start one update through its own route; False (and the run ended) when it refused."""
        if answer.status == 200:
            self._upd_all['asked'] = True
            self._upd_save()
            return True
        self._upd_end('failed', '%s: %s' % (name, json.loads(answer.body.decode()).get('error') or 'not started'))
        return False

    def _upd_step(self, now):
        r = self._upd_all
        step = r['step']
        if step == 'mods':
            if not r['asked']:
                return self._upd_ask(self.api_update_run(_Req()), 'Venus OS mods')
            if self.update_running():
                return True
            if 'Update finished' in self.read_update_log() and self.installed_version() != r.get('was'):
                r['done'].append('Venus OS mods')
                self._upd_go('check', 'Looking for firmware…', now)
            elif now - r['at'] > MODS_WAIT_S:
                return self._upd_end('failed', 'Venus OS mods: the update did not finish. The devices were not touched.')
            return True
        if step == 'check':
            if not r['asked']:
                r['asked'] = True
                self.api_sender_fw(_Req({'refresh': '1'}))
                self.api_microsensor_fw(_Req({'refresh': '1'}))
                return True
            infos = [getattr(self, 'sender_fw_info', None) or {}, self.ms_fw_info or {}]
            # the drivers were just restarted: give the devices a moment to be seen again
            if now - r['at'] < 30 or (any(i.get('checking') for i in infos) and now - r['at'] < CHECK_WAIT_S):
                return True
            if any(i.get('error') or not i.get('latest') for i in infos):
                return self._upd_end('failed', 'Could not look for firmware: is the Pi online?')
            self._upd_go('io', 'I/O extension…', now)
            return True
        if step == 'io':
            if r['asked']:
                if self.sender_update_running():
                    return True
                if not self.fw_job or self.fw_job['state'] != 'done':
                    return self._upd_end('failed', 'I/O extension: not updated, it keeps its old firmware. The sensors were not touched.')
                r['done'].append('I/O extension')
            else:
                io = self.io_state()
                if io and not io[2] and now - r['at'] < AWAY_S:
                    return True                            # its driver has just been restarted too
                if io and not io[2]:
                    r['done'].append('I/O extension (not connected: skipped)')
                elif io and newer(io[1], io[0]):
                    return self._upd_ask(self.api_sender_update(_Req()), 'I/O extension')
            r['left'] = sorted(self.ms_configured())
            self._upd_next_sensor(now)
            return self.update_all_running()
        # a micro sensor
        nid = r['step']
        name = self._ms_fw_name(nid, self.ms_configured().get(nid) or {})
        if r['asked']:
            if self.ms_update_running():
                return True
            if not self.ms_fw or self.ms_fw['state'] != 'done':
                return self._upd_end('failed', '%s: not updated, it keeps its old firmware.' % name)
            r['done'].append(name)
        else:
            st = ms.read_json(ms.state_path(self.state_dir, nid), {}) or {}
            away = now - (st.get('ok_time') or 0) > AWAY_S
            if away and now - r['at'] < AWAY_S:
                return True
            if away:
                r['done'].append('%s (not connected: skipped)' % name)
            elif newer((self.ms_fw_info or {}).get('latest'), (st.get('status') or {}).get('fw')):
                return self._upd_ask(self.api_microsensor_update(_Req(form={'id': nid})), name)
        self._upd_next_sensor(now)
        return self.update_all_running()

    def _upd_next_sensor(self, now):
        r = self._upd_all
        if r['left']:
            nid = r['left'].pop(0)
            self._upd_go(nid, '%s…' % self._ms_fw_name(nid, self.ms_configured().get(nid) or {}), now)
        else:
            self._upd_end('done', 'Everything is up to date.')

    def read_update_log(self):
        try:
            with open(self.UPDATE_LOG) as f:
                return f.read()
        except OSError:
            return ''
