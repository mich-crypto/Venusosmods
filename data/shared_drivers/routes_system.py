"""
The mods page's System routes: the Pi itself (power, load, memory, storage), the driver services
(log, restart, on/off) and the reboot.

A mixin of web_ui.App: the methods use the App's state (self.bus, self.init_services(), ...).
ROUTES maps "METHOD /path" to a method name; web_ui.App.handle looks routes up here after its own.
Pure helpers (no files, no D-Bus) are module functions with a test in tests/test_routes_system.py.
"""

import os
import re
import subprocess
import time

import dbus
from gi.repository import GLib

from web_core import BUS_ITEM, decode_log, jsonr

ROUTES = {
    'GET /api/system': 'api_system',
    'GET /api/log': 'api_log',
    'POST /api/restart': 'api_restart',
    'POST /api/service': 'api_service',
    'POST /api/reboot': 'api_reboot',
}


# ------------------------------------------------------------------ pure helpers (tested)

def parse_meminfo(text):
    """/proc/meminfo -> {'total_mb', 'used_mb'} (used = total - available), None when unreadable."""
    kb = {}
    for line in (text or '').splitlines():
        k, _, v = line.partition(':')
        parts = v.split()
        if parts and parts[0].isdigit():
            kb[k.strip()] = int(parts[0])
    if 'MemTotal' not in kb:
        return None
    avail = kb.get('MemAvailable', kb.get('MemFree', 0) + kb.get('Buffers', 0) + kb.get('Cached', 0))
    return {'total_mb': kb['MemTotal'] // 1024, 'used_mb': max(0, kb['MemTotal'] - avail) // 1024}


def cpu_sample(text):
    """The 'cpu' line of /proc/stat -> (idle, total) jiffies, None when missing."""
    for line in (text or '').splitlines():
        if line.startswith('cpu '):
            n = [int(x) for x in line.split()[1:] if x.isdigit()]
            if len(n) >= 4:
                return (n[3] + (n[4] if len(n) > 4 else 0), sum(n))
    return None


def cpu_percent(prev, now):
    """Busy % between two cpu_sample()s, None without two samples."""
    if not prev or not now or now[1] <= prev[1]:
        return None
    return round(100.0 * (1 - (now[0] - prev[0]) / float(now[1] - prev[1])))


def parse_loadavg(text):
    try:
        return float((text or '').split()[0])
    except (IndexError, ValueError):
        return None


def disk_usage(st):
    """os.statvfs result -> {'total_mb', 'used_mb'}."""
    total = st.f_blocks * st.f_frsize
    free = st.f_bavail * st.f_frsize
    return {'total_mb': total // 1048576, 'used_mb': (total - free) // 1048576}


def _read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ''


class SystemRoutes(object):
    # ------------------------------------------------ the Pi's own power supply
    # A Raspberry Pi can't measure its 5 V input (a Pi 5 can), but its firmware flags when the
    # supply drops below ~4.63 V, now and since boot, and the kernel logs each time.
    THROTTLED_FILE = '/sys/devices/platform/soc/soc:firmware/get_throttled'
    HWMON_DIR = '/sys/class/hwmon'

    def _run(self, argv):
        try:
            return subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3).stdout.decode('utf-8', 'replace')
        except (OSError, subprocess.SubprocessError):
            return ''

    def pi_power(self):
        """{'now', 'since_boot', 'count', 'last_ago', 'volts', 'known'}, asked at most every 15 s."""
        hit = getattr(self, '_power', None)
        if hit and time.time() - hit[0] < 15:
            return hit[1]
        out = {'now': None, 'since_boot': None, 'count': 0, 'last_ago': None, 'volts': None, 'known': False}
        bits = None
        try:
            with open(self.THROTTLED_FILE) as f:
                bits = int(f.read().strip() or '0', 16)
        except (OSError, ValueError):
            m = re.search(r'throttled=0x([0-9a-fA-F]+)', self._run(['vcgencmd', 'get_throttled']))
            if m:
                bits = int(m.group(1), 16)
        if bits is not None:
            out.update(now=bool(bits & 0x1), since_boot=bool(bits & 0x10000), known=True)
        else:
            # rpi_volt hwmon: in0_lcrit_alarm = under-voltage now
            try:
                for d in os.listdir(self.HWMON_DIR):
                    base = os.path.join(self.HWMON_DIR, d)
                    with open(os.path.join(base, 'name')) as f:
                        if f.read().strip() != 'rpi_volt':
                            continue
                    with open(os.path.join(base, 'in0_lcrit_alarm')) as f:
                        out.update(now=f.read().strip() == '1', known=True)
            except OSError:
                pass
        # the kernel's own lines: how often, and how long ago the last one was
        stamps = [float(m) for m in re.findall(r'\[\s*(\d+\.\d+)\]\s*Under-voltage detected', self._run(['dmesg']))]
        if stamps:
            out['count'] = len(stamps)
            out['known'] = True
            out['since_boot'] = True
            try:
                with open('/proc/uptime') as f:
                    out['last_ago'] = max(0, int(float(f.read().split()[0]) - stamps[-1]))
            except (OSError, ValueError, IndexError):
                pass
        m = re.search(r'EXT5V_V\s+volt\(\d+\)=([\d.]+)V', self._run(['vcgencmd', 'pmic_read_adc', 'EXT5V_V']))   # Pi 5 only
        if m:
            out['volts'] = round(float(m.group(1)), 2)
            out['known'] = True
        self._power = (time.time(), out)
        return out

    def bluetooth_state(self):
        """'on', 'off' (adapter not powered: no sensor can be heard) or None (no BlueZ / not known).
        Asked at most every 10 s."""
        hit = getattr(self, '_bt', None)
        if hit and time.time() - hit[0] < 10:
            return hit[1]
        state = None
        try:
            obj = self.bus.get_object('org.bluez', '/org/bluez/hci0', introspect=False)
            powered = obj.Get('org.bluez.Adapter1', 'Powered', dbus_interface='org.freedesktop.DBus.Properties', timeout=2)
            state = 'on' if powered else 'off'
        except dbus.exceptions.DBusException as e:
            state = 'missing' if 'UnknownObject' in str(e) or 'ServiceUnknown' in str(e) else None
        except Exception:
            state = None
        self._bt = (time.time(), state)
        return state

    # ------------------------------------------------------------- the Pi itself (Overview › System)

    def system_status(self):
        """Load, temperature, memory, storage, uptime and model of the Pi; values None when unknown."""
        now = cpu_sample(_read('/proc/stat'))
        prev = getattr(self, '_cpu_prev', None)
        self._cpu_prev = now
        temp = _read('/sys/class/thermal/thermal_zone0/temp').strip()
        try:
            disk = disk_usage(os.statvfs('/data' if os.path.isdir('/data') else '/'))
        except OSError:
            disk = None
        try:
            up = int(float(_read('/proc/uptime').split()[0]))
        except (IndexError, ValueError):
            up = None
        return {'cpu': cpu_percent(prev, now), 'load': parse_loadavg(_read('/proc/loadavg')),
                'temp': round(int(temp) / 1000.0, 1) if temp.lstrip('-').isdigit() else None,
                'mem': parse_meminfo(_read('/proc/meminfo')), 'disk': disk, 'uptime_s': up,
                'model': _read('/proc/device-tree/model').strip('\x00 \n') or None}

    def api_system(self, req):
        out = self.system_status()
        out.update(ok=True, power=self.pi_power(), ip=self.own_ip(), venus=self.venus_version(),
                   messages=self.status_messages())
        return jsonr(out)

    # ------------------------------------------------------------- logs and services

    def api_log(self, req):
        path = self.log_file(req.query.get('service', ''))
        if not path:
            return jsonr({'ok': False, 'error': 'unknown service'}, 400)
        try:
            with open(path, 'rb') as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                f.seek(max(0, size - 24000))
                raw = f.read().decode('utf-8', 'replace')
        except OSError:
            raw = ''
        return jsonr({'ok': True, 'lines': decode_log(raw)})

    # ----------------------------------------------------------- services

    def api_restart(self, req):
        target = req.form.get('target', '')
        if target == 'serialbattery':
            path = self.serialbattery_path()
            if path and self.run_restart_script(path):
                return jsonr({'ok': True, 'message': 'dbus-serialbattery is restarting'})
            return jsonr({'ok': False, 'error': 'restart.sh not found'}, 400)
        if target not in self.init_services():
            return jsonr({'ok': False, 'error': 'unknown service'}, 400)
        if target == 'web_ui':
            GLib.timeout_add(800, self._restart_self)
            return jsonr({'ok': True, 'message': 'This page restarts in a moment'})
        if not self.restart_service(target):
            return jsonr({'ok': False, 'error': '%s is not enabled' % target}, 400)
        return jsonr({'ok': True, 'message': '%s restarted' % target})

    def rc_line(self, name):
        return '[ -e %s ] || ln -s %s %s' % (self.link(name), os.path.join(self.init_dir, name),
                                             self.link(name))

    def set_service(self, name, action):
        """Link a service into /service (and /data/rc.local, so it survives reboots) or take it out again."""
        self._states = None
        line = self.rc_line(name)
        rc = self.read_text(self.rc_local) or '#!/bin/sh\n'
        lines = [l for l in rc.split('\n') if l.strip() != line]
        was_linked = os.path.lexists(self.link(name))
        if action == 'enable':
            if not was_linked:
                os.symlink(os.path.join(self.init_dir, name), self.link(name))
            # A supervise process left over from "Turn off" still remembers "down" and would keep
            # the driver stopped: tell it to run. (If none runs, svscan starts one within 5 s, up.)
            subprocess.run(['svc', '-u', self.link(name), self.link(name) + '/log'], timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            lines = [l for l in lines if l != ''] + [line]
        else:
            if was_linked:
                # -d stop, -x let its supervise exit too, so a later "Turn on" starts fresh
                subprocess.run(['svc', '-dx', self.link(name), self.link(name) + '/log'], timeout=5)
                os.remove(self.link(name))
        with open(self.rc_local, 'w') as f:
            f.write('\n'.join(lines).rstrip('\n') + '\n')
        os.chmod(self.rc_local, 0o755)
        return was_linked

    def api_service(self, req):
        name, action = req.form.get('name', ''), req.form.get('action', '')
        if name not in self.init_services() or action not in ('enable', 'disable'):
            return jsonr({'ok': False, 'error': 'unknown service or action'}, 400)
        if name == 'web_ui' and action == 'disable':
            return jsonr({'ok': False, 'error': 'Disable this page over SSH, it cannot be '
                          'switched back on from here'}, 400)
        self.set_service(name, action)
        return jsonr({'ok': True, 'message': '%s %sd' % (name, action)})

    def api_reboot(self, req):
        try:
            self.bus.call_blocking('com.victronenergy.platform', '/Device/Reboot', BUS_ITEM, 'SetValue',
                                   'v', [dbus.Int32(1, variant_level=1)], timeout=5)
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'reboot failed: %s' % e}, 500)
        return jsonr({'ok': True, 'message': 'Rebooting...'})
