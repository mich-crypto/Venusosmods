"""
The backup Wi-Fi (backup_wifi.py): the dashboard phone's hotspot while the van Wi-Fi is gone.

A mixin of web_ui.App. backup_tick() runs every backup_wifi.TICK_S (a GLib timer in web_ui.main):
  - keeps connman's provisioning file for the hotspot up to date (the Pi joins it by itself),
  - learns the van network, scans while on the hotspot and moves back when the van Wi-Fi is there again,
  - hands the hotspot to the I/O extension and the micro sensors ahead of time,
  - Telegram when the Pi goes onto the hotspot and back.
"""

import json
import logging
import os
import time

import dbus
from gi.repository import GLib

import backup_wifi as bw
import config_tools as ct
import microsensor_link as ms
from web_core import BUS_ITEM, jsonr

log = logging.getLogger('web_ui')

ROUTES = {
    'GET /api/backup_wifi': 'api_backup_wifi',
    'GET /api/network': 'api_network',
    'POST /api/network': 'api_network_set',
}

AP_PATH = '/Settings/Services/AccessPoint'      # Venus OS: the Pi's own access point (venus-XXXX)


def _names(text):
    try:
        return [str(x) for x in json.loads(text or '[]')]
    except (TypeError, ValueError):
        return []


class WifiRoutes(object):
    """Mixin for web_ui.App."""
    _bk = None                  # backup_wifi.new_state()
    _bk_van = None              # the learned van network
    _bk_pushed = None           # {device key: time of the last push}
    _bk_scan_at = 0
    _join = None                # the join in progress or the last one: {ssid, start, st, msg, ...}
    _shared = None              # {device key: {ssid: time sent}}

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
        return dict(bw.report(self.backup_state(), time.time()), set=bool(ssid), auto=auto)

    # ------------------------------------------------------------- the tick
    def backup_tick(self, now=None):
        try:
            self._backup_tick(time.time() if now is None else now)
        except Exception:                                  # noqa: BLE001 - never stop the timer
            log.exception('backup Wi-Fi')
        return True

    def _backup_tick(self, now):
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
        self.share_push(services, ssid, now)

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
                            'on': bool(v.get('/Hydro/WifiOnBackup')), 'ssid': v.get('/Hydro/WifiSsid') or '',
                            'ip': v.get('/Hydro/WifiIp') or '', 'ok': v.get('/Hydro/LinkStatus') == 'ok',
                            'known': _names(v.get('/Hydro/WifiKnown')), 'add': bool(v.get('/Hydro/WifiAdd'))})
        for nid, values in sorted(self.ms_configured().items()):
            st = ms.read_json(ms.state_path(self.state_dir, nid), {}) or {}
            net = (st.get('status') or {}).get('net') or {}
            out.append({'key': 'ms_' + nid, 'name': values.get('name') or (st.get('status') or {}).get('name') or nid,
                        'kind': 'ms', 'nid': nid, 'token': values.get('token'),
                        'reported': net.get('bk') if 'bk' in net else None, 'on': bool(net.get('on_bk')),
                        'ssid': net.get('ssid') or '', 'ip': net.get('ip') or st.get('address') or '', 'rssi': net.get('rssi') or None,
                        'ok': time.time() - (st.get('ok_time') or 0) < 60,
                        'known': net.get('known') or [], 'add': bool(net.get('add'))})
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

    # ------------------------------------------------------------- one Wi-Fi for every device
    def joined_networks(self):
        base = next((d for d in self.CONNMAN_DIRS if os.path.isdir(d)), None)
        path = base and os.path.join(base, bw.JOIN_NAME)
        return bw.join_read(self.read_text(path) if path and os.path.exists(path) else '')

    @staticmethod
    def wifi_open(service):
        return not service['security'] or service['security'] == ['none']

    def wifi_password(self, service, joined=None):
        """The password of a network the Pi knows ('' = open), or None when it cannot be read."""
        for n in self.joined_networks() if joined is None else joined:
            if n['ssid'] == service['name']:
                return n['password']
        if self.wifi_open(service):
            return ''
        return self.connman_passphrase(service['id'])

    def wifi_shareable(self, services):
        """[(ssid, password)] of the networks the Pi can join, the one in use first."""
        joined = self.joined_networks()
        out = []
        for n in sorted(services, key=lambda n: n['state'] not in ('ready', 'online')):
            if n.get('saved') or n['state'] in ('ready', 'online'):
                pw = self.wifi_password(n, joined)
                if pw is not None and not bw.join_error(n['name'], pw):
                    out.append((n['name'], pw))
        out += [(n['ssid'], n['password']) for n in joined if n['ssid'] not in [o[0] for o in out]]
        return out[:5]                                     # a device keeps six; one stays its own

    def device_wifi(self, d, word, ssid, pw):
        """Tell one device: word 'add' (remember it) or 'try' (go there, back when the Pi does not follow)."""
        if d['kind'] == 'io':
            return self.send_sender_command(bw.io_wifi_command(word, ssid, pw))[0]
        form = {'ssid': ssid, word: '1'}
        if pw is not None:
            form['pass'] = pw
        self.ms_job(d['nid'], 'POST', '/api/wifi', ms.form(form), token=d['token'], label='wifi ' + word)
        return True

    def share_push(self, services, backup, now):
        """Devices learn the networks the Pi knows, one per device and tick."""
        now_on = next((n for n in services if n['state'] in ('ready', 'online')), None)
        if self.join_running() or (now_on and self.wifi_open(now_on)):
            return                                         # not over an open network: anyone could read along
        self._shared = self._shared or {}
        nets = self.wifi_shareable(services)
        for d in self.backup_devices():
            if not d.get('add') or not d.get('ok'):
                continue
            sent = self._shared.setdefault(d['key'], {})
            todo = bw.share_next(d['known'] + [d['ssid']], nets, backup, sent, now)
            if todo:
                sent[todo[0]] = now
                log.info('Wi-Fi %s to %s', todo[0], d['name'])
                self.device_wifi(d, 'add', todo[0], todo[1])

    def join_running(self):
        return bool(self._join and self._join['st'] == 'trying')

    def join_start(self, ssid, password, saved, hidden, along, now=None):
        """Join a network; password None: the saved one. along: the devices go there first."""
        now = time.time() if now is None else now
        services = self.wifi_services() or []
        job = {'ssid': ssid, 'start': now, 'st': 'trying', 'msg': 'Connecting to “%s”…' % ssid, 'saved': saved,
               'prev': bw.current_network(services), 'before': self.joined_networks(), 'devices': []}
        if along:
            pw = password
            if saved:
                svc = next((n for n in services if n['name'] == ssid), None)
                pw = self.wifi_password(svc) if svc else None
            for d in self.backup_devices():
                if d.get('add') and d.get('ok') and (pw is not None or ssid in d['known']) and self.device_wifi(d, 'try', ssid, pw):
                    job['devices'].append(d['name'])
                    job.setdefault('keys', []).append(d['key'])
            if job['devices']:
                job['start'] = now + 6                     # their answer first, then the Pi leaves
                job['msg'] = 'The devices go first…'
        if not saved:
            job['file'] = bw.join_text(bw.join_put(job['before'], ssid, password, hidden))
        self._join = job
        log.info('Wi-Fi page: join %s%s', ssid, ' with ' + ', '.join(job['devices']) if job['devices'] else '')
        self.join_tick(now)
        GLib.timeout_add(2000, self.join_tick)

    def join_tick(self, now=None):
        try:
            return self._join_tick(time.time() if now is None else now)
        except Exception:                                  # noqa: BLE001
            log.exception('Wi-Fi join')
            if self._join:
                self._join.update(st='failed', msg='Not joined: see the log of the settings page.')
            return False

    def _join_tick(self, now):
        job = self._join
        if not job or job['st'] != 'trying':
            return False
        if job.get('until'):
            return self._join_devices(job, now)
        if now >= job['start'] and job.get('file') is not None:
            self.net_join_file(job.pop('file'))            # connman reads the password from it
            self.backup_scan()
        services = self.wifi_services() or []
        svc = next((n for n in services if n['name'] == job['ssid']), None)
        job['st'], job['msg'], connect = bw.join_step(job, now, svc)
        if connect:
            self.backup_connect(job['ssid'])
        if job['st'] == 'failed':
            if not job['saved']:                           # not remembered: the file as it was
                self.net_join_file(bw.join_text(job['before']))
            if job['prev'] and job['prev'] != job['ssid']:
                self.backup_connect(job['prev'])
                job['msg'] += ' Back on “%s”.' % job['prev']
            log.info('Wi-Fi page: %s', job['msg'])
        elif job['st'] == 'ok' and job['devices']:
            job.update(st='trying', until=now + bw.DEVICES_WAIT_S, msg='Connected. Waiting for: %s…' % ', '.join(job['devices']))
        return job['st'] == 'trying'

    def _join_devices(self, job, now):
        """The Pi is on the new network: are the devices that went there reachable? Many camp sites keep their guests'
        devices apart. Without the I/O extension, or without any device, the Pi goes back; the devices do so by themselves."""
        there = {d['key']: d for d in self.backup_devices() if d['ok'] and d['ssid'] == job['ssid']}
        missing = [n for k, n in zip(job['keys'], job['devices']) if k not in there]
        if job.get('leave'):                               # the devices were told to go back: now the Pi
            if now < job['leave']:
                return True
            if not job['saved']:
                self.net_join_file(bw.join_text(job['before']))
            self.backup_connect(job['prev'])
            job.update(st='failed', msg='“%s” keeps the devices apart (not reachable: %s). Back on “%s”.'
                       % (job['ssid'], ', '.join(missing) or 'I/O extension', job['prev']))
            log.info('Wi-Fi page: %s', job['msg'])
            return False
        if not missing:
            job.update(st='ok', msg='Connected to “%s”, with %s.' % (job['ssid'], ', '.join(job['devices'])))
            return False
        if now < job['until']:
            job['msg'] = 'Connected. Waiting for: %s…' % ', '.join(missing)
            return True
        back = job['prev'] and job['prev'] != job['ssid']
        if back and (not there or ('io' in job['keys'] and 'io' not in there)):
            for d in there.values():
                self.device_wifi(d, 'try', job['prev'], None)
            job['leave'] = now + 6
            job['msg'] = 'Not reachable here: %s. Going back to “%s”…' % (', '.join(missing), job['prev'])
            return True
        job.update(st='ok', msg='Connected to “%s”. Not reachable: %s.' % (job['ssid'], ', '.join(missing)))
        return False

    # ------------------------------------------------------------- the page
    def api_backup_wifi(self, req):
        ssid, _pw, auto = self.backup_conf()
        now = time.time()
        state = self.backup_state()
        has_connman = any(os.path.isdir(d) for d in self.CONNMAN_DIRS)
        rows = [{'name': 'Raspberry Pi',
                 'status': 'off' if not ssid else ('on' if state['on'] else 'ready') if has_connman else 'old'}]
        for d in self.backup_devices():
            rows.append({'name': d['name'], 'kind': d['kind'], 'status': bw.device_status(d['reported'], ssid, d['on']),
                         'ssid': ssid if d['on'] else d.get('ssid'), 'ip': d.get('ip'), 'ok': bool(d.get('ok')),
                         'rssi': d.get('rssi'), 'add': bool(d.get('add'))})
        rep = bw.report(state, now)
        return jsonr({'ok': True, 'ssid': ssid, 'auto': auto, 'van': self._bk_van, 'on': rep['on'],
                      'van_seen': rep['van_seen'], 'devices': rows})

    # ------------------------------------------------------------- Settings -> Wi-Fi
    def net_cable(self):
        """True when the Pi has a working network cable."""
        try:
            mgr = self.bus.get_object('net.connman', '/', introspect=False)
            services = mgr.GetServices(dbus_interface='net.connman.Manager', timeout=4)
        except (dbus.exceptions.DBusException, AttributeError):
            return False
        return any(str(p.get('Type', '')) == 'ethernet' and str(p.get('State', '')) in ('ready', 'online')
                   for _path, p in services)

    def net_ap(self):
        """The Venus OS access point: 1 on, 0 off, None (not known on this Venus OS)."""
        try:
            v = self.bus.call_blocking('com.victronenergy.settings', AP_PATH, BUS_ITEM, 'GetValue', '', [], timeout=2)
        except (dbus.exceptions.DBusException, AttributeError):
            return None
        try:
            return 1 if int(v) else 0
        except (TypeError, ValueError):
            return None

    def api_network(self, req):
        nets = self.wifi_services()
        ssid, _pw, auto = self.backup_conf()
        out = {'ok': True, 'available': nets is not None, 'cable': self.net_cable(), 'ap': self.net_ap(),
               'backup': ssid, 'pi': None, 'networks': [], 'join': None}
        if self._join and time.time() - self._join['start'] < 600:
            out['join'] = dict((k, self._join[k]) for k in ('ssid', 'st', 'msg'))
        for n in nets or []:
            row = {'name': n['name'], 'strength': n['strength'], 'state': n['state'], 'saved': bool(n.get('saved')),
                   'error': n.get('error') or '',      # connman: invalid-key = wrong password, connect-failed ...
                   'secure': bool(n['security']) and n['security'] != ['none']}
            if n['state'] in ('ready', 'online', 'association', 'configuration'):
                row['saved'] = True
                if out['pi'] is None and n['state'] in ('ready', 'online'):
                    out['pi'] = {'name': n['name'], 'strength': n['strength']}
            out['networks'].append(row)
        return jsonr(out)

    def api_network_set(self, req):
        f = req.form
        what = f.get('do', '')
        if what == 'scan':
            self.backup_scan()
            return jsonr({'ok': True, 'message': 'Looking for networks'})
        if what == 'ap':
            on = 1 if f.get('on') in ('1', 'yes', 'on') else 0
            try:
                self.bus.call_blocking('com.victronenergy.settings', AP_PATH, BUS_ITEM, 'SetValue', 'v',
                                       [dbus.Int32(on, variant_level=1)], timeout=4)
            except dbus.exceptions.DBusException as e:
                return jsonr({'ok': False, 'error': 'Venus OS did not take it: %s' % e}, 502)
            return jsonr({'ok': True, 'message': 'Access point ' + ('on' if on else 'off')})
        ssid = (f.get('ssid') or '').strip('\r\n')
        if what == 'join':
            saved = f.get('saved') == '1'                     # connman has its password
            pw = None if saved else f.get('password') or ''
            err = bw.join_error(ssid, pw or '')
            if err:
                return jsonr({'ok': False, 'error': err}, 400)
            if self.join_running():
                return jsonr({'ok': False, 'error': 'Still connecting to “%s”.' % self._join['ssid']}, 409)
            if self.any_update_running():
                return jsonr({'ok': False, 'error': 'An update is running: change the Wi-Fi when it is done.'}, 409)
            self.join_start(ssid, pw, saved, f.get('hidden') == '1', f.get('devices') == '1')
            return jsonr({'ok': True, 'message': 'Connecting to “%s”' % ssid})
        if what == 'forget':
            n = next((x for x in self.wifi_services() or [] if x['name'] == ssid), None)
            if n is None:
                return jsonr({'ok': False, 'error': 'no such network'}, 404)
            if n['state'] in ('ready', 'online') and not self.net_cable():
                others = [x for x in self.wifi_services() or [] if x['name'] != ssid and x.get('saved')]
                if not others and self.net_ap() != 1:
                    return jsonr({'ok': False, 'error': 'This is the Pi\'s only way in: switch the access point on '
                                  'or plug in a cable first.'}, 409)
            self._connman(n['path'], 'net.connman.Service', 'Remove')
            joined = self.joined_networks()
            if any(x['ssid'] == ssid for x in joined):
                self.net_join_file(bw.join_text([x for x in joined if x['ssid'] != ssid]))
            return jsonr({'ok': True, 'message': 'Forgot “%s”' % ssid})
        return jsonr({'ok': False, 'error': 'unknown action'}, 400)

    def net_join_file(self, text):
        """connman's provisioning file for the networks joined on the Wi-Fi page, or remove it."""
        base = next((d for d in self.CONNMAN_DIRS if os.path.isdir(d)), None)
        if base is None:
            return
        path = os.path.join(base, bw.JOIN_NAME)
        try:
            if text is None:
                if os.path.exists(path):
                    os.remove(path)
                return
            tmp = path + '.tmp'
            with open(tmp, 'w') as fh:
                fh.write(text)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except OSError as e:
            log.warning('connman Wi-Fi file: %s', e)
