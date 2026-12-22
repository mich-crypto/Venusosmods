#!/usr/bin/env python3
"""
Venus OS driver for the original Mopeka Check Standard / XL LPG sensor.

Publishes com.victronenergy.tank.<service> with FluidType LPG, and (temperature_service = yes,
the default) the sensor's temperature as com.victronenergy.temperature.<service>_temp, so it
shows up with the environment sensors.
Configure it in config.ini, see config.ini.example.

MAC address: either set `mac` in config.ini, or leave it empty and press the
sensor's sync button once. The driver then pairs with the sensor that sent
the sync press and stores its MAC in localsettings
(/Settings/Devices/<service>/Mac), so it survives restarts. Sensors from
neighbours at a campsite are ignored.
"""

import collections
import logging
import time

from gi.repository import GLib

import mopeka_std_parser
import rawlog
from venus_service import (BleDriver, SettingsDevice, TankDevice, TemperatureDevice, FLUID_LPG,
                           TEMPERATURE_TYPES, interpolate, parse_table)

log = logging.getLogger('mopeka_standard')


def median(values):
    # Venus OS's Python has no 'statistics' module
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def silent_text(heard_at, scan_hears_others, batt_v, now):
    """Why the Mopeka is not heard, for the log: the Pi's scan, or the sensor itself (its coin cell)."""
    since = 'never since the start' if heard_at is None else 'for %d min' % ((now - heard_at) // 60)
    if not scan_hears_others:
        return 'Mopeka not heard %s, and no other Bluetooth device either: the Pi\'s scan does not work' % since
    cell = '' if batt_v is None else ' Its coin cell was at %.2f V%s.' % (batt_v, ' (low: replace the CR2032)' if batt_v < 2.4 else '')
    return 'Mopeka not heard %s, while other Bluetooth devices are: the sensor itself is silent.%s' % (since, cell)


class MopekaStandardDriver(BleDriver):
    DEFAULT_SECTION = 'mopeka_standard'

    def __init__(self, section, config):
        super(MopekaStandardDriver, self).__init__(section, config)
        uid = config.get('service', 'mopeka_standard')
        self.paired = SettingsDevice(self.bus, {
            'mac': ['/Settings/Devices/%s/Mac' % uid, '', 0, 0],
        }, None, timeout=60)
        if not self.mac:
            self.mac = str(self.paired['mac'] or '').upper() or None
            if self.mac:
                log.info('Using paired sensor %s', self.mac)
            else:
                log.info('No MAC configured: press the sync button on the Mopeka to pair')
        self._announced = set()
        self._heard_at = None                   # time.monotonic() of the last reading from our sensor
        self._burst_at = time.monotonic()       # when the running scan burst began
        self._batt_v = None                     # the sensor's coin cell at its last reading
        self._silent_ticks = 0
        self.raw = rawlog.RawLog('gas')
        self.propane_ratio = config.getfloat('propane_ratio', 1.0)
        self.empty_mm = config.getfloat('empty_mm', 38.0)
        self.full_mm = config.getfloat('full_mm', 254.0)
        table = config.get('level_table', '').strip()
        self.level_table = parse_table(table) if table else None
        # Bottle shape relative to the calibration: fraction of the way from
        # empty_mm to full_mm -> percent. Only full_mm needs measuring.
        curve = config.get('level_curve', '').strip()
        self.level_curve = parse_table(curve) if curve else None
        # The ultrasonic echo jumps around a bit - median over the last N reads
        self._distances = collections.deque(maxlen=config.getint('median_window', 5))
        self._level = None

        self.tank = TankDevice(
            self.bus, uid,
            product_name='Mopeka Standard',
            connection='Bluetooth LE %s' % (self.mac or '(press sync to pair)'),
            fluid_type=config.getint('fluid_type', FLUID_LPG),
            capacity_l=config.getfloat('capacity_l', 0.0),
            default_instance=config.getint('device_instance', 20),
            custom_name=config.get('custom_name', ''),
            # the sensor slows down to ~1 reading/min when idle
            timeout_s=config.getint('timeout', 900),
            extra_paths=('/Mopeka/DistanceMm', '/Mopeka/EchoQuality',
                         '/Mopeka/BatteryPercent', '/Mopeka/SyncPressed'))
        self.devices.append(self.tank)

        self.temp = None
        if config.getboolean('temperature_service', True):
            self.temp = TemperatureDevice(
                self.bus, uid + '_temp', product_name='Mopeka Temperature',
                connection='Bluetooth LE %s' % (self.mac or '(press sync to pair)'),
                temperature_type=TEMPERATURE_TYPES[config.get('temperature_type', 'outdoor')],
                default_instance=config.getint('temperature_instance', 22),
                custom_name=config.get('temperature_name', 'Gas bottle temperature'),
                timeout_s=config.getint('timeout', 900))
            self.devices.append(self.temp)

        # Scan in bursts, not all the time: scan_window seconds every scan_every seconds (0 = always). The level
        # of a gas bottle changes slowly; the Pi's one radio is then free for others (VictronConnect to the Pi).
        self.scan_every = max(0, config.getint('scan_every', 300))
        self.scan_window = max(30, config.getint('scan_window', 75))

    def start(self):
        if self.scan_every > self.scan_window and getattr(self, 'scanner', None) is not None:
            GLib.timeout_add_seconds(self.scan_window, self._scan_rest)
            GLib.timeout_add_seconds(self.scan_every, self._scan_burst)

    def _scan_burst(self):
        if self.scanner.is_idle:                  # still scanning from a burst that heard nothing: just carry on
            self._burst_at = time.monotonic()
            self.scanner.idle(False)
            GLib.timeout_add_seconds(self.scan_window, self._scan_rest)
        return True

    def heard_in_burst(self):
        return self._heard_at is not None and self._heard_at >= self._burst_at

    def _scan_rest(self):
        if not self.mac:                        # not paired yet: keep listening for the sync button
            return False
        if self.heard_in_burst():
            self.scanner.idle(True)
        else:
            # nothing from the sensor in this burst (the radio busy, the sensor slow): keep scanning until it is
            # heard, then rest. Before 2.36.41 the scan rested anyway, and the bottle showed "not connected".
            log.info('Mopeka not heard in this scan burst: scanning on until it is')
            GLib.timeout_add_seconds(15, self._rest_when_heard)
        return False

    def _rest_when_heard(self):
        if self.heard_in_burst():
            self._silent_ticks = 0
            self.scanner.idle(True)
            return False
        self._silent_ticks += 1
        if self._silent_ticks % 20 == 0:          # every 5 minutes: say why, so the log tells scan from sensor
            log.warning(silent_text(self._heard_at, self.scanner.heard_any_within(60), self._batt_v, time.monotonic()))
        return True

    def distance_to_level(self, distance_mm):
        if self.level_table:
            return interpolate(self.level_table, distance_mm)
        if self.level_curve:
            x = (distance_mm - self.empty_mm) / (self.full_mm - self.empty_mm)
            return interpolate(self.level_curve, max(0.0, min(1.0, x)))
        if distance_mm <= self.empty_mm:
            return 0.0
        if distance_mm >= self.full_mm:
            return 100.0
        return 100.0 * (distance_mm - self.empty_mm) / (self.full_mm - self.empty_mm)

    def handle_advertisement(self, mac, manufacturer_data, rssi):
        payload = manufacturer_data.get(mopeka_std_parser.MANUFACTURER_ID)
        r = mopeka_std_parser.parse(payload, self.propane_ratio)
        if r is None:
            return
        if self.mac is None:
            if not r.sync_pressed:
                if mac not in self._announced:
                    self._announced.add(mac)
                    log.info('Heard Mopeka %s (rssi %s) - press its sync button to pair', mac, rssi)
                return
            self._pair(mac)
        elif mac != self.mac:
            return
        self._heard_at = time.monotonic()
        self._batt_v = r.battery_voltage
        log.debug('%s rssi=%s %r', mac, rssi, r)
        raw_hex = rawlog.hexs(payload)

        if r.quality_ok:
            self._distances.append(r.distance_mm)
            distance = median(self._distances)
            self._level = self.distance_to_level(distance)
        else:
            # Poor echo (bottle moved, sensor not coupled...). Keep the last
            # good level instead of reporting an empty tank.
            distance = None
            log.debug('poor read quality, keeping last level %s', self._level)

        self.raw.write('adv', '%s rssi=%s data=%s dist=%s temp=%s batt=%sV quality=%s sync=%d -> %s' % (
            mac, rssi, raw_hex, None if r.distance_mm is None else round(r.distance_mm, 2), r.temperature, r.battery_voltage, r.best_amplitude,
            int(r.sync_pressed), 'level %.1f %% (median %s mm)' % (self._level, None if distance is None else round(distance, 1))
            if self._level is not None else 'no level (poor echo)'))
        self.tank.publish(
            level=self._level,
            temperature=float(r.temperature),
            battery_voltage=r.battery_voltage,
            raw_value=None if distance is None else round(distance, 1),
            raw_unit='mm',
            rssi=rssi,
            extra={
                '/Mopeka/DistanceMm': None if distance is None else round(distance, 1),
                '/Mopeka/EchoQuality': r.best_amplitude,
                '/Mopeka/BatteryPercent': r.battery_percent,
                '/Mopeka/SyncPressed': int(r.sync_pressed),
            })
        if self.temp is not None:
            self.temp.publish(float(r.temperature))


    def _pair(self, mac):
        self.mac = mac
        try:
            self.paired['mac'] = mac
        except Exception as e:   # still works until the next restart
            log.warning('Could not store the paired MAC: %s', e)
        self.tank['/Mgmt/Connection'] = 'Bluetooth LE %s' % mac
        if self.temp is not None:
            self.temp['/Mgmt/Connection'] = 'Bluetooth LE %s' % mac
        log.info('Paired with Mopeka %s (stored in /Settings/Devices/%s/Mac)', mac, self.tank.uid)


if __name__ == '__main__':
    MopekaStandardDriver.main()
