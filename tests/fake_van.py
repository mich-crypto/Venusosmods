"""
A simulated van in place of Venus OS, for the tests only (never installed on the Pi).

DemoBus stands in for the D-Bus connection of the page server (web_ui.App.bus) in tests/ui_server.py. It answers
for a set of Venus OS services with their real paths, so the browser tests drive the mods page and the dashboard
through the same code as the real van, and switching something on one shows on the other. Values drift slowly over time
(the sun by the clock, the battery with its current, the room with the heater). Commands only change the
simulation; nothing reaches a real device. What the server does with names it does not simulate (Bluetooth,
connman, Venus OS settings, publishing its own services) goes to the real bus.
"""

import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'shared_drivers'))
import microsensor_link as ms  # noqa: E402
import usage_stats as us  # noqa: E402

ROOT = 'com.victronenergy.'
BAT = ROOT + 'battery.ttyUSB0'
SOLAR = ROOT + 'solarcharger.ttyS1'
ORION = ROOT + 'dcdc.ttyS2'
MULTI = ROOT + 'vebus.ttyS3'
SYSTEM = ROOT + 'system'
FRESH = ROOT + 'tank.esp32_hydro'
GREY = ROOT + 'tank.esp32_hydro_grey'
GAS = ROOT + 'tank.mopeka_1'
FRIDGE_SW = ROOT + 'switch.fridge'
FRIDGE_T1 = ROOT + 'temperature.fridge_1'
FRIDGE_T2 = ROOT + 'temperature.fridge_2'
IO = ROOT + 'switch.io_board'
CLIMATE = ROOT + 'temperature.io_board_climate'
OUTSIDE = ROOT + 'temperature.esp32_hydro_t2'
GAS_ALARM = ROOT + 'digitalinput.io_board_in1'
AIR = ROOT + 'temperature.microsensor_a1b2c3'
GPS = ROOT + 'gps.demo'
SMART = ROOT + 'switch.shelly_demo'    # a smart switch like Venus OS's own Shelly driver: GetValue on '/' gives a list

CELLS = 4
CAPACITY_AH = 280.0
FRESH_L, GREY_L, GAS_L = 100.0, 80.0, 11.0


def _sun(now):
    """0..1: how much the sun gives now (local clock), 0 at night."""
    lt = time.localtime(now)
    h = lt.tm_hour + lt.tm_min / 60.0
    return max(0.0, math.sin((h - 7.0) / 12.0 * math.pi)) if 7 <= h <= 19 else 0.0


class DemoVan(object):
    """The simulated van: its state and the Venus OS values made from it."""

    def __init__(self, now=None):
        now = time.time() if now is None else now
        self.t = now
        self.soc = 78.0
        self.fresh = 64.0             # %
        self.grey_rods = 1            # wet rods of 4
        self.gas = 46.0               # %
        self.room = 19.4
        self.outside = 6.0
        self.heat = {'heat': 1, 'set': 21, 'fan': 'eco', 'water': 'off'}
        # the CP plus: takes a change this many seconds after the board has it (a real one: seconds to a minute)
        self.cp_delay = 0.0
        self.cp_refuse = False                       # the CP plus refuses changes (code 2)
        self.clock = time.time
        self._tr = None                              # the board's trace of the last change (firmware 5.20)
        self._tr_want = {}
        self.grey_thr = 400
        self.wifi_backup = None       # the backup Wi-Fi network the board reports (None: firmware too old)
        self.engine = False           # the engine runs: the Orion XS charges
        self.state = {
            MULTI: {'/Mode': 3, '/Ac/ActiveIn/CurrentLimit': 16.0},
            SOLAR: {'/Mode': 1}, ORION: {'/Mode': 1},
            IO: {'/SwitchableOutput/ebl/State': 1, '/SwitchableOutput/out1/State': 0,
                 '/SwitchableOutput/out2/State': 1, '/SwitchableOutput/usb/State': 1},
            FRIDGE_SW: {'/SwitchableOutput/power/State': 1, '/SwitchableOutput/eco/State': 0,
                        '/SwitchableOutput/setpoint/Dimming': 4.0, '/SwitchableOutput/setpoint2/Dimming': -18.0},
            FRESH: {'/Hydro/Live': 0},
            SMART: {'/SwitchableOutput/0/State': 1, '/SwitchableOutput/1/State': 0},
        }
        self.result = ''

    # ------------------------------------------------------------ the clock
    def step(self, now=None):
        """Let the van live on to `now`: battery with its current, water used while the pump is on, the room."""
        now = time.time() if now is None else now
        dt = max(0.0, min(600.0, now - self.t))
        self.t = now
        if dt <= 0:
            return
        self.soc = max(5.0, min(100.0, self.soc + self.battery_a() * dt / 3600.0 / CAPACITY_AH * 100.0))
        if self.state[IO]['/SwitchableOutput/out2/State']:
            self.fresh = max(3.0, self.fresh - dt * 0.002)
        target = self.heat['set'] if self.heat['heat'] else self.outside + 6
        self.room += (target - self.room) * min(1.0, dt / 1800.0)

    # ------------------------------------------------------------ derived numbers
    def solar_a(self):
        return round(14.0 * _sun(self.t) if self.state[SOLAR]['/Mode'] == 1 else 0.0, 1) if self.soc < 99.5 else 0.3

    def multi_w(self):
        return 35.0 if self.state[MULTI]['/Mode'] in (2, 3) else 0.0

    def load_a(self):
        io = self.state[IO]
        a = 1.6 + (1.8 if self.state[FRIDGE_SW]['/SwitchableOutput/power/State'] else 0)
        a += 0.6 * io['/SwitchableOutput/out1/State'] + (0.4 if io['/SwitchableOutput/out2/State'] else 0)
        a += 0.4 if self.heat['heat'] else 0
        return a + self.multi_w() / 12.5

    def orion_a(self):
        return (28.0 if self.soc < 90 else 9.0) if self.engine and self.state[ORION]['/Mode'] == 1 and self.soc < 99.5 else 0.0

    def battery_a(self):
        return round(self.solar_a() + self.orion_a() - self.load_a(), 1)

    def volts(self):
        return round(12.9 + (self.soc - 50) * 0.008 + self.battery_a() * 0.01, 2)

    def cell(self, i):
        return round(self.volts() / CELLS + (0.004, -0.003, 0.002, -0.001)[i % 4], 3)

    def _cp_plus(self):
        """The CP plus fetches and takes the waiting change once its time has come."""
        t = self._tr
        if not t or t['res'] != 'wait':
            return
        d = self.clock() - t['t0']
        if d < self.cp_delay:
            if d >= self.cp_delay / 3:
                t['st'][0] = t['st'][0] or int(d * 1000) or 1
            return
        ms = int(self.cp_delay * 1000)
        t['st'][:3] = [max(1, ms // 3), max(2, ms * 2 // 3), max(3, ms)]
        t['offers'] = 1
        if self.cp_refuse:
            t.update(res='refused', code=2)
            return
        t['res'] = 'ok'
        for k, v in self._tr_want.items():
            self.heat[k] = v
        t['st'][3] = ms + 400

    def truma(self):
        self._cp_plus()
        t = self._tr
        tr = None if t is None else dict({k: t[k] for k in ('id', 'res', 'code', 'offers', 'merged')},
                                         age=int((self.clock() - t['t0']) * 1000), st=list(t['st']))
        h = self.heat
        burn = bool(h['heat']) and self.room < h['set'] - 0.2
        return {'lin': 'ok', 'room': round(self.room, 1), 'set': h['set'], 'heat': h['heat'], 'water': h['water'],
                'wt': 52.0 if h['water'] != 'off' else 18.0, 'fan': h['fan'], 'err': 0, 'ecls': '', 'sim': 0,
                'pend': int(bool(t and t['res'] == 'wait')), 'energy': 'gas', 'burn': 'gas' if burn else '',
                'op': 'on' if h['heat'] else 'off', 'v': self.volts(), 'ago': 3, 'tr': tr, 'clock': '06:02', 'clkset': '',
                'poll': {'avg': 950, 'max': 1900, 'ba': 4800, 'bamax': 9000, 'ago': 300}}

    # ------------------------------------------------------------ Venus OS services
    def services(self, now=None):
        self.step(now)
        s, now = {}, self.t
        a, v, soc = self.battery_a(), self.volts(), round(self.soc, 1)
        ttg = int(self.soc / 100.0 * CAPACITY_AH / -a * 3600) if a < -0.3 else None
        s[SYSTEM] = {'/Dc/Battery/Soc': soc, '/Dc/Battery/Voltage': v, '/Dc/Battery/Current': a,
                     '/Dc/Battery/Power': round(v * a, 1), '/Dc/Battery/TimeToGo': ttg, '/Dc/Battery/Temperature': 14.5,
                     '/Dc/System/Power': round(self.load_a() * v, 1)}
        bat = {'/Mgmt/ProcessName': 'dbus-serialbattery.py', '/ProductName': 'JK BMS', '/CustomName': 'House battery', '/FirmwareVersion': '1.10.0',
               '/Connected': 1, '/Soc': soc, '/Soh': 100, '/Dc/0/Voltage': v, '/Dc/0/Current': a, '/Dc/0/Power': round(v * a, 1),
               '/Dc/0/Temperature': 14.5, '/TimeToGo': ttg, '/Capacity': round(CAPACITY_AH * self.soc / 100, 1),
               '/InstalledCapacity': CAPACITY_AH, '/ConsumedAmphours': round(CAPACITY_AH * (100 - self.soc) / 100, 1),
               '/System/NrOfCells': CELLS, '/System/MOSTemperature': 18.0, '/Io/AllowToCharge': 1,
               '/Io/AllowToDischarge': 1, '/Io/Heater': 0, '/History/ChargeCycles': 37,
               '/Info/MaxChargeCurrent': 50.0, '/Info/MaxDischargeCurrent': 60.0, '/Info/MaxChargeVoltage': 13.8}
        cells = [self.cell(i) for i in range(CELLS)]
        for i, c in enumerate(cells):
            bat['/Voltages/Cell%d' % (i + 1)] = c
            bat['/Balances/Cell%d' % (i + 1)] = 0
        bat['/System/MinCellVoltage'], bat['/System/MaxCellVoltage'] = min(cells), max(cells)
        bat['/Voltages/Diff'] = round(max(cells) - min(cells), 3)
        s[BAT] = bat
        sol_a = self.solar_a()
        s[SOLAR] = {'/ProductName': 'SmartSolar MPPT 100/30', '/CustomName': 'Solar', '/Connected': 1, '/FirmwareVersion': 0x0167,
                    '/Mode': self.state[SOLAR]['/Mode'], '/State': (3 if sol_a > 0.5 else 0),
                    '/Dc/0/Current': sol_a, '/Dc/0/Voltage': v, '/Yield/Power': round(sol_a * v, 1),
                    '/Pv/V': 38.5 if sol_a > 0 else 2.0, '/History/Daily/0/Yield': 0.84}
        s[ORION] = {'/ProductName': 'Orion XS 12/12-50A', '/CustomName': 'Orion XS', '/Connected': 1, '/FirmwareVersion': 0x0124,
                    '/Mode': self.state[ORION]['/Mode'], '/State': (3 if self.soc < 90 else 4) if self.orion_a() else 0,
                    '/Dc/0/Current': self.orion_a(), '/Dc/0/Voltage': v, '/Dc/0/Power': round(self.orion_a() * v, 1),
                    '/Dc/In/V': 14.1 if self.engine else 12.6, '/ErrorCode': 0,
                    '/DeviceOffReason': 0 if self.orion_a() or self.state[ORION]['/Mode'] != 1 else 0x80}
        m = self.state[MULTI]
        s[MULTI] = {'/ProductName': 'MultiPlus-II 12/3000', '/CustomName': 'MultiPlus', '/Connected': 1, '/FirmwareVersion': 1170556,
                    '/Mode': m['/Mode'], '/ModeIsAdjustable': 1, '/State': 9 if m['/Mode'] in (2, 3) else 0,
                    '/Ac/ActiveIn/Connected': 0, '/Ac/ActiveIn/P': 0, '/Ac/Out/P': self.multi_w(),
                    '/Ac/ActiveIn/CurrentLimit': m['/Ac/ActiveIn/CurrentLimit'], '/Ac/ActiveIn/CurrentLimitIsAdjustable': 1,
                    '/Dc/0/Current': round(-self.multi_w() / 12.5, 1)}
        height = self.fresh * 5.6
        s[FRESH] = {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/ProductName': 'I/O Extension Water Tank',
                    '/CustomName': 'Fresh water', '/Connected': 1, '/FluidType': 1, '/Level': round(self.fresh, 1),
                    '/Capacity': FRESH_L / 1000, '/Remaining': round(FRESH_L * self.fresh / 100) / 1000,
                    '/Temperature': 9.5, '/FirmwareVersion': '5.8', '/Hydro/HeightMm': int(height),
                    '/Hydro/Temperature2': round(self.outside, 1), '/Hydro/Transport': 'wifi', '/Hydro/LinkStatus': 'ok',
                    '/Hydro/ReadTime': int(now) - 2, '/Hydro/LinkTime': int(now) - 2, '/Hydro/WifiIp': '192.168.1.41',
                    '/Hydro/WifiSsid': 'Starlink', '/Hydro/WifiKnown': '["Starlink"]', '/Hydro/WifiAdd': 1, '/Hydro/WifiMode': 'van', '/Hydro/AccessPoint': 0, '/Hydro/Fault': 0,
                    '/Hydro/Live': self.state[FRESH]['/Hydro/Live'], '/Hydro/Truma': json.dumps(self.truma()),
                    '/Hydro/CommandResult': self.result, '/Hydro/WifiBackup': self.wifi_backup, '/Hydro/WifiOnBackup': 0}
        mask = (1 << self.grey_rods) - 1
        s[GREY] = {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/ProductName': 'I/O Extension Grey Water Tank',
                   '/CustomName': 'Grey water', '/Connected': 1, '/FluidType': 2, '/Level': 25.0 * self.grey_rods,
                   '/Capacity': GREY_L / 1000, '/Remaining': GREY_L * self.grey_rods / 4 / 1000,
                   '/Grey/Rods': 4, '/Grey/Wet': self.grey_rods, '/Grey/Mask': mask, '/Grey/Fault': 0,
                   '/Grey/ThresholdMv': self.grey_thr,
                   '/Grey/RodMv': ','.join(str(x) for x in (2100 if i < self.grey_rods else 40 for i in range(4)))}
        s[GAS] = {'/Mgmt/ProcessName': 'mopeka_venus.py', '/ProductName': 'Mopeka Pro Check', '/CustomName': 'Gas bottle',
                  '/Connected': 1, '/FluidType': 8, '/Level': round(self.gas, 1), '/Capacity': GAS_L / 1000,
                  '/Remaining': round(GAS_L * self.gas / 100, 1) / 1000, '/Temperature': round(self.outside + 1),
                  '/BatteryVoltage': 2.95, '/Rssi': -71, '/Mopeka/DistanceMm': int(self.gas * 2.9),
                  '/Mopeka/EchoQuality': 3, '/Mopeka/BatteryPercent': 82}
        f = self.state[FRIDGE_SW]
        on = f['/SwitchableOutput/power/State']
        s[FRIDGE_SW] = {'/Mgmt/ProcessName': 'fridge_venus.py', '/ProductName': 'Fridge', '/Connected': 1}
        for ch, name, lo, hi in (('power', 'Power', None, None), ('eco', 'Eco', None, None),
                                 ('setpoint', 'Fridge', -20, 20), ('setpoint2', 'Freezer', -20, 20)):
            base = '/SwitchableOutput/%s/' % ch
            s[FRIDGE_SW][base + 'Name'] = name
            if lo is None:
                s[FRIDGE_SW][base + 'State'] = f[base + 'State']
            else:
                s[FRIDGE_SW][base + 'Dimming'] = f[base + 'Dimming']
                s[FRIDGE_SW][base + 'Measurement'] = f[base + 'Dimming'] + (0.6 if on else 9)
                s[FRIDGE_SW][base + 'Settings/DimmingMin'] = lo
                s[FRIDGE_SW][base + 'Settings/DimmingMax'] = hi
                s[FRIDGE_SW][base + 'Settings/StepSize'] = 1
        for svc, ch, name, kind in ((FRIDGE_T1, 'setpoint', 'Fridge', 1), (FRIDGE_T2, 'setpoint2', 'Freezer', 6)):
            base = '/SwitchableOutput/%s/' % ch
            s[svc] = {'/Mgmt/ProcessName': 'fridge_venus.py', '/ProductName': name, '/CustomName': name, '/Connected': 1,
                      '/TemperatureType': kind, '/Temperature': s[FRIDGE_SW][base + 'Measurement'],
                      '/Fridge/PoweredOn': on, '/Fridge/TargetTemperature': f[base + 'Dimming'],
                      '/Fridge/SupplyVoltage': v, '/Fridge/EcoMode': f['/SwitchableOutput/eco/State']}
        io = self.state[IO]
        s[IO] = {'/Mgmt/ProcessName': 'io_board.py', '/ProductName': 'I/O board', '/CustomName': 'I/O board',
                 '/Connected': 1, '/IoBoard/BatteryVoltage': v, '/IoBoard/BatteryLow': 0, '/IoBoard/Mains': 0,
                 '/IoBoard/Pitch': 0.8, '/IoBoard/Roll': -1.3, '/IoBoard/Moving': 0, '/IoBoard/RaiseMm': 87, '/IoBoard/Wheels': '[39, 0, 87, 48]',
                 '/IoBoard/UsbCharger': 'on', '/IoBoard/Out1Load': 0, '/IoBoard/Out2Load': 0, '/IoBoard/Firmware': '6.0.0', '/IoBoard/LastResult': 'ok'}
        for ch, name in (('ebl', '12 V system'), ('out1', 'Awning light'), ('out2', 'Water pump'), ('usb', 'USB socket')):
            base = '/SwitchableOutput/%s/' % ch
            s[IO][base + 'Name'] = name
            s[IO][base + 'State'] = io[base + 'State']
            s[IO][base + 'Status'] = 0
        dew = round(self.room - (100 - 54) / 5.0, 1)
        s[CLIMATE] = {'/Mgmt/ProcessName': 'io_board.py', '/ProductName': 'I/O board climate', '/CustomName': 'Living area',
                      '/Connected': 1, '/TemperatureType': 3, '/Temperature': round(self.room, 1), '/Humidity': 54.0,
                      '/DewPoint': dew}
        s[OUTSIDE] = {'/Mgmt/ProcessName': 'esp32_hydro_tank.py', '/ProductName': 'Temperature probe 2',
                      '/CustomName': 'Outside', '/Connected': 1, '/TemperatureType': 4, '/Temperature': round(self.outside, 1)}
        s[GAS_ALARM] = {'/Mgmt/ProcessName': 'io_board.py', '/ProductName': 'Input 1', '/CustomName': 'Gas alarm',
                        '/Connected': 1, '/State': 8, '/Alarm': 0}
        s[AIR] = {'/Mgmt/ProcessName': 'microsensor.py', '/ProductName': 'Micro sensor (air)', '/CustomName': 'Van air',
                  '/Connected': 1, '/TemperatureType': 2, '/Temperature': round(self.room - 0.4, 1), '/Humidity': 56.0,
                  '/CO2': 640 + int(40 * math.sin(now / 600.0))}
        s[SMART] = {'/ProductName': 'Shelly Plus 2PM', '/CustomName': 'Smart switch', '/Connected': 1}
        for ch, name in (('0', 'Starlink'), ('1', 'Battery heating')):
            base = '/SwitchableOutput/%s/' % ch
            s[SMART].update({base + 'Name': name, base + 'State': self.state[SMART][base + 'State'], base + 'Status': 0,
                             base + 'Settings/Type': 1, base + 'Settings/Group': 'Shelly', base + 'Settings/ShowUIControl': 1})
        s[GPS] = {'/ProductName': 'GPS (demo)', '/Connected': 1, '/Fix': 1, '/Position/Latitude': 52.3731,
                  '/Position/Longitude': 4.8922, '/Altitude': 2.0, '/Speed': 0.0, '/NrOfSatellites': 9}
        return s

    # ------------------------------------------------------------ commands
    def set(self, name, path, value):
        """A SetValue from the server: the simulation follows. True when the path can be set."""
        if name in self.state and path in self.state[name]:
            if path.endswith('/Hydro/Live'):
                self.state[name][path] = int(value)
            else:
                self.state[name][path] = value
            return True
        if name == FRESH and path == '/Hydro/Command':
            self.result = self.command(str(value))
            return True
        return False

    def command(self, c):
        """A command to the I/O extension (sender_cmd): the answer it would give."""
        if c.startswith('truma set'):
            self._cp_plus()
            t = self._tr
            if t and t['res'] == 'wait' and not t['st'][1]:          # not fetched yet: the new one replaces it
                t['merged'] += 1
            else:
                self._tr = t = {'id': (t['id'] if t else 0) + 1, 't0': self.clock(), 'st': [0, 0, 0, 0], 'res': 'wait',
                                'code': 0, 'offers': 0, 'merged': 0}
                self._tr_want = {}
            for part in c.split()[2:]:
                k, _, val = part.partition('=')
                if k == 'heat':
                    self._tr_want['heat'] = int(val == 'on')
                elif k == 'room' and val.isdigit():
                    self._tr_want['set'] = int(val)
                elif k in ('fan', 'water'):
                    self._tr_want[k] = val
            self._cp_plus()
            return 'ok truma ' + ' '.join(c.split()[2:])
        if c == 'truma':
            return json.dumps(self.truma())
        if c.startswith('grey threshold '):
            self.grey_thr = int(c.split()[-1])
            return 'ok grey threshold %d mV' % self.grey_thr
        if c == 'reboot':
            return 'ok reboot (demo)'
        return 'ok (demo)'


class _Obj(object):
    def __init__(self, bus, name, path):
        self.bus, self.name, self.path = bus, name, path

    def GetValue(self, dbus_interface=None, timeout=None, reply_handler=None, error_handler=None):
        values = self.bus.van.services().get(self.name, {})
        value = values if self.path == '/' else values.get(self.path)
        if self.path == '/' and self.name == SMART:
            value = list(values)                      # like the drivers that answer the root with no tree
        if reply_handler is not None:
            reply_handler(value)
            return None
        return value

    def GetItems(self, dbus_interface=None, timeout=None, reply_handler=None, error_handler=None):
        values = self.bus.van.services().get(self.name, {})
        items = dict((k, {'Value': v, 'Text': str(v)}) for k, v in values.items())
        if reply_handler is not None:
            reply_handler(items)
            return None
        return items

    def SetValue(self, value, dbus_interface=None, timeout=None):
        return 0 if self.bus.van.set(self.name, self.path, value) else -1


def van_with_history(recorder, now=None, span=3600):
    """A van that has already lived `span` seconds, its battery samples in `recorder` (the Battery page's graphs)."""
    now = time.time() if now is None else now
    van = DemoVan(now - span)
    t = now - span
    while t < now:
        values = van.services(t)
        for name in values:
            if name.startswith(ROOT + 'battery.'):
                recorder.add(name, values[name], now=t)
        t += recorder.interval
    return van


class DemoBus(object):
    """The bus as the page server uses it, answered by the simulated van for the services it has.
    water_service: the name the mods page expects for the I/O extension's tank (config [esp32] service)."""

    def __init__(self, real=None, van=None, water_service=FRESH):
        self._real = real
        self.van = van or DemoVan()
        self.alias = {}                               # outside name -> the van's name
        if water_service and water_service != FRESH:
            self.alias = {water_service: FRESH, water_service + '_grey': GREY}
        self._out = dict((v, k) for k, v in self.alias.items())

    def real(self):
        if callable(self._real):
            self._real = self._real()
        return self._real

    def _ours(self, name):
        name = self.alias.get(name, name)
        return name if name in self.van.services() else None

    def list_names(self):
        return sorted(self._out.get(n, n) for n in self.van.services())

    def get_object(self, name, path='/', introspect=True, **kw):
        ours = self._ours(name)
        if ours:
            return _Obj(self, ours, path)
        return self.real().get_object(name, path, introspect=introspect, **kw)

    def call_blocking(self, name, path, iface, method, sig, args, timeout=None, **kw):
        ours = self._ours(name)
        if ours:
            if method == 'SetValue':
                return 0 if self.van.set(ours, path, args[0]) else -1
            if method == 'GetValue':
                return _Obj(self, ours, path).GetValue()
            return None
        return self.real().call_blocking(name, path, iface, method, sig, args, timeout=timeout, **kw)

    def __getattr__(self, attr):                     # publishing a service, signals: the real bus
        if attr.startswith('_') or attr in ('van', 'alias'):
            raise AttributeError(attr)
        return getattr(self.real(), attr)


def usage_ledger(now, soc=75.0, fresh_l=57.0, grey_l=20.0, gas_pct=46.0):
    """A made-up fortnight for the tests and the browser tests: sunny days, a drive on day 4, water and gas going down. Pure."""
    led = us.Ledger()
    t0 = int(now) - 14 * 86400
    t0 -= t0 % 600
    level, fresh, grey, gas = 70.0, 95.0, 5.0, 70.0
    for t in range(t0, int(now), 600):
        lt = time.localtime(t)
        hr = lt.tm_hour + lt.tm_min / 60.0
        day = (t - t0) // 86400
        sun = max(0.0, math.sin((hr - 6) / 14.0 * math.pi)) * (380 if day % 5 else 150)
        load = 70 + (180 if 18 <= hr < 22 else 0) + (120 if 7 <= hr < 8 else 0)
        alt = 600.0 if day == 4 and 10 <= hr < 13 else 0.0
        w = sun + alt - load
        level = max(15.0, min(100.0, level + w / 3600.0 / 3600.0 * 100.0 * 600))
        if 7 <= hr < 22:
            fresh -= 0.45
            grey += 0.35
        if 7 <= hr < 9 or 18 <= hr < 19.5:
            gas -= 0.12
        if fresh < 15:
            fresh = 100.0
        if grey > 75:
            grey = 4.0
        for sub in (0, 60, 120, 180, 240, 300, 360, 420, 480, 540):
            led.add(t + sub, {'soc': round(level, 1), 'w': w, 'solar_w': sun, 'alt_w': alt,
                              'fresh_l': round(fresh, 1), 'grey_l': round(grey, 1), 'gas_pct': round(gas, 1)})
    return led


# a made-up week for the level graphs, ending at the simulated van's level now
# kind -> (% per day, low end, high end, capacity in litres); positive: it empties, negative: it fills
DEMO_LEVEL = {'fresh': (14.0, 18.0, 100.0, 100.0), 'grey': (-11.0, 4.0, 88.0, 80.0), 'gas': (3.0, 8.0, 95.0, 11.0)}


# The test van's two micro sensors: an air sensor (DemoBus publishes its Venus OS service, microsensor_a1b2c3)
# and a presence radar in the cab. Pure: the same `now` gives the same values.
DEMO_MS = (('a1b2c3', 'air', 'Van air', '192.168.0.51'), ('d4e5f6', 'presence', 'Cab radar', '192.168.0.52'))


def demo_ms_status(kind, now, armed=False):
    if kind == 'air':
        co2 = int(640 + 40 * math.sin(now / 600.0))
        return {'type': 'air', 'fw': '1.0.1', 'air': {'ok': True, 'co2': co2, 't': 20.4, 'rh': 56,
                                                       'level': 'good' if co2 < 1000 else 'warn'}}
    present = int(now // 120) % 3 != 0                  # someone moves about two minutes out of three
    return {'type': 'presence', 'fw': '1.0.1',
            'radar': {'ok': True, 'present': present, 'moving': present, 'mv_cm': 180 if present else 0, 'still': False, 'st_cm': 0},
            'alarm': {'armed': bool(armed), 'intrusion': False, 'state': 'armed' if armed else 'disarmed'}}


def demo_microsensors(now, armed=False):
    """The nodes as /api/microsensors lists them."""
    return [{'id': nid, 'section': 'microsensor_' + nid, 'type': kind, 'name': name, 'address': ip,
             'status': demo_ms_status(kind, now, armed), 'summary': ms.node_summary(demo_ms_status(kind, now, armed)),
             'age': 2, 'online': True, 'error': '', 'fw': '1.0.1', 'co2_notify': 'warning', 'update': False,
             'intrusion_alarm': 'no'} for nid, kind, name, ip in DEMO_MS]


def demo_ms_history(kind, now, days=7):
    """A simulated week in 15-min points like microsensor_link.hist_add: air [t, co2, t, rh, n],
    presence [t, seen, intrusion, n] (people around in the evening and the morning)."""
    step, out = ms.HIST_STEP_S, []
    end = int(now // step * step)
    for t in range(end - days * 86400 + step, end + 1, step):
        hour = time.localtime(t).tm_hour
        home = hour >= 17 or hour < 9
        if kind == 'air':
            co2 = 520 + (380 if home and hour < 7 else 180 if home else 40) + 30 * math.sin(t / 5000.0)
            out.append([t, round(co2), 20.5 if home else 17.5, 55 if home else 50, 3])
        else:
            out.append([t, 1.0 if home and hour not in (1, 2, 3, 4, 5) else 0.0, 0.0, 3])
    return out


def demo_ms_activity(now, days=7):
    """The radar's log like microsensor_link.activity_add, matching demo_ms_history: someone comes and goes in
    the evening and the morning (a few minutes off the 15-min slots), and one intrusion alarm two nights ago."""
    ev, st = [], {'present': False, 'intrusion': False}
    end = int(now // 60 * 60)
    for t in range(end - days * 86400, end + 1, 60):
        hour = time.localtime(t).tm_hour
        home = (hour >= 17 or hour < 9) and hour not in (1, 2, 3, 4, 5) and not (hour == 20 and time.localtime(t).tm_min < 25)
        ms.activity_add(ev, st, t, [1.0 if home else 0.0, 1.0 if end - 2 * 86400 <= t < end - 2 * 86400 + 60 else 0.0])
    return ev


def demo_level_history(kind, level_now, now, window, step=600):
    """[[t, level, litres], ...] every `step` s over `window` s: a steady use with a refill (or an emptying) (pure)."""
    rate, lo, hi, cap = DEMO_LEVEL[kind]
    span = hi - lo
    now_level = level_now if isinstance(level_now, (int, float)) else (lo + hi) / 2
    rows = []
    for k in range(int(window // step) - 1, -1, -1):        # the last row is now
        t = now - k * step
        x = now_level + rate * k * step / 86400.0           # going back in time: fuller (fresh, gas) or emptier (grey)
        x = lo + (x - lo) % span if rate > 0 else hi - (hi - x) % span
        rows.append([int(t), round(x, 1), round(cap * x / 100.0, 1)])
    return rows


BACKUP_SSID = 'Van phone'


def seed(app, now=None):
    """Put the test van into a page server (web_ui.App) the way the Pi would have it: the bus answered by the van,
    a week of tank levels, a fortnight of usage, two micro sensors with their state and history files."""
    now = time.time() if now is None else now
    van = van_with_history(app.recorder, now=now)
    import web_ui
    app._bus = DemoBus(web_ui.dbus.SystemBus, van=van, water_service=app.water_service_name())   # the rest: the fake D-Bus
    services = van.services(now)
    store = app.starlink.store
    levels = {'fresh': services.get(FRESH, {}).get('/Level'), 'grey': services.get(GREY, {}).get('/Level'),
              'gas': services.get(GAS, {}).get('/Level')}
    for kind, level in levels.items():
        for row in demo_level_history(kind, level, int(now), 7 * 86400):
            store.add_series(kind, row if kind != 'gas' else row + [None], keep=4500)
    store.save()
    led = usage_ledger(now)
    led.save(app.usage_path())
    app._usage = None
    # the backup Wi-Fi (the phone's hotspot): the Pi and the I/O extension have it, the air sensor too,
    # the radar's firmware is too old for it
    with open(app.driver_config, 'a') as f:
        f.write('\n[backup_wifi]\nssid = %s\npassword = van-phone-1\n' % BACKUP_SSID)
        for nid, kind, name, ip in DEMO_MS:
            f.write('\n[microsensor_%s]\ntype = %s\nname = %s\ncustom_name = %s\nhost = %s\n' % (nid, kind, name, name, ip))
    app.CONNMAN_DIRS = (os.path.join(app.state_dir, 'connman'),)
    os.makedirs(app.CONNMAN_DIRS[0], exist_ok=True)
    # Settings -> Wi-Fi: what connman and Venus OS would say
    app.wifi_services = lambda: [
        {'name': 'Starlink', 'id': 'wifi_a', 'path': '/net/connman/service/wifi_a', 'state': 'online', 'strength': 72, 'saved': True, 'security': ['psk']},
        {'name': BACKUP_SSID, 'id': 'wifi_b', 'path': '/net/connman/service/wifi_b', 'state': 'idle', 'strength': 55, 'saved': False, 'security': ['psk']},
        {'name': 'Campsite guest', 'id': 'wifi_c', 'path': '/net/connman/service/wifi_c', 'state': 'idle', 'strength': 30, 'saved': False, 'security': []}]
    app.net_ap = lambda: 1
    app.net_cable = lambda: False
    van.wifi_backup = BACKUP_SSID
    for nid, kind, name, ip in DEMO_MS:
        status = dict(demo_ms_status(kind, now), net={'bk': BACKUP_SSID} if kind == 'air' else {})
        ms.write_json(ms.state_path(app.state_dir, nid), {'status': status, 'ok_time': now, 'address': ip})
        ms.write_json(ms.hist_path(app.state_dir, nid), demo_ms_history(kind, now))
        if kind == 'presence':
            ms.write_json(ms.activity_path(app.state_dir, nid), demo_ms_activity(now))
    return van
