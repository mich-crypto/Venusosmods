#!/usr/bin/env python3
"""
Venus OS driver for the micro sensors: one process for all [microsensor_<id>] sections of config.ini.

  air       com.victronenergy.temperature.microsensor_<id>     temperature, /Humidity, /CO2
            com.victronenergy.digitalinput.microsensor_<id>_co2 CO2 alarm input (type "CO2 alarm"): warning or
                                                                alarm while the LED is red (co2_notify)
  presence  com.victronenergy.digitalinput.microsensor_<id>     /State On while someone is there,
                                                                /Microsensor/Armed, /Intrusion, /Distance (m)
                                                                /Alarm 2 on intrusion when intrusion_alarm = yes
                                                                (the "Van alarm" device reports it anyway)

Every `interval` s: GET http://<host>/api/status?pi=1&armed=0|1 with X-Token: <token>. `armed` is the van
alarm (web_ui.py writes state/microsensor_arm.json). The answer goes to D-Bus and to
state/microsensor_<id>.json for the mods page. An intrusion seen here is also forwarded to web_ui
(POST /api/microsensor), in case the node's own push got lost.
The address: `host`, else the one the node last announced (state/microsensors_seen.json, web_ui.py).
"""
import argparse
import configparser
import json
import logging
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from gi.repository import GLib  # noqa: E402

import microsensor_link as ms  # noqa: E402
from starlink_hub import run_async  # noqa: E402
import venus_service  # noqa: E402
from venus_service import (DigitalInputDevice, TemperatureDevice, TEMPERATURE_TYPES, read_unused,  # noqa: E402
                           unused_changed)

log = logging.getLogger('microsensor')
TYPE_CO2_ALARM = 8                 # Venus OS digital input types
STATE_DIR = os.path.join(HERE, 'state')


class Node(object):
    def __init__(self, bus, section, c, web_port, state_dir=STATE_DIR):
        self.section = section
        self.id = ms.id_of_section(section)
        self.type = (c.get('type', '') or '').strip()
        self.token = (c.get('token', '') or '').strip()
        self.host = (c.get('host', '') or '').strip()
        self.name = c.get('custom_name', '') or ms.TYPE_LABEL.get(self.type, 'Micro sensor')
        self.interval = max(2, c.getint('interval', 5))
        self.timeout = c.getint('timeout', 60)
        self.co2_notify = (c.get('co2_notify', 'warning') or 'warning').strip().lower()
        self.intrusion_alarm = c.getboolean('intrusion_alarm', False)
        self.web_port = web_port
        self.state_dir = state_dir
        self.busy = False
        self.last = None
        self.last_ok = 0
        self.error = ''
        self.was_intrusion = False
        self.hist = ms.read_json(ms.hist_path(self.state_dir, self.id), []) or []
        self.hist_saved = time.time()
        self.activity = ms.read_json(ms.activity_path(self.state_dir, self.id), []) or []
        last = self.activity[-1][1] if self.activity else 'empty'
        self.act_state = {'present': last == 'seen', 'intrusion': False}
        self.devices = []
        inst = c.getint('device_instance', 60)
        conn = 'Micro sensor (Wi-Fi)'
        uid = 'microsensor_%s' % self.id
        self.uid = uid
        self.on_restart = None       # set by Driver: the parts in use changed (firmware 1.0.21)
        # parts set to "not used" on the sensor: co2, climate (air); presence, alarm (presence)
        self.unused = read_unused(uid)
        self.temp = self.co2 = self.presence = None
        if self.type == 'air' and not {'co2', 'climate'} <= self.unused:
            self.temp = TemperatureDevice(
                bus, uid, product_name='Micro sensor CO₂ (SCD40)', connection=conn,
                temperature_type=TEMPERATURE_TYPES.get(c.get('temperature_type', 'room'), TEMPERATURE_TYPES['room']),
                default_instance=inst, custom_name=self.name, timeout_s=self.timeout,
                extra_paths=('/Humidity', '/CO2', '/Microsensor/Level', '/Microsensor/Firmware'))
            self.devices.append(self.temp)
            if self.co2_notify in ('warning', 'alarm') and 'co2' not in self.unused:
                self.co2 = DigitalInputDevice(
                    bus, uid + '_co2', product_name='Micro sensor CO₂ alarm', connection=conn,
                    input_type=TYPE_CO2_ALARM, default_instance=inst + 1, custom_name=self.name + ' CO₂',
                    timeout_s=self.timeout)
                self.devices.append(self.co2)
        elif self.type == 'presence' and 'presence' not in self.unused:
            self.presence = DigitalInputDevice(
                bus, uid, product_name='Micro sensor presence (LD2410C)', connection=conn,
                default_instance=inst, custom_name=self.name, timeout_s=self.timeout,
                extra_paths=('/Microsensor/Distance', '/Microsensor/Armed', '/Microsensor/Intrusion',
                             '/Microsensor/AlarmState', '/Microsensor/Firmware'))
            self.devices.append(self.presence)

    # ------------------------------------------------------------ address and alarm state
    def address(self):
        if self.host:
            return self.host
        seen = ms.read_json(os.path.join(self.state_dir, 'microsensors_seen.json'), {}) or {}
        n = seen.get(self.id) or {}
        return n.get('ip') or ''

    def pi_info(self):
        return ms.read_json(os.path.join(self.state_dir, ms.ARM_FILE), {}) or {}

    def armed(self):
        return bool(self.pi_info().get('armed'))

    # ------------------------------------------------------------ polling
    def poll(self):
        if self.busy:
            return
        addr = self.address()
        if not addr:
            self.error = 'address unknown: is the sensor on the Wi-Fi?'
            self.save()
            return
        self.busy = True
        url = 'http://%s/api/status?pi=1' % addr
        if self.type == 'presence':
            url += '&armed=%d' % int(self.armed())
        alt = self.pi_info().get('alt')
        if self.type == 'air' and isinstance(alt, (int, float)):
            url += '&alt=%d' % int(round(alt))          # GPS altitude: the SCD40's pressure compensation
        url += ms.clock_arg(time.time())                # the sensor's clock for its own graphs (1.0.18+)
        run_async(ms.request_argv(url, token=self.token, timeout=4), self._answer, timeout=6)

    def _answer(self, rc, out):
        self.busy = False
        code, text = ms.parse_answer(rc, out)
        if code != 200:
            self.error = text if code == 0 else 'HTTP %d' % code
            log.debug('%s: %s', self.id, self.error)
            self.save()
            return
        try:
            d = json.loads(text)
        except ValueError:
            self.error = 'not a micro sensor answer'
            self.save()
            return
        if d.get('id') != self.id:
            self.error = 'another sensor answers at that address (%s)' % d.get('id')
            self.save()
            return
        if not (d.get('link') or {}).get('paired'):
            self.error = 'the sensor no longer knows this Pi (factory reset?): remove it and add it again'
        else:
            self.error = ''
        self.last, self.last_ok = d, time.time()
        self.publish(d)
        self.save()
        self.record(d)

    def publish(self, d):
        if unused_changed(self.uid, self.unused, d) and self.on_restart:
            self.on_restart()
            return
        if self.temp is not None:
            v = ms.air_values(d)
            if v is not None:
                v = ms.drop_unused(v, self.unused)
                self.temp.publish(v[0], extra=v[1])
            if self.co2 is not None and v is not None:
                self.co2.publish(ms.co2_alarm_level(d, self.co2_notify))
        if self.presence is not None:
            v = ms.presence_values(d)
            if v is not None:
                intrusion = bool(v['/Microsensor/Intrusion']) and 'alarm' not in self.unused
                self.presence.publish(2 if intrusion and self.intrusion_alarm else 0)
                for path, value in v.items():
                    self.presence[path] = value
                if intrusion and not self.was_intrusion:
                    self.forward('intrusion')
                self.was_intrusion = intrusion

    def forward(self, event):
        """Tell web_ui (the van alarm), in case the node's own push didn't arrive."""
        url = 'http://127.0.0.1:%d/api/microsensor' % self.web_port
        body = ms.form({'id': self.id, 'token': self.token, 'type': self.type, 'event': event, 'via': 'driver'})
        run_async(ms.request_argv(url, method='POST', data=body, timeout=4), lambda rc, out: None, timeout=6)

    def record(self, d, now=None):
        """7-day history for the mods page's chart; written every 5 min."""
        now = time.time() if now is None else now
        sample = ms.hist_sample(d)
        ms.hist_add(self.hist, now, sample, self.type)
        if self.type == 'presence' and ms.activity_add(self.activity, self.act_state, now, sample):
            ms.write_json(ms.activity_path(self.state_dir, self.id), self.activity)   # rare: on each change
        if now - self.hist_saved >= 300:
            self.hist_saved = now
            ms.write_json(ms.hist_path(self.state_dir, self.id), self.hist)

    def save(self):
        ms.write_json(ms.state_path(self.state_dir, self.id),
                      {'time': time.time(), 'ok_time': self.last_ok, 'error': self.error, 'status': self.last,
                       'address': self.address()})


class Driver(object):
    def __init__(self, config_path):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(config_path)
        web_port = 8088
        if parser.has_section('web'):
            try:
                web_port = parser['web'].getint('port', 8088)
            except ValueError:
                pass
        import dbus
        self.bus = dbus.SystemBus()
        self.nodes = []
        for section in parser.sections():
            if ms.id_of_section(section) is None:
                continue
            c = parser[section]
            if (c.get('enabled', 'yes') or 'yes').strip().lower() in ('no', 'false', '0', 'off'):
                continue
            try:
                node = Node(self.bus, section, c, web_port)
                node.on_restart = self.restart
                self.nodes.append(node)
                log.info('%s: %s sensor "%s"', section, c.get('type'), c.get('custom_name'))
            except Exception:
                log.exception('%s: could not be set up', section)

    def restart(self):
        """Quit; supervise starts the driver again, with the services for the parts in use."""
        log.info('Restarting: the parts in use of a sensor changed')
        GLib.idle_add(lambda: (self.loop.quit(), False)[1])

    def tick(self):
        now = time.time()
        for n in self.nodes:
            if now - getattr(n, '_polled', 0) >= n.interval - 0.2:
                n._polled = now
                n.poll()
        return True

    def check(self):
        for n in self.nodes:
            for d in n.devices:
                d.check_timeout()
        return True

    def run(self):
        venus_service.use_venus_timezone(self.bus)
        if not self.nodes:
            log.warning('no [microsensor_<id>] sections in config.ini: nothing to do')
        GLib.timeout_add_seconds(1, self.tick)
        GLib.timeout_add_seconds(10, self.check)
        loop = self.loop = GLib.MainLoop()
        import signal
        for sig in (signal.SIGTERM, signal.SIGINT):
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, lambda: (loop.quit(), False)[1])
        loop.run()


def main():
    ap = argparse.ArgumentParser(description='Venus OS driver for the micro sensors')
    ap.add_argument('--config', default=venus_service.DEFAULT_CONFIG)
    ap.add_argument('--debug', action='store_true')
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO, format='%(levelname)s %(name)s: %(message)s')
    if venus_service.VeDbusService is None:
        log.error('velib_python not found')
        sys.exit(1)
    from dbus.mainloop.glib import DBusGMainLoop
    DBusGMainLoop(set_as_default=True)
    Driver(args.config).run()


if __name__ == '__main__':
    main()
