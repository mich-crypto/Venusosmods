#!/usr/bin/env python3
"""
Venus OS driver for the I/O extension: the self-built ESP32-S3 with the fresh water tank's
hydrostatic sensor, the grey water tank's rods, temperature probes and the heater
(firmware/io_board). All filtering and volume calculation happens on
the ESP32; this side only reads it over the Wi-Fi network and publishes (no Bluetooth since 2.37).

Publishes com.victronenergy.tank.<service> and, with DS18B20 probes fitted,
com.victronenergy.temperature.<service>_temp (probe 1, temperature_service = yes)
and <service>_temp2 (probe 2, temperature2_service = yes), each with its own
name (the tank's own /Temperature path is only shown by the GUI for Mopeka tanks).
With grey_tank = yes also com.victronenergy.tank.<service>_grey: the grey water
tank's rod sender on the same board, as waste water.
"""

import json
import logging
import os
import re
import time

import esp32_hydro_protocol as proto
import esp32_wifi_link as wifilink
import rawlog
from security import write_phone
import truma_heater
import truma_job
from gi.repository import GLib
from venus_service import monotonic_s, read_unused, shared_pins, unused_changed
from venus_service import (BleDriver, DigitalInputDevice, TankDevice, TemperatureDevice, interpolate, parse_table,
                           FLUID_FRESH_WATER, FLUID_WASTE_WATER, TEMPERATURE_TYPES)

log = logging.getLogger('esp32_hydro')


def parse_levels(text):
    """'25, 50, 75, 100' -> [25.0, 50.0, 75.0, 100.0]: the level each rod stands for, lowest first."""
    out = []
    for part in re.split(r'[,;\s]+', text or ''):
        if part:
            try:
                out.append(max(0.0, min(100.0, float(part.rstrip('%')))))
            except ValueError:
                return []
    return out


class GreyTank(object):
    """The grey water tank: a rod sender (a common rod and 1 to 4 level rods) read by the same ESP32.
    Each wet rod stands for a level (grey_levels, else equal steps); an optional alarm in Venus OS
    when it reaches grey_alarm_pct."""

    def __init__(self, bus, config, uid, connection, timeout):
        self.name = config.get('grey_name', '') or 'Grey water'
        self.capacity_l = config.getfloat('grey_capacity_l', 0.0)
        self.levels = parse_levels(config.get('grey_levels', ''))
        self.tank = TankDevice(
            bus, uid + '_grey', product_name='I/O Extension Grey Water Tank', connection=connection,
            fluid_type=FLUID_WASTE_WATER, capacity_l=self.capacity_l or None,
            default_instance=config.getint('grey_instance', 23), custom_name=self.name, timeout_s=timeout,
            extra_paths=('/Grey/Rods', '/Grey/Wet', '/Grey/Mask', '/Grey/Fault', '/Grey/ThresholdMv', '/Grey/RodMv'))
        self.devices = [self.tank]
        self.alarm = None
        self._alarm_on = False
        self._last = None
        if config.getboolean('grey_alarm', True):
            self.alarm_pct = config.getfloat('grey_alarm_pct', 100.0)
            self.alarm = DigitalInputDevice(
                bus, uid + '_greyfull', product_name='Grey water tank full alarm', connection=connection,
                default_instance=config.getint('grey_alarm_instance', 28),
                custom_name='%s full' % self.name, timeout_s=timeout)
            self.devices.append(self.alarm)

    def level_of(self, wet, rods):
        """Level in % with `wet` rods wet (counted by the highest wet one)."""
        if wet <= 0:
            return 0.0
        levels = self.levels if len(self.levels) >= rods else [100.0 * (i + 1) / rods for i in range(rods)]
        return levels[min(wet, rods) - 1]

    def publish(self, mask, rods, fault):
        mask, rods = int(mask or 0) & 0x0F, max(1, min(4, int(rods or 4)))
        wet = mask.bit_length()
        level = self.level_of(wet, rods)
        if (mask, rods, bool(fault)) != self._last:
            if fault:
                log.warning('grey tank: a wet rod above a dry one (rods %s): a rod is dirty or a wire is broken', bin(mask))
            else:
                log.info('grey tank: %d of %d rods wet, %.0f %%', wet, rods, level)
            self._last = (mask, rods, bool(fault))
        self.tank.publish(
            level=level, capacity_m3=self.capacity_l / 1000.0 if self.capacity_l else None,
            raw_value=wet, raw_unit='rods',
            extra={'/Grey/Rods': rods, '/Grey/Wet': wet, '/Grey/Mask': mask, '/Grey/Fault': int(bool(fault))})
        self._alarm_check(level)

    def _alarm_check(self, level):
        if self.alarm is None:
            return
        on = level >= self.alarm_pct
        if on != self._alarm_on:
            self._alarm_on = on
            (log.warning if on else log.info)('grey tank %s: %.0f %%', 'full alarm' if on else 'alarm cleared', level)
        self.alarm.publish(2 if on else 0, ('%s: %.0f %% - empty the grey water tank' % (self.name, level))
                           if on else '%s full' % self.name)

    def from_status(self, g):
        """The "grey" object of the sensor's /api/status."""
        if isinstance(g, dict) and g.get('rods'):
            self.publish(g.get('mask'), g.get('rods'), g.get('fault'))
            # over Wi-Fi only: the wet threshold and each rod's voltage (to set the threshold on the mods page)
            if isinstance(g.get('thr'), int):
                self.tank['/Grey/ThresholdMv'] = g['thr']
            if isinstance(g.get('mv'), list):
                self.tank['/Grey/RodMv'] = ','.join(str(int(x)) for x in g['mv'] if isinstance(x, (int, float)))

    def from_live(self, d):
        """The live reading ('g' mask, 'gr' rods, 'gf' fault)."""
        if d.get('g') is not None and d.get('gr'):
            self.publish(d.get('g'), d.get('gr'), d.get('gf'))


class Esp32HydroDriver(BleDriver):
    DEFAULT_SECTION = 'esp32_hydro'
    USES_SCANNER = False             # the board is read over the Wi-Fi network only

    def __init__(self, section, config):
        super(Esp32HydroDriver, self).__init__(section, config)
        # Calibration done on the settings page (height_mm:litres pairs) replaces the sender's own table
        table = config.get('level_table', '').strip()
        self.level_table = parse_table(table) if table else None
        self.capacity_l = config.getfloat('capacity_l', 0.0) or (self.level_table[-1][1] if self.level_table else 0.0)
        uid = config.get('service', 'esp32_hydro')
        self.uid = uid
        # parts set to "not used" on the board (5.26): grey, water (probe 1), climate (probe 2), truma, fresh.
        # The fresh tank service stays (it carries the link to the board) but shows no level while not used.
        self.unused = read_unused(uid)
        connection = 'Wi-Fi'
        timeout = config.getint('timeout', 120)   # the board is read every 2 s

        self.tank = TankDevice(
            self.bus, uid, product_name='I/O Extension Fresh Water Tank',
            connection=connection,
            fluid_type=config.getint('fluid_type', FLUID_FRESH_WATER),
            default_instance=config.getint('device_instance', 20),
            custom_name=config.get('custom_name', ''),
            timeout_s=timeout,
            extra_paths=('/Hydro/HeightMm', '/Hydro/Filling', '/Hydro/Draining',
                         '/Hydro/Sloshing', '/Hydro/Fault', '/Hydro/Temperature2',
                         '/Hydro/Unused',      # the board's parts that are not used, as a JSON list (5.26+)
                         # the board's state from its check-in
                         '/Hydro/WifiMode', '/Hydro/AccessPoint', '/Hydro/WifiIp',
                         '/Hydro/WifiSsid', '/Hydro/WifiKnown', '/Hydro/Uptime', '/Hydro/Board', '/Hydro/PinSet',
                         '/Hydro/WifiBackup', '/Hydro/WifiOnBackup',   # the phone hotspot (5.12+): name, 1 = on it now
                         '/Hydro/Bluetooth',   # the board's own Bluetooth (the iPhone alarm): 1 on, 0 off, None not known
                         '/Hydro/Truma',   # the heater's last status as JSON, for the settings page
                         '/Hydro/Transport',   # always 'wifi' (2.37+: no Bluetooth link)
                         '/Hydro/ReadTime',    # last reading over Wi-Fi (unix time): the connection light
                         '/Hydro/LinkStatus', '/Hydro/LinkTime', '/Hydro/TempNames', '/Hydro/Mac',
                         # live view: the raw reading
                         '/Hydro/Signal', '/Hydro/SignalUnit', '/Hydro/RawHeightMm',
                         '/Hydro/LiveHeightMm', '/Hydro/LiveLitres', '/Hydro/LiveTime',
                         # firmware update: the page's command, the sensor's answer and last error
                         '/Hydro/CommandResult', '/Hydro/FwError', '/Hydro/OtaProgress', '/Hydro/WifiError',
                         '/Hydro/WifiAdd', '/Hydro/WifiJoin'),   # the last "wifi join": {s, st: trying|ok|failed, m} as JSON (5.28+)
            setup=self._writable_paths)
        self.devices.append(self.tank)
        self.raw = rawlog.RawLog('water')
        self.link_log = rawlog.RawLog('link')    # Debug -> Raw data -> Link: every exchange, step by step
        self.truma_log = rawlog.RawLog('truma')  # Heater -> Settings: what the heater reports over the LIN bus
        self._truma_last = (None, 0.0)
        self._truma_ok_at = None                 # when the board last said lin "ok" (a short gap is not a loss)
        self._truma_follow_until = 0
        self._tx_at = 0
        self._live_n = 0
        self.stats = self._new_stats()
        self._cmd_tries = 0

        # Check-in over the Wi-Fi network every link_interval s: firmware, Wi-Fi state, the board's log
        self.link = config.getboolean('link', True)
        self.link_interval = max(30, min(60, config.getint('link_interval', 60)))
        self.sender_password = config.get('sender_password', 'watertank') or 'watertank'
        self.gatt = None
        self._collector = None
        self._expected = 0
        self._mode = None              # what the running exchange is: checkin | live | stop
        self._link_quiet_until = 0     # the board downloads its firmware: leave it alone meanwhile
        self._command = None           # waiting to be sent to the sensor
        self._last_cmd = ''
        self.ota = None                # a firmware upload over Wi-Fi, see _wifi_upload
        self.live_until = 0            # monotonic end of the live view (0 = off)
        self._live_fails = 0
        self._live_pause_until = 0
        self._last_adv = None          # monotonic time of the board's last answer
        self._last_temp = None         # probe 1, from the last reading

        self.temp = None if 'water' in self.unused else self._temperature(config, uid, connection, timeout, '', 20, 'Temperature 1')
        self.temp2 = None if 'climate' in self.unused else self._temperature(config, uid, connection, timeout, '2', 21, 'Temperature 2')
        self.tank['/Hydro/Unused'] = json.dumps(sorted(self.unused))

        # The board on the Wi-Fi network: the address it reported last, else the setting, else its mDNS name;
        # when that stops answering, the others in turn and the board's own hello (firmware 5.29+). An old connection = bluetooth / auto setting is read as Wi-Fi.
        self.conn_mode = 'wifi'
        if config.get('connection', 'wifi').strip().lower() != 'wifi':
            log.info('connection = %s: the I/O extension is read over Wi-Fi only now', config.get('connection'))
        self.ip_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'state', '%s.ip' % uid)
        # sensor_host in config.ini is only where to look first: the board may get another address (2.38)
        self._first_host = config.get('sensor_host', '').strip()
        self.sensor_host = self._saved_ip() or self._first_host or 'watertank.local'
        self._wifi_ok = None
        self._wifi_fails = 0
        self._wifi_raw = (None, 0)       # the last reading written to the water log over Wi-Fi, and when
        self.poller = None
        self._wclient = None
        self.tank['/Hydro/Transport'] = 'wifi'
        self.tank['/Hydro/Mac'] = 'Wi-Fi %s' % self.sensor_host

        # Frost alarm in Venus OS: water in the tank and the water temperature at or below the limit
        self.frost = None
        if config.getboolean('frost_alarm', True) and not {'fresh', 'water'} & self.unused:
            self.frost_c = config.getfloat('frost_alarm_c', 3.0)
            self.frost_min_l = config.getfloat('frost_alarm_min_l', 2.0)
            self.frost_probe = 2 if config.get('frost_alarm_probe', '1').strip() == '2' else 1
            self.frost_name = config.get('custom_name', '') or 'Water tank'
            self._frost_on = False
            self.frost = DigitalInputDevice(
                self.bus, uid + '_frost', product_name='Water tank frost alarm', connection=connection,
                default_instance=config.getint('frost_instance', 27),
                custom_name='%s frost' % self.frost_name, timeout_s=timeout)
            self.devices.append(self.frost)

        # Grey water tank: a rod sender on the same I/O extension (docs/io-extension/wiring.md)
        self.grey = None
        if config.getboolean('grey_tank', False) and 'grey' not in self.unused:
            self.grey = GreyTank(self.bus, config, uid, connection, timeout)
            self.devices.extend(self.grey.devices)

        # Truma heater through the same I/O extension (LIN bus; docs/io-extension/truma.md)
        self.heater = None
        if config.getboolean('heater', False) and 'truma' not in self.unused:
            self.heater = truma_heater.TrumaHeater(self.bus, config, uid, connection, timeout, self._heater_send)
            self.devices.extend(self.heater.devices)

    def _temperature(self, config, uid, connection, timeout, n, instance, name):
        """Probe 1 uses temperature_*, probe 2 temperature2_* in config.ini."""
        if not config.getboolean('temperature%s_service' % n, False):
            return None
        dev = TemperatureDevice(
            self.bus, uid + '_temp' + n, product_name='I/O Extension Temperature ' + (n or '1'),
            connection=connection,
            temperature_type=TEMPERATURE_TYPES[config.get('temperature%s_type' % n, 'generic')],
            default_instance=config.getint('temperature%s_instance' % n, instance),
            custom_name=config.get('temperature%s_name' % n, name),
            timeout_s=timeout)
        self.devices.append(dev)
        return dev

    # ------------------------------------------------------- the link (Wi-Fi network)

    GAP_S = 30          # a longer pause between two readings counts as a gap (hourly stats)
    WIFI_FAILS = 3      # after this many unanswered requests the board's other addresses are tried

    transport = 'wifi'  # the only way since 2.37 (/Hydro/Transport stays for the pages)

    def _reachable(self):
        return bool(self.sensor_host)

    def _start_poller(self):
        if self.poller is None and self.sensor_host:
            self.link_log.write('wifi', 'reading the I/O extension over the Wi-Fi network at %s' % self.sensor_host)
            self.poller = wifilink.StatusPoller(self.sensor_host, self.WIFI_READ_S, self._on_wifi_status, self._on_wifi_error)
            self.poller.start(GLib)

    def _set_host(self, ip):
        """The sensor reported its address: use it from now on."""
        if not ip or ip == self.sensor_host:
            return
        self._use_host(ip)

    def _use_host(self, ip):
        self.link_log.write('wifi', 'sensor address is now %s' % ip)
        self.sensor_host = ip
        if self.poller is not None:
            self.poller.host = ip
        if self._wclient is not None:
            self._wclient.host = ip
        self._start_poller()

    def _frost_check(self, litres, temps):
        """Alarm while there is water in the tank and it is at or below the limit; off again 1 C above it
        (or when the tank is empty), so it doesn't flap."""
        if self.frost is None:
            return
        t = temps.get(self.frost_probe)
        if t is None or litres is None:
            return
        if not self._frost_on and litres > self.frost_min_l and t <= self.frost_c:
            self._frost_on = True
            log.warning('frost alarm: water %.1f C with %.0f L in the tank', t, litres)
        elif self._frost_on and (t > self.frost_c + 1 or litres <= self.frost_min_l):
            self._frost_on = False
            log.info('frost alarm cleared: water %.1f C, %.0f L', t, litres)
        self.frost.publish(2 if self._frost_on else 0,
                           ('%s: water %.1f °C with %.0f L - risk of freezing' % (self.frost_name, t, litres))
                           if self._frost_on else '%s frost' % self.frost_name)

    def _saved_ip(self):
        try:
            with open(self.ip_file) as f:
                return f.read().strip()
        except OSError:
            return ''

    def start(self):
        self._start_poller()
        if self.link:
            self._notices = wifilink.NoticeListener(wifilink.NOTICE_PORT_WATER, 'water', lambda: self.sensor_host,
                                                    self.on_truma_notice)
            self._notices.on_hello = self._on_hello
            self._notices.start(GLib)
        if self.link:
            self.tank['/Hydro/LinkStatus'] = 'waiting for the I/O extension at %s' % self.sensor_host
            GLib.timeout_add_seconds(5, self._first_link)

    def _on_hello(self, ip):
        """The board says where it is (UDP, only while nobody reads it): taken when ours does not answer."""
        if self._wifi_ok is not True and ip != self.sensor_host:
            self._use_host(ip)

    def _heater_send(self, cmd):
        """A heater change from Venus OS: to the sensor at once."""
        return self._on_command_set('/Hydro/Command', cmd)

    def _first_link(self):
        self._link_tick()
        GLib.timeout_add_seconds(self.link_interval, self._link_tick)
        GLib.timeout_add_seconds(3600, self._log_stats)
        return False

    def _writable_paths(self, svc):
        svc.add_path('/Hydro/Live', 0, writeable=True, onchangecallback=self._on_live_set)
        svc.add_path('/Hydro/Command', '', writeable=True, onchangecallback=self._on_command_set)

    # A command from the settings page for the board (the firmware update: "fwget <url>", "ota <file>").
    def _on_command_set(self, path, value):
        cmd = str(value or '').strip()
        if not cmd or not self._reachable():
            return False
        if cmd == 'ota cancel':                # from the page: forget the upload (the board drops an unfinished file)
            self.ota = None
            self.tank['/Hydro/OtaProgress'] = None
            self.tank['/Hydro/CommandResult'] = 'error ota: cancelled'
            return True
        if cmd.startswith('ota '):
            return self._ota_start(cmd[4:].strip())
        self._command = cmd
        self.tank['/Hydro/CommandResult'] = None
        GLib.timeout_add(0, self._send_command)
        return True

    def _send_command(self):
        if self.gatt is not None and self.gatt.busy:
            GLib.timeout_add(1000, self._send_command)    # a check-in or live reading is running
            return False
        cmd, self._command = self._command, None
        if cmd:
            self._last_cmd = cmd
            self._send('command', self._auth() + [b'C' + cmd.encode('utf-8')])
        return False

    # ---------------------------------------------------- firmware over Wi-Fi
    def _ota_start(self, path):
        if self.ota:
            return False
        return self._wifi_upload(path)

    def _auth(self):
        """The login frames: PIN(s) from [web] (changes, firmware 5.1+), then the sender password."""
        return proto.auth_frames(self.sender_password, shared_pins())

    def _client(self):
        """The client for the exchanges with the board (HTTP over the Wi-Fi network)."""
        if self._wclient is None:
            self._wclient = wifilink.WifiClient(self.sensor_host, self._on_link_notify, pins=shared_pins)
            self._wclient.trace = self._trace
        self.gatt = self._wclient
        return self.gatt

    # ------------------------------------------------------------ debug log
    def _quiet_live(self):
        return self._mode == 'live' and self._live_n % 20 != 1     # a live poll every 0.5 s: log every 20th

    def _trace(self, text):
        if self._quiet_live() and not ('fail' in text or 'error' in text or 'disconnected' in text):
            return
        self.link_log.write('step', '%s %s' % (self._mode or '-', text))

    @staticmethod
    def _new_stats():
        return {'wifi': 0, 'gaps': 0, 'longest_gap': 0, 'ok': {}, 'failed': {}}

    def _log_stats(self):
        """One line an hour: how the link did (for long-term tests)."""
        st, self.stats = self.stats, self._new_stats()
        ex = ', '.join('%s %d ok / %d failed' % (m, st['ok'].get(m, 0), st['failed'].get(m, 0))
                       for m in sorted(set(st['ok']) | set(st['failed']))) or 'no exchanges'
        self.link_log.write('stats', 'last hour: %d readings over Wi-Fi (every 2 s: ~1800), %d gaps over %d s (longest %d s), %s'
                            % (st['wifi'], st['gaps'], self.GAP_S, st['longest_gap'], ex))
        return True

    @staticmethod
    def frames_text(frames):
        """What was sent, without passwords."""
        out = []
        for f in frames:
            t = f[1:].decode('utf-8', 'replace')
            if t.startswith('auth '):
                t = 'auth ***'
            elif t.startswith('wifi pass'):
                t = 'wifi pass ***'
            elif '\t' in t:
                t = t.split('\t')[0] + ' (+Wi-Fi password)'
            out.append(t)
        return ' | '.join(out)

    def _send(self, mode, frames):
        """One exchange; every frame but auth gets a notified reply."""
        self._mode = mode
        self._collector = proto.ReplyCollector()
        self._expected = sum(1 for f in frames if f.startswith(b'C') and not f.startswith(b'Cauth '))   # data: no answer
        if mode == 'live':
            self._live_n += 1
        self._tx_at = monotonic_s()
        if not self._quiet_live():
            self.link_log.write('tx', '%s: %s' % (mode, self.frames_text(frames)))
        self._client().exchange(frames, self._link_done)

    # After "truma set": read only the heater ("truma") every TRUMA_STEP_S until the board no
    # longer reports it pending, at most TRUMA_FOLLOW_S.
    TRUMA_FOLLOW_S = 60
    TRUMA_STEP_S = 1

    def _truma_follow(self):
        if not self._truma_follow_until or monotonic_s() >= self._truma_follow_until:
            return False
        if self._mode is not None or self._command or self.ota:
            return True                        # another exchange is running: try again in TRUMA_STEP_S
        self._send('truma', self._auth() + [b'Ctruma'])
        return False

    # Firmware 5.19+: the board says the heater's status changed (a change on the panel, the CP plus took a
    # setting, an error): read only the heater at once, as _truma_follow does.
    NOTICE_RETRY_MS = 300

    def on_truma_notice(self, tries=10):
        if self.ota or tries <= 0:
            return False
        if self._mode is not None or self._command:
            GLib.timeout_add(self.NOTICE_RETRY_MS, lambda: self.on_truma_notice(tries - 1))
            return False                       # another exchange is running: right after it
        self._send('truma', self._auth() + [b'Ctruma'])
        return False

    def _retry_soon(self):
        if getattr(self, '_retry_pending', False):
            return
        self._retry_pending = True

        def again():
            self._retry_pending = False
            self._link_tick()
            return False
        GLib.timeout_add_seconds(60, again)

    def _link_tick(self):
        if self.ota:
            return True                        # a firmware upload uses the link
        if self.gatt is not None and self.gatt.busy:
            return True
        if monotonic_s() < self._link_quiet_until:
            return True                        # the board downloads its firmware: leave it alone
        frames = proto.link_commands(self.sender_password, pins=shared_pins())   # auth, hb, PIN, info
        extra = [b'Cdlog new'] + ([b'Ctruma'] if self.heater else [])   # sensor log lines (4.9+), heater (4.11+)
        frames = frames[:-1] + extra + frames[-1:]                        # info stays last
        self._send('checkin', frames)
        return True

    # Live view (settings page, Water tab): stay connected, switch the sender's
    # smoothing off and read the raw signal about twice a second, for 15 minutes.
    LIVE_S = 15 * 60

    def _on_live_set(self, path, value):
        try:
            on = bool(int(value))
        except (TypeError, ValueError):
            return False
        if on:
            first = not self.live_until
            self.live_until = monotonic_s() + self.LIVE_S
            if first:
                GLib.timeout_add(500, self._live_poll)
        else:
            self.live_until = monotonic_s() - 1   # the next poll stops it
        return True

    FWGET_QUIET_S = 180

    LIVE_RETRY_S = 5
    LIVE_MAX_FAILS = 20

    def _live_poll(self):
        if not self.live_until:
            return False
        if self.ota or monotonic_s() < self._link_quiet_until:
            return True                        # paused while firmware goes over the link, or over Wi-Fi
        if self.gatt is not None and self.gatt.busy:
            return True                        # a check-in or the last poll is still running
        if monotonic_s() < self._live_pause_until:
            return True                        # the last try failed: wait a little (no flood of retries)
        if monotonic_s() > self.live_until:
            self.live_until = 0
            self.tank['/Hydro/Live'] = 0
            client = self._client()
            client.keep_connected = False      # disconnects after this exchange
            self._send('stop', self._auth() + [b'Cfast off'])
            return False
        self._client().keep_connected = True
        self._send('live', self._auth() + [b'Chb', b'Cfast', b'Clive'])
        return True

    def apply_live(self, text):
        try:
            d = json.loads(text)
        except ValueError:
            return
        t = self.tank
        t['/Hydro/Signal'] = d.get('s')
        t['/Hydro/SignalUnit'] = d.get('u')
        t['/Hydro/RawHeightMm'] = d.get('raw')
        t['/Hydro/LiveHeightMm'] = d.get('h')
        t['/Hydro/LiveLitres'] = d.get('l')
        t['/Hydro/LiveTime'] = time.time()
        self._publish_live(d)

    def _publish_live(self, d):
        """The live reading keeps the tank (level, litres) current too."""
        if self.grey is not None:
            self.grey.from_live(d)
        h, litres = d.get('h'), d.get('l')
        if h is None or litres is None or d.get('fault') or 'fresh' in self.unused:
            return
        cap_l = self.tank.capacity_m3 * 1000.0 if self.tank.capacity_m3 else None
        if self.level_table and self.capacity_l:
            litres, cap_l = max(0.0, interpolate(self.level_table, h)), self.capacity_l
        if not cap_l:
            return
        self.tank.publish(level=min(100.0, 100.0 * litres / cap_l), remaining_m3=litres / 1000.0,
                          capacity_m3=cap_l / 1000.0, temperature=self._last_temp,
                          raw_value=int(round(h)), raw_unit='mm', extra={'/Hydro/HeightMm': int(round(h))})
        for dev in (self.temp, self.temp2):
            if dev is not None and dev['/Temperature'] is not None:
                dev.mark_seen()

    def _on_link_notify(self, data):
        if self._collector is None:
            return
        replies = self._collector.feed(data)
        if len(replies) >= self._expected and self.gatt is not None:
            self.gatt.finish()

    def _link_done(self, ok, error):
        self._on_link_done(ok, error)
        # a command (the heater, a switch) that came in during this exchange goes now, not on the next 1 s retry
        if self._command and not self.ota and not (self.gatt is not None and self.gatt.busy):
            GLib.idle_add(self._send_command)

    def _on_link_done(self, ok, error):
        replies = self._collector.replies if self._collector else []
        bucket = self.stats['ok' if ok else 'failed']
        bucket[self._mode or '-'] = bucket.get(self._mode or '-', 0) + 1
        if not ok or not self._quiet_live():
            self.link_log.write('rx', '%s: %s after %.1f s%s' % (
                self._mode, 'ok' if ok else 'FAILED (%s)' % error, monotonic_s() - self._tx_at,
                ''.join(' | ' + (r if len(r) <= 160 else r[:160] + '…') for r in replies)))
        self._collector = None
        mode, self._mode = self._mode, None
        if mode == 'command':
            sent = getattr(self.gatt, 'frames_sent', 2) if self.gatt is not None else 0
            if not ok and not replies and sent < 2 and self._cmd_tries < 2:
                # the connection broke before the command went out: the sensor never got it, try again
                self._cmd_tries += 1
                self.link_log.write('retry', 'command not delivered (%s), try %d of 3 in 3 s' % (error, self._cmd_tries + 1))   # 3 tries in all
                self._command = self._last_cmd
                GLib.timeout_add_seconds(3, self._send_command)
                return
            self._cmd_tries = 0
            answer = replies[-1].strip() if replies else 'no answer: %s' % (error or 'link failed')
            if any(r.startswith('denied') for r in replies):
                answer = 'refused: wrong PIN or password'
            self.tank['/Hydro/CommandResult'] = answer
            # Wi-Fi changes: read the new state back soon; a firmware download: the new version later
            d = truma_heater.parse(answer)
            if d is not None:                  # the page asked for the heater's status
                self._truma_seen(d)
            if self._last_cmd.startswith('fwget ') and answer.startswith('ok'):
                # the sensor now downloads over Wi-Fi with the whole radio: leave it alone meanwhile
                self._link_quiet_until = monotonic_s() + self.FWGET_QUIET_S
                delays = (self.FWGET_QUIET_S + 10, self.FWGET_QUIET_S + 60)
            elif self._last_cmd.startswith('truma set') and answer.startswith('ok'):
                # read the heater back every few seconds until the CP plus has taken the change
                self._truma_follow_until = monotonic_s() + self.TRUMA_FOLLOW_S
                GLib.timeout_add_seconds(self.TRUMA_STEP_S, self._truma_follow)
                delays = (25,)
            else:
                delays = ((3, 25) if self._last_cmd.startswith(('wifi ', 'truma set', 'truma sim')) else (20, 60) if self._last_cmd == 'reboot'
                          else () if self._last_cmd in ('truma', 'dlog') else (45, 90))
            for s in delays:
                GLib.timeout_add_seconds(s, lambda: (self._link_tick(), False)[1])
            return
        if mode == 'truma':
            pend = True
            for r in replies:
                d = truma_heater.parse(r)
                if d is not None:
                    self._truma_seen(d)
                    pend = bool(d.get('pend'))
            if pend and monotonic_s() < self._truma_follow_until:
                GLib.timeout_add_seconds(self.TRUMA_STEP_S, self._truma_follow)
            else:
                self._truma_follow_until = 0
            return
        if mode in ('live', 'stop'):
            if replies and replies[-1].startswith('{'):
                self.apply_live(replies[-1])
                self.tank['/Hydro/LinkStatus'] = 'ok'
                self._live_fails = 0
            elif not ok:
                self.tank['/Hydro/LinkStatus'] = 'live view: %s' % (error or 'failed')
                # failed: try again in LIVE_RETRY_S, and give up after LIVE_MAX_FAILS in a row
                self._live_fails += 1
                self._live_pause_until = monotonic_s() + self.LIVE_RETRY_S
                if mode == 'live' and self._live_fails >= self.LIVE_MAX_FAILS:
                    self.link_log.write('live', 'live view stopped: %d tries in a row failed (%s)' % (self._live_fails, error))
                    self.tank['/Hydro/LinkStatus'] = 'live view stopped: the sensor did not answer (%s)' % error
                    self.live_until = 0
                    self.tank['/Hydro/Live'] = 0
                    self._live_fails = 0
            if any(r.startswith('denied') for r in replies):
                self.tank['/Hydro/LinkStatus'] = 'refused: wrong PIN or password'
                self.live_until = monotonic_s() - 1
            return
        if not ok and len(replies) < self._expected:
            text = str(error or 'failed')
            self._retry_soon()                 # a missed answer is often a one-off: try again in a minute
            log.info('link: %s', text)
            self.tank['/Hydro/LinkStatus'] = text
            return
        if any(r.startswith('denied') for r in replies):
            log.warning('link: sender refused the login - check the PIN ([web] pin) and sender_password')
            self.tank['/Hydro/LinkStatus'] = 'refused: wrong PIN or password'
            return
        for r in replies:
            d = truma_heater.parse(r)
            if d is not None:
                self._truma_seen(d)
            if r.startswith('dlog new'):
                for line in r.split('\n')[1:]:
                    if line.strip():
                        self.link_log.write('sensor', line)
        self.apply_info(replies[-1] if replies else '')

    def apply_info(self, text):
        """Publish what the sender reports (JSON from its 'info' command)."""
        try:
            info = json.loads(text)
        except ValueError:
            self.tank['/Hydro/LinkStatus'] = 'unexpected answer'
            return
        self.tank['/FirmwareVersion'] = info.get('fw')
        self.tank['/Hydro/WifiMode'] = info.get('mode')
        self.tank['/Hydro/AccessPoint'] = int(bool(info.get('ap')))
        if 'bt' in info:
            self.tank['/Hydro/Bluetooth'] = int(bool(info.get('bt')))
        self.tank['/Hydro/WifiIp'] = info.get('ip') or ''
        # which hardware: 'io' = the I/O board, 'devkit' = an ESP32-S3 dev board (also every 4.x firmware)
        self.tank['/Hydro/Board'] = info.get('board') or 'devkit'
        self.tank['/Hydro/PinSet'] = info.get('pin')          # 1 / 0 (firmware 5.1+), None before
        write_phone(info.get('phone'))                        # firmware 5.5+: the owner's iPhone, for the alarm
        self._set_host(info.get('ip'))
        if info.get('ip') and info.get('ip') != self._saved_ip():
            try:
                os.makedirs(os.path.dirname(self.ip_file), exist_ok=True)
                with open(self.ip_file, 'w') as f:
                    f.write(info['ip'] + '\n')
            except OSError:
                pass
        self.tank['/Hydro/WifiSsid'] = info.get('ssid') or ''
        self.tank['/Hydro/Uptime'] = info.get('up')       # seconds since the sensor started: a restart shows
        if 'kn' in info:
            self.tank['/Hydro/WifiKnown'] = json.dumps(info.get('kn') or [])
        self.tank['/Hydro/WifiAdd'] = int(bool(info.get('wa')))      # knows "wifi add" and "wifi try" (5.29+)
        self.tank['/Hydro/WifiJoin'] = json.dumps(info.get('jn') or {})
        if 'bk' in info:
            self.tank['/Hydro/WifiBackup'] = info.get('bk') or ''
            self.tank['/Hydro/WifiOnBackup'] = int(bool(info.get('onbk')))
        self.tank['/Hydro/TempNames'] = json.dumps(info.get('tn') or [])
        self.tank['/Hydro/FwError'] = info.get('fw_err') or ''
        self.tank['/Hydro/WifiError'] = info.get('sta_err') or ''   # 5.13: why joining a network failed
        self.tank['/Hydro/LinkStatus'] = 'ok'
        self.tank['/Hydro/LinkTime'] = int(time.time())

    def shutdown(self):
        if self.gatt is not None:
            self.gatt.close()

    # ------------------------------------------------------- over the Wi-Fi network
    def _on_wifi_status(self, d):
        """/api/status of the board: the tank, temperatures, grey tank, heater."""
        self._wifi_fails = 0
        if unused_changed(self.uid, self.unused, d):
            self.restart()               # the services follow the new set of parts in use
            return
        now = monotonic_s()
        if self._last_adv is not None and now - self._last_adv > self.GAP_S:
            self.stats['gaps'] += 1
            self.stats['longest_gap'] = max(self.stats['longest_gap'], int(now - self._last_adv))
        if self._wifi_ok is not True:
            self.link_log.write('wifi', 'the I/O extension answers at %s' % self.sensor_host)
            self._wifi_ok = True
        self._last_adv = now
        self.stats['wifi'] += 1
        self.tank['/Hydro/ReadTime'] = int(time.time())
        if self.poller is not None:
            self.poller.fast = bool(d.get('filling'))   # filling: read every second
        if 'bt' in d:
            self.tank['/Hydro/Bluetooth'] = int(bool(d.get('bt')))
        write_phone((d.get('io') or {}).get('phone'))   # firmware 5.4+: the owner's iPhone, for the alarm
        # the heater's status is in every status answer (firmware 5.x): it shows within 2 s, not at the next
        # check-in (a minute), also a change made on the CP plus panel
        if self.heater and isinstance(d.get('truma'), dict):
            self._truma_seen(d['truma'])
        temps = dict((t.get('n'), t.get('c')) for t in (d.get('temps') or []))
        temps = dict((n, None if (n == 1 and 'water' in self.unused) or (n == 2 and 'climate' in self.unused) else c)
                     for n, c in temps.items())
        self._last_temp = temps.get(1)
        height = d.get('height_mm')
        fault = bool(d.get('fault'))
        volume_l, capacity_l, level = d.get('litres'), d.get('capacity'), d.get('level')
        if 'fresh' in self.unused:
            height = volume_l = level = None
            fault = False
        if self.level_table and self.capacity_l and height is not None:
            volume_l = max(0.0, interpolate(self.level_table, height))
            capacity_l = self.capacity_l
            level = min(100.0, 100.0 * volume_l / capacity_l)
        self.tank.publish(
            level=None if fault or level is None else level,
            remaining_m3=None if fault or volume_l is None else volume_l / 1000.0,
            capacity_m3=capacity_l / 1000.0 if capacity_l else None,
            temperature=temps.get(1), raw_value=None if height is None else int(round(height)), raw_unit='mm',
            status=TankDevice.STATUS_ERROR if fault else TankDevice.STATUS_OK,
            extra={
                '/Hydro/HeightMm': None if height is None else int(round(height)),
                '/Hydro/Filling': int(bool(d.get('filling'))),
                '/Hydro/Draining': int(bool(d.get('draining'))),
                '/Hydro/Sloshing': int(bool(d.get('sloshing'))),
                '/Hydro/Fault': int(fault),
                '/Hydro/Temperature2': temps.get(2),
            })
        self._wifi_raw_write(d, height, volume_l, level, temps, fault)
        if self.grey is not None:
            self.grey.from_status(d.get('grey'))
        if self.temp is not None and temps.get(1) is not None:
            self.temp.publish(temps[1])
        if self.temp2 is not None and temps.get(2) is not None:
            self.temp2.publish(temps[2])
        self._frost_check(None if fault else volume_l, temps)
        if d.get('truma') and self.heater:
            self._truma_seen(d['truma'])

    WIFI_RAW_EVERY_S = 60
    WIFI_READ_S = 2         # the board over Wi-Fi: its level every 2 s (every second while filling)

    def _truma_seen(self, d):
        """A heater status from the board: to D-Bus, to the heater service, and into the LIN log
        (when it changes, else once a minute)."""
        d, self._truma_ok_at = truma_job.ride_gap(truma_heater.tidy(dict(d)), monotonic_s(), self._truma_ok_at)
        # the log line: without the ages, which change at every read
        quiet = dict(d, ago=None, tr=dict(d['tr'], age=None) if isinstance(d.get('tr'), dict) else d.get('tr'),
                     poll=dict(d['poll'], ago=None) if isinstance(d.get('poll'), dict) else d.get('poll'))
        text = json.dumps(quiet, sort_keys=True)
        self.tank['/Hydro/Truma'] = json.dumps(d)
        if self.heater:
            self.heater.apply(d)
        last, when = self._truma_last
        now = monotonic_s()
        if text != last or now - when >= self.WIFI_RAW_EVERY_S:
            self._truma_last = (text, now)
            self.truma_log.write('lin', text)

    def _wifi_raw_write(self, d, height, volume_l, level, temps, fault):
        """Debug -> Water: the reading over Wi-Fi when it changes, else once a minute (it is read every WIFI_READ_S)."""
        def f(v, n=1):
            return '-' if v is None else ('%.*f' % (n, v) if isinstance(v, (int, float)) else str(v))
        flags = ','.join(k for k in ('filling', 'draining', 'sloshing') if d.get(k)) or '-'
        g = d.get('grey') if isinstance(d.get('grey'), dict) else None
        text = 'height=%s mm litres=%s level=%s %% t1=%s t2=%s flags=%s%s%s' % (
            f(height), f(volume_l), f(level), f(temps.get(1)), f(temps.get(2)), flags, ' FAULT' if fault else '',
            '' if g is None else ' grey=%s/%s rods (%s mV)%s' % (
                g.get('wet'), g.get('rods'), ','.join(str(x) for x in g.get('mv') or []), ' FAULT' if g.get('fault') else ''))
        last, when = self._wifi_raw
        now = monotonic_s()
        if text != last or now - when >= self.WIFI_RAW_EVERY_S:
            self.raw.write('wifi', '%s %s' % (self.sensor_host, text))
            self._wifi_raw = (text, now)

    def _on_wifi_error(self, text):
        self._wifi_fails += 1
        if self._wifi_ok and self._wifi_fails < self.WIFI_FAILS:
            return                             # one missed answer is nothing yet
        if self._wifi_ok is not False:
            self.link_log.write('wifi', 'no answer from %s: %s' % (self.sensor_host, text))
            log.warning('I/O extension at %s does not answer: %s', self.sensor_host, text)
            self._wifi_ok = False
        self.tank['/Hydro/LinkStatus'] = 'no answer over Wi-Fi from %s' % self.sensor_host
        # address learned: the board may be on another network now (the phone hotspot), so try its
        # mDNS name and the saved address in turn; its answer then gives the new address
        if self._wifi_fails % (2 * self.WIFI_FAILS) == 0:
            places = [p for p in (self._saved_ip(), 'watertank.local', self._first_host) if p]
            at = places.index(self.sensor_host) if self.sensor_host in places else -1
            alt = places[(at + 1) % len(places)]
            if alt != self.sensor_host:
                self._use_host(alt)

    def _wifi_upload(self, path):
        """Firmware over Wi-Fi: the whole file to the sensor's /update, like its own page does."""
        self.ota = {'wifi': True}
        self.tank['/Hydro/OtaProgress'] = 0
        self.tank['/Hydro/CommandResult'] = 'ota: sending the file over Wi-Fi'
        self.link_log.write('tx', 'ota: firmware file to http://%s/update' % self.sensor_host)

        body = '/tmp/venusosmods-fw-upload.bin'
        try:
            ctype = wifilink.multipart_file(path, body)
        except OSError as e:
            self.ota = None
            self.tank['/Hydro/CommandResult'] = 'error ota: could not read %s: %s' % (path, e)
            return True

        def done(ok, answer):
            self.ota = None
            try:
                os.remove(body)
            except OSError:
                pass
            self.link_log.write('rx', 'ota: %s' % (answer.strip()[:160] if ok else 'FAILED (%s)' % answer))
            if ok and answer.startswith('Update OK'):
                self.tank['/Hydro/OtaProgress'] = 100
                self.tank['/Hydro/CommandResult'] = 'ok ota done, restarting'
                for s in (20, 45, 90):
                    GLib.timeout_add_seconds(s, lambda: (self._link_tick(), False)[1])
            else:
                self.tank['/Hydro/OtaProgress'] = None
                self.tank['/Hydro/CommandResult'] = 'error ota: ' + (answer.strip() or 'no answer')[:200]

        wifilink.http(done, 'http://%s/update' % self.sensor_host, timeout=180, post_file=body, content_type=ctype)
        return True

if __name__ == '__main__':
    Esp32HydroDriver.main()
