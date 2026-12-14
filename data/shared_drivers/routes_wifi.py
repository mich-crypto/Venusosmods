"""
The backup Wi-Fi (backup_wifi.py): the dashboard phone's hotspot while the van Wi-Fi is gone.

A mixin of web_ui.App. backup_tick() runs every backup_wifi.TICK_S (a GLib timer in web_ui.main):
  - keeps connman's provisioning file for the hotspot up to date (the Pi joins it by itself),
  - learns the van network, scans while on the hotspot and moves back when the van Wi-Fi is there again,
  - hands the hotspot to the I/O extension and the micro sensors ahead of time,
  - Telegram when the Pi goes onto the hotspot and back.
"""

import logging
import os
import time

import dbus

import backup_wifi as bw
import config_tools as ct
import microsensor_link as ms
from web_core import jsonr

log = logging.getLogger('web_ui')

ROUTES = {
    'GET /api/backup_wifi': 'api_backup_wifi',
}


class WifiRoutes(object):
    """Mixin for web_ui.App."""
    _bk = None                  # backup_wifi.new_state()
    _bk_van = None              # the learned van network
    _bk_pushed = None           # {device key: time of the last push}
    _bk_scan_at = 0

    def backup_conf(self):
        """(ssid, password, auto) from [backup_wifi] in config.ini."""
        try:
            sec = ct.parse_ini(self.read_text(self.driver_config) or '').get('backup_wifi', {})
        except Exception:                                  # noqa: BLE001 - a broken file shows elsewhere
            sec = {}
        return ((sec.get('ssid') or '').strip(), sec.get('password') or '',
                (sec.get('auto') or 'yes').lower() in ct.TRUE)

    def backup_state(self):
        if self._bk is None:
            self._bk = bw.new_state()
            self._bk_pushed = {}
            self._bk_van = (self.read_text(os.path.join(self.state_dir, 'wifi_van')) or '').strip() or None
        return self._bk

    def backup_report(self):
        """For /api/state (no login needed: flags only)."""
        ssid, _pw, auto = self.backup_conf()
        if self.demo:
            return {'set': True, 'auto': True, 'on': False, 'van_seen': False, 'since': None}
        return dict(bw.report(self.backup_state(), time.time()), set=bool(ssid), auto=auto)

    # ------------------------------------------------------------- the tick
    def backup_tick(self, now=None):
        try:
            self._backup_tick(time.time() if now is None else now)
        except Exception:                                  # noqa: BLE001 - never stop the timer
            log.exception('backup Wi-Fi')
        return True

    def _backup_tick(self, now):
        if self.demo:
            return
        ssid, pw, _auto = self.backup_conf()
        state = self.backup_state()
        self.backup_connman_file(bw.connman_config(ssid, pw))
        services = self.wifi_services()
        if services is None:
            return                                         # no connman: a Pi on cable only
        current = bw.current_network(services)
        van = bw.learn_van(current, ssid, self._bk_van)
        if van != self._bk_van:
            self._bk_van = van
            self.backup_write_state('wifi_van', van or '')
        for action in bw.pi_step(state, now, current, van, ssid, [n['name'] for n in services]):
            if action == 'gone':
                log.info('van Wi-Fi gone: the Pi is on the hotspot %s', ssid)
                self._notify_send('wifi_backup', 'Van Wi-Fi gone · on the phone hotspot', 0)
            elif action == 'back':
                log.info('the Pi is back on %s', current)
                self._notify_send('wifi_backup', 'Back on the van Wi-Fi', 0)
            elif action == 'connect_van':
                self.backup_connect(van)
        if state['on'] and now - self._bk_scan_at >= 60:
            self._bk_scan_at = now
            self.backup_scan()                             # connman does not scan by itself while connected
        self.backup_push(ssid, pw, now)

    def backup_write_state(self, name, text):
        try:
            os.makedirs(self.state_dir, exist_ok=True)
            with open(os.path.join(self.state_dir, name), 'w') as f:
                f.write(text + '\n')
        except OSError:
            pass

    def backup_connman_file(self, text):
        """Write (or remove) connman's provisioning file; only when it changes."""
        base = next((d for d in self.CONNMAN_DIRS if os.path.isdir(d)), None)
        if base is None:
            return
        path = os.path.join(base, bw.CONF_NAME)
        old = self.read_text(path) if os.path.exists(path) else None
        if text == old:
            return
        try:
            if text is None:
                os.remove(path)
            else:
                tmp = path + '.tmp'
                with open(tmp, 'w') as f:
                    f.write(text)
                os.chmod(tmp, 0o600)
                os.replace(tmp, path)
            log.info('connman backup Wi-Fi file %s', 'removed' if text is None else 'written')
        except OSError as e:
            log.warning('connman backup Wi-Fi file: %s', e)

    def _connman(self, path, iface, method):
        try:
            obj = self.bus.get_object('net.connman', path, introspect=False)
            getattr(obj, method)(dbus_interface=iface, timeout=60,
                                 reply_handler=lambda *a: None,
                                 error_handler=lambda e: log.info('connman %s: %s', method, e))
        except dbus.exceptions.DBusException as e:
            log.info('connman %s: %s', method, e)

    def backup_scan(self):
        self._connman('/net/connman/technology/wifi', 'net.connman.Technology', 'Scan')

    def backup_connect(self, name):
        try:
            mgr = self.bus.get_object('net.connman', '/', introspect=False)
            services = mgr.GetServices(dbus_interface='net.connman.Manager', timeout=4)
        except dbus.exceptions.DBusException:
            return
        path = next((p for p, props in services if str(props.get('Name', '')) == name
                     and str(props.get('Type', '')) == 'wifi'), None)
        if path:
            log.info('van Wi-Fi %s is back: moving the Pi over', name)
            self._connman(path, 'net.connman.Service', 'Connect')

    # ------------------------------------------------------------- the devices
    def backup_devices(self):
        """[{key, name, kind, reported, on, nid, token}] of the I/O extension and the micro sensors."""
        out = []
        sec = self.sender_section()
        if sec:
            try:
                v = self.dbus_dump('com.victronenergy.tank.%s' % (sec.get('service') or 'esp32_hydro'))
            except dbus.exceptions.DBusException:
                v = {}
            if v.get('/Hydro/LinkStatus') == 'ok' or v.get('/FirmwareVersion'):
                out.append({'key': 'io', 'name': 'I/O extension', 'kind': 'io', 'reported': v.get('/Hydro/WifiBackup'),
                            'on': bool(v.get('/Hydro/WifiOnBackup'))})
        for nid, values in sorted(self.ms_configured().items()):
            st = ms.read_json(ms.state_path(self.state_dir, nid), {}) or {}
            net = (st.get('status') or {}).get('net') or {}
            out.append({'key': 'ms_' + nid, 'name': values.get('name') or (st.get('status') or {}).get('name') or nid,
                        'kind': 'ms', 'nid': nid, 'token': values.get('token'),
                        'reported': net.get('bk') if 'bk' in net else None, 'on': bool(net.get('on_bk'))})
        return out

    def backup_push(self, ssid, pw, now):
        for d in self.backup_devices():
            if not bw.needs_push(d['reported'], ssid, self._bk_pushed.get(d['key']), now):
                continue
            self._bk_pushed[d['key']] = now
            log.info('backup Wi-Fi to %s', d['name'])
            if d['kind'] == 'io':
                self.send_sender_command(bw.io_command(ssid, pw))
            else:
                self.ms_job(d['nid'], 'POST', '/api/cmd', ms.form({'c': 'backup', 'ssid': ssid, 'pass': pw if ssid else ''}),
                            token=d['token'], label='backup')

    # ------------------------------------------------------------- the page
    def api_backup_wifi(self, req):
        ssid, _pw, auto = self.backup_conf()
        now = time.time()
        if self.demo:
            ssid = ssid or 'Van phone'
            rows = [{'name': 'Raspberry Pi', 'status': 'ready'}, {'name': 'I/O extension', 'status': 'ready'},
                    {'name': 'Air sensor', 'status': 'ready'}, {'name': 'Presence sensor', 'status': 'old'}]
            return jsonr({'ok': True, 'ssid': ssid, 'auto': True, 'van': 'Starlink', 'on': False, 'devices': rows})
        state = self.backup_state()
        has_connman = any(os.path.isdir(d) for d in self.CONNMAN_DIRS)
        rows = [{'name': 'Raspberry Pi',
                 'status': 'off' if not ssid else ('on' if state['on'] else 'ready') if has_connman else 'old'}]
        for d in self.backup_devices():
            rows.append({'name': d['name'], 'status': bw.device_status(d['reported'], ssid, d['on'])})
        rep = bw.report(state, now)
        return jsonr({'ok': True, 'ssid': ssid, 'auto': auto, 'van': self._bk_van, 'on': rep['on'],
                      'van_seen': rep['van_seen'], 'devices': rows})
