#!/usr/bin/env python3
"""
Settings web page for the Venus OS mods.

  http://<pi>:8088/      (port and password: [web] section of config.ini)

* edit our drivers' config.ini (fridge, gas, water tank) in forms
* edit dbus-serialbattery's config.ini with all its documented settings
* see the live values, driver status and logs, restart drivers, reboot

Without a password the page is read-only. Everything that changes something
needs the password (HTTP basic auth) and a custom request header (so another
web page cannot trigger changes through your browser).

Uses only the Python modules that exist on Venus OS, a minimal HTTP server on
the GLib main loop and the system D-Bus. No pip packages.
"""

import argparse
import configparser
import glob
import json
import math
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import dbus  # noqa: E402
from dbus.mainloop.glib import DBusGMainLoop  # noqa: E402
from gi.repository import GLib  # noqa: E402

import battery_debug  # noqa: E402
import camera_store  # noqa: E402
import config_tools as ct  # noqa: E402
import devices  # noqa: E402
import microsensor_link as ms  # noqa: E402
import rawlog  # noqa: E402
import security  # noqa: E402
import netmon  # noqa: E402
import notifier  # noqa: E402
import starlink  # noqa: E402
import starlink_hub  # noqa: E402
import wifi_power  # noqa: E402
import routes_system  # noqa: E402
import routes_maint  # noqa: E402
import routes_usage  # noqa: E402
import routes_rules  # noqa: E402
import routes_truma  # noqa: E402
import routes_ioext  # noqa: E402
import truma_job  # noqa: E402
import routes_wifi  # noqa: E402
import routes_updates  # noqa: E402
import backup_wifi  # noqa: E402
from web_core import (  # noqa: E402,F401  re-exported: other modules and the tests use web_ui.<name>
    TAI64_OFFSET, json_str, to_json, _B64, b64decode, urldecode, parse_form, tai64n_to_epoch, decode_log, SVSTAT_RE, parse_svstat, Response, jsonr, Request, STATUS, build_response, BUS_ITEM,
    gzip_bytes, accepts_gzip, maybe_gzip, Later)

log = logging.getLogger('web_ui')

VERSION = '2.38.0'   # Venus OS mods version, shown at the top of the page
# digitalinput /State as Venus OS shows it; DI_ACTIVE: the states that mean "on" / "active"
DI_STATES = {0: 'low', 1: 'high', 2: 'off', 3: 'on', 4: 'no', 5: 'yes', 6: 'open', 7: 'closed',
             8: 'ok', 9: 'alarm', 10: 'running', 11: 'stopped'}
DI_ACTIVE = (1, 3, 5, 7, 9, 10)
VAN_ALARM = 'van_alarm'        # com.victronenergy.digitalinput.van_alarm: the alarm in Venus OS
OUR_PROCESSES = ('mopeka_venus.py', 'esp32_hydro_tank.py', 'fridge_venus.py', 'io_board.py', 'microsensor.py')
LAN_RANGES = ('192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12', '100.64.0.0/10')   # incl. Tailscale
MAX_BODY = 1024 * 1024
CSRF_HEADER = 'x-requested-with'
CSRF_VALUE = 'venussettings'
def unwrap(v):
    """dbus types -> plain python; Victron's invalid value (empty array) -> None."""
    if isinstance(v, dbus.Boolean):
        return bool(v)
    if isinstance(v, (dbus.Array, list, tuple)):
        return None if len(v) == 0 else [unwrap(x) for x in v]
    if isinstance(v, dbus.Dictionary):
        return dict((str(k), unwrap(x)) for k, x in v.items())
    if isinstance(v, (dbus.Byte, dbus.Int16, dbus.UInt16, dbus.Int32, dbus.UInt32,
                      dbus.Int64, dbus.UInt64)):
        return int(v)
    if isinstance(v, dbus.Double):
        return float(v)
    if isinstance(v, (dbus.String, dbus.ObjectPath, dbus.Signature)):
        return str(v)
    return v


# ---------------------------------------------------------------- dashboard data
# Victron enums the dashboard needs
CHARGE_STATES = {0: 'Off', 1: 'Low power', 2: 'Fault', 3: 'Bulk', 4: 'Absorption', 5: 'Float', 6: 'Storage',
                 7: 'Equalize', 8: 'Passthru', 9: 'Inverting', 10: 'Assisting', 11: 'Power supply',
                 245: 'Starting', 247: 'Repeated absorption', 252: 'External control'}
FLUIDS = {0: 'fuel', 1: 'fresh', 2: 'waste', 3: 'livewell', 4: 'oil', 5: 'black', 6: 'gasoline', 7: 'diesel',
          8: 'lpg', 9: 'lng', 10: 'hydraulic', 11: 'raw'}
TEMP_KINDS = {0: 'battery', 1: 'fridge', 2: 'generic', 3: 'room', 4: 'outdoor', 5: 'waterheater', 6: 'freezer'}
SOURCE_KINDS = {'solarcharger': 'solar', 'dcdc': 'alternator', 'alternator': 'alternator', 'charger': 'shore',
                'vebus': 'shore', 'multi': 'shore', 'acsystem': 'shore'}


SWITCHABLE = ('solarcharger', 'dcdc')               # on/off through /Mode (1 on, 4 off)
# Orion XS (com.victronenergy.dcdc), Victron's D-Bus docs: /Mode 1 on, 4 off; /State 3-7 = charging
# (Bulk, Absorption, Float, Storage, Equalize), 11 = power supply mode (not charging the battery);
# /DeviceOffReason bits say why it is off (0x80: its engine detection sees the engine off)
ORION_CHARGING = (3, 4, 5, 6, 7)
OFF_REASONS = ((0x01, 'no input power'), (0x02, 'switched off'), (0x04, 'switched off remotely'),
               (0x08, 'remote input off'), (0x10, 'internal condition'), (0x40, 'BMS'), (0x80, 'engine off'),
               (0x100, 'reading the input voltage'), (0x200, 'too cold'), (0x800, 'low battery'))


def orion_charging(v):
    """True while an Orion XS charges the house battery (the engine runs)."""
    return v.get('/Mode') in (1, None) and v.get('/State') in ORION_CHARGING


def off_reason(v):
    bits = v.get('/DeviceOffReason')
    if not isinstance(bits, int) or isinstance(bits, bool) or not bits:
        return ''
    return ', '.join(t for b, t in OFF_REASONS if bits & b)
MULTI_MODES = (1, 2, 3, 4)                          # charger only, inverter only, on, off
ALARM_PATH = re.compile(r'^/Alarms/([A-Za-z0-9]+)(?:/State)?$')


def _words(name):
    """'LowVoltage' -> 'low voltage'."""
    return re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', name).lower()


def _first_num(values, *paths):
    for p in paths:
        if _num(values.get(p)) is not None:
            return values.get(p)
    return None


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _name(values, fallback):
    return values.get('/CustomName') or values.get('/ProductName') or fallback


def _litres(m3, cap_m3):
    """m3 -> litres; one decimal for small tanks such as an 11 L gas bottle."""
    if m3 is None:
        return None
    return round(m3 * 1000, 1 if cap_m3 is not None and cap_m3 < 0.02 else 0)


CLIMATE_STEP_S = 900                        # the dashboard's 7-day climate graph: one point per 15 min
CLIMATE_KEEP = 7 * 24 * 4


def climate_row(d, now):
    """[time, inside °C, inside %RH, outside °C, CO2 ppm] from dashboard_data(), or None when nothing is known."""
    i, o = d.get('inside') or {}, d.get('outside') or {}
    air = next((a for a in d.get('air') or [] if a.get('connected')), {})
    row = [int(now), _num(i.get('c')), _num(i.get('rh')), _num(o.get('c')), _num(air.get('co2'))]
    return row if any(x is not None for x in row[1:]) else None


def fresh_unused(v):
    """The I/O extension's fresh water sensor is set to "not used" (firmware 5.26): its tank service only carries
    the link to the board then, and the pages leave the tank out."""
    try:
        return 'fresh' in json.loads(v.get('/Hydro/Unused') or '[]')
    except (TypeError, ValueError):
        return False


def wheels_mm(text):
    """/IoBoard/Wheels: mm to raise the front left, front right, rear left and rear right wheel, or None."""
    try:
        w = [_num(x) for x in json.loads(text or '[]')]
    except (TypeError, ValueError):
        return None
    return w if len(w) == 4 and None not in w else None


def dashboard_data(services, relays=None):
    """[(service, values)] from D-Bus -> what the dashboard page shows. Pure, so it is tested without D-Bus.
    relays: {n: {'function': int, 'name': str}} of the GX relays (from localsettings), or None."""
    by_kind = {}
    for name, values in services:
        by_kind.setdefault(name.split('.')[2] if name.count('.') >= 2 else '', []).append((name, values))

    # battery: the system service has the one Venus OS shows; else the first battery monitor
    sysv = (by_kind.get('system') or [(None, {})])[0][1]
    battery = None
    if _num(sysv.get('/Dc/Battery/Soc')) is not None or _num(sysv.get('/Dc/Battery/Voltage')) is not None:
        battery = {'soc': sysv.get('/Dc/Battery/Soc'), 'v': sysv.get('/Dc/Battery/Voltage'),
                   'a': sysv.get('/Dc/Battery/Current'), 'w': sysv.get('/Dc/Battery/Power'),
                   'ttg': sysv.get('/Dc/Battery/TimeToGo'), 'c': sysv.get('/Dc/Battery/Temperature'), 'name': 'Battery'}
    for name, v in by_kind.get('battery', []):
        if v.get('/Connected') == 0:
            continue
        mine = {'soc': v.get('/Soc'), 'v': v.get('/Dc/0/Voltage'), 'a': v.get('/Dc/0/Current'),
                'w': v.get('/Dc/0/Power'), 'ttg': v.get('/TimeToGo'), 'c': v.get('/Dc/0/Temperature'),
                'name': _name(v, 'Battery')}
        if battery is None:
            battery = mine
        else:
            for k in mine:                       # fill what the system service leaves out
                if battery.get(k) is None:
                    battery[k] = mine[k]
        break
    if battery is not None and battery.get('w') is None and None not in (_num(battery.get('v')), _num(battery.get('a'))):
        battery['w'] = round(battery['v'] * battery['a'], 1)

    # charging sources: every charger-like device, with its DC current into the battery
    sources = []
    for kind, label in SOURCE_KINDS.items():
        for name, v in by_kind.get(kind, []):
            if v.get('/Connected') == 0:
                continue
            a = _num(v.get('/Dc/0/Current'))
            volts = _num(v.get('/Dc/0/Voltage'))
            w = _num(v.get('/Yield/Power')) if kind == 'solarcharger' else _num(v.get('/Dc/0/Power'))
            if w is None and None not in (a, volts):
                w = round(a * volts, 1)
            state = v.get('/State')
            if kind in ('vebus', 'multi', 'acsystem'):
                if not v.get('/Ac/ActiveIn/Connected'):
                    continue                         # an inverter without shore power is no source
                a = _num(v.get('/Dc/0/Current'))
            sources.append({'kind': label, 'name': _name(v, label.title()), 'a': a, 'w': w, 'service': name,
                            'state': CHARGE_STATES.get(state, '') if isinstance(state, int) else '',
                            'mode': v.get('/Mode') if kind in SWITCHABLE else None,
                            'can_switch': kind in SWITCHABLE and v.get('/Mode') in (1, 4),
                            'in_v': _num(v.get('/Dc/In/V')) if kind == 'dcdc' else None,
                            'charging': orion_charging(v) if kind == 'dcdc' else None,
                            'off_reason': off_reason(v) if kind == 'dcdc' else None,
                            'error': v.get('/ErrorCode') or 0 if kind == 'dcdc' else None,
                            'pv_w': _num(v.get('/Yield/Power')) if kind == 'solarcharger' else None,
                            'today_kwh': _num(v.get('/History/Daily/0/Yield')) if kind == 'solarcharger' else None,
                            'active': bool((a or 0) > 0.2 or (w or 0) > 2)})
    # the I/O board sees the EBL's mains: its built-in charger has no current reading
    io = next((v for name, v in by_kind.get('switch', []) if v.get('/Mgmt/ProcessName') == 'io_board.py'), {})
    if io.get('/IoBoard/Mains') and 'ebl' not in json.loads(io.get('/IoBoard/Unused') or '[]') and not any(s['kind'] == 'shore' for s in sources):
        sources.append({'kind': 'shore', 'name': 'Shore power (EBL)', 'a': None, 'w': None, 'state': 'Mains on',
                        'pv_w': None, 'today_kwh': None, 'active': True})
    order = {'solar': 0, 'alternator': 1, 'shore': 2}
    sources.sort(key=lambda s: (order.get(s['kind'], 9), s['name']))
    charge_a = sum(s['a'] for s in sources if _num(s['a']) is not None)
    # starter battery: a battery monitor's second input (SmartShunt/BMV aux = starter), else the Orion's input side
    starter_v = next((_num(v.get('/Dc/1/Voltage')) for name, v in by_kind.get('battery', [])
                      if _num(v.get('/Dc/1/Voltage')) is not None), None)
    if starter_v is None:
        starter_v = next((s['in_v'] for s in sources if s.get('in_v') is not None), None)

    # MultiPlus (VE.Bus): mode and shore current limit
    multi = None
    for name, v in by_kind.get('vebus', []):
        state = v.get('/State')
        multi = {'service': name, 'name': _name(v, 'MultiPlus'), 'mode': v.get('/Mode'),
                 'mode_ok': v.get('/ModeIsAdjustable') != 0 and v.get('/Mode') in MULTI_MODES,
                 'state': CHARGE_STATES.get(state, '') if isinstance(state, int) else '',
                 'ac_in': bool(v.get('/Ac/ActiveIn/Connected')),
                 'ac_in_w': _first_num(v, '/Ac/ActiveIn/P', '/Ac/ActiveIn/L1/P'),
                 'ac_out_w': _first_num(v, '/Ac/Out/P', '/Ac/Out/L1/P'),
                 'limit_a': _num(v.get('/Ac/ActiveIn/CurrentLimit')),
                 'limit_ok': v.get('/Ac/ActiveIn/CurrentLimitIsAdjustable') != 0 and _num(v.get('/Ac/ActiveIn/CurrentLimit')) is not None}
        break

    # BMS cells (dbus-serialbattery)
    bms = None
    for name, v in by_kind.get('battery', []):
        cells = sorted((int(k[len('/Voltages/Cell'):]), x) for k, x in v.items()
                       if k.startswith('/Voltages/Cell') and k[len('/Voltages/Cell'):].isdigit() and _num(x) is not None)
        if not cells and _num(v.get('/System/MinCellVoltage')) is None:
            continue
        vals = [x for i, x in cells]
        lo = _num(v.get('/System/MinCellVoltage')) or (min(vals) if vals else None)
        hi = _num(v.get('/System/MaxCellVoltage')) or (max(vals) if vals else None)
        bms = {'service': name, 'name': _name(v, 'Battery'), 'cells': vals, 'cell_min': lo, 'cell_max': hi,
               'diff_mv': round((hi - lo) * 1000) if None not in (lo, hi) else None,
               'temp': _num(v.get('/Dc/0/Temperature')), 'allow_charge': v.get('/Io/AllowToCharge'),
               'allow_discharge': v.get('/Io/AllowToDischarge'), 'cycles': v.get('/History/ChargeCycles'),
               'balancing': [bool(v.get('/Balances/Cell%d' % i)) for i, x in cells],
               'details': bms_details(v)}
        break

    # I/O board outputs and the fridge (their own switch services)
    try:                                   # parts set to "not used" on the board: never shown (also before a restart)
        io_unused = set(json.loads(io.get('/IoBoard/Unused') or '[]'))
    except (TypeError, ValueError):
        io_unused = set()
    switches = []
    for ch in ('ebl', 'out1', 'out2', 'usb'):
        base = '/SwitchableOutput/%s/' % ch
        if base + 'Name' in io and ch not in io_unused:
            switches.append({'output': ch, 'name': io.get(base + 'Settings/CustomName') or io.get(base + 'Name'),
                             'state': io.get(base + 'State'), 'available': io.get(base + 'Status') != 0x20,
                             'load': io.get('/IoBoard/Out%sLoad' % ch[-1]) if ch in ('out1', 'out2') else None})
    fridge = None
    fv = next((v for name, v in by_kind.get('switch', []) if v.get('/Mgmt/ProcessName') == 'fridge_venus.py'), None)
    if fv:
        zones = []
        for ch in ('setpoint', 'setpoint2'):
            base = '/SwitchableOutput/%s/' % ch
            if base + 'Name' in fv:
                zones.append({'output': ch, 'name': fv.get(base + 'Settings/CustomName') or fv.get(base + 'Name'),
                              'target': _num(fv.get(base + 'Dimming')), 'current': _num(fv.get(base + 'Measurement')),
                              'min': _num(fv.get(base + 'Settings/DimmingMin')), 'max': _num(fv.get(base + 'Settings/DimmingMax')),
                              'step': _num(fv.get(base + 'Settings/StepSize')) or 1})
        fridge = {'power': fv.get('/SwitchableOutput/power/State'), 'eco': fv.get('/SwitchableOutput/eco/State'),
                  'zones': zones, 'connected': fv.get('/Connected') != 0}

    # every other on/off switch of Venus OS (switch pane): e.g. a Starlink or battery heater relay
    vswitches = []
    for name, v in by_kind.get('switch', []):
        if v.get('/Mgmt/ProcessName') in OUR_SWITCH_PROCESSES:
            continue                                    # I/O board, fridge, Truma: on their own pages
        for ch in sorted({k.split('/')[2] for k in v if k.startswith('/SwitchableOutput/') and k.count('/') >= 3}):
            base = '/SwitchableOutput/%s/' % ch
            if not venus_onoff(v, base):
                continue                                # only on/off and push outputs that Venus OS shows
            vswitches.append({'service': name, 'output': ch, 'push': v.get(base + 'Settings/Type') == 0,
                              'name': v.get(base + 'Settings/CustomName') or v.get(base + 'Name') or ch,
                              'group': v.get(base + 'Settings/Group') or _name(v, ''), 'state': v.get(base + 'State'),
                              'available': v.get(base + 'Status') != 0x20})
    # the GX device's own relays, when Venus OS has them on "manual"
    for n, r in sorted((relays or {}).items()):
        if r.get('function') == RELAY_MANUAL and '/Relay/%d/State' % n in sysv:
            vswitches.append({'service': 'relay', 'output': str(n), 'name': r.get('name') or 'Relay %d' % (n + 1),
                              'group': 'GX relays', 'state': sysv.get('/Relay/%d/State' % n), 'available': True})

    # inputs: the I/O board's (mains, inputs 1-3...) and the GX device's digital inputs, for the Switches page
    inputs = []
    for name, v in by_kind.get('digitalinput', []):
        if v.get('/Mgmt/ProcessName') == 'esp32_hydro_tank.py' or name.endswith('.' + VAN_ALARM):
            continue
        if v.get('/Mgmt/ProcessName') == 'io_board.py' and name.rsplit('_', 1)[-1] in io_unused:
            continue
        state = v.get('/State')
        if not isinstance(state, int) or isinstance(state, bool):
            continue
        inputs.append({'name': _name(v, 'Input'), 'state': DI_STATES.get(state, str(state)), 'on': state in DI_ACTIVE,
                       'alarm': v.get('/Alarm') if isinstance(v.get('/Alarm'), int) else 0,
                       'group': {'io_board.py': 'I/O extension', 'microsensor.py': 'Micro sensor'}.get(
                           v.get('/Mgmt/ProcessName'), 'Venus OS')})
    inputs.sort(key=lambda x: (x['group'] != 'I/O extension', x['name'] != 'Mains', x['name']))

    # van level from the I/O board's tilt sensor
    van_level = None
    if 'tilt' not in io_unused and _num(io.get('/IoBoard/Pitch')) is not None and _num(io.get('/IoBoard/Roll')) is not None:
        van_level = {'pitch': _num(io.get('/IoBoard/Pitch')), 'roll': _num(io.get('/IoBoard/Roll')),
                 'raise_mm': _num(io.get('/IoBoard/RaiseMm')), 'wheels': wheels_mm(io.get('/IoBoard/Wheels')),
                 'moving': bool(io.get('/IoBoard/Moving'))}

    # alarms: digital inputs (gas alarm...) and the /Alarms/* of every device
    alarms = []
    for name, v in by_kind.get('digitalinput', []):
        if v.get('/Mgmt/ProcessName') == 'esp32_hydro_tank.py':
            continue                                    # the Truma code, shown with the heater
        if name.endswith('.' + VAN_ALARM):
            continue                                    # the van's alarm: the dashboard shows it itself (security)
        level = v.get('/Alarm')
        if isinstance(level, int) and level > 0:
            alarms.append({'lvl': 'e' if level >= 2 else 'w', 'text': _name(v, 'Input') + ': alarm'})
    for name, v in services:
        for path, level in sorted(v.items()):
            m = ALARM_PATH.match(path)
            if m and isinstance(level, int) and not isinstance(level, bool) and level > 0:
                alarms.append({'lvl': 'e' if level >= 2 else 'w',
                               'text': '%s: %s' % (_name(v, name.split('.')[-1]), _words(m.group(1)))})

    # temperatures
    temps, inside, outside = [], None, None
    for name, v in by_kind.get('temperature', []):
        c = _num(v.get('/Temperature'))
        t = {'name': _name(v, 'Temperature'), 'c': c, 'rh': _num(v.get('/Humidity')),
             'kind': TEMP_KINDS.get(v.get('/TemperatureType'), 'generic'),
             'connected': v.get('/Connected') != 0 and c is not None,
             'io_board': v.get('/Mgmt/ProcessName') == 'io_board.py',
             'bottle': v.get('/Mgmt/ProcessName') == 'mopeka_venus.py'}
        temps.append(t)
    live = [t for t in temps if t['connected']]
    # micro sensors (air): CO2 next to temperature and humidity
    air = [{'name': _name(v, 'Air'), 'co2': _num(v.get('/CO2')), 'c': _num(v.get('/Temperature')),
            'rh': _num(v.get('/Humidity')), 'connected': v.get('/Connected') != 0 and _num(v.get('/CO2')) is not None}
           for name, v in by_kind.get('temperature', []) if v.get('/Mgmt/ProcessName') == 'microsensor.py']
    inside = next((t for t in live if t['io_board']), None) or next((t for t in live if t['kind'] == 'room'), None)
    # the gas bottle's temperature (Mopeka) is close to the outside one: only when there is no real sensor
    outside = next((t for t in live if t['kind'] == 'outdoor' and not t['bottle']), None) or \
        next((t for t in live if t['kind'] == 'outdoor'), None)

    # tanks
    tanks = []
    for name, v in by_kind.get('tank', []):
        if name == 'com.victronenergy.tank.starlink':          # the dish's link quality, shown as a level
            continue
        if fresh_unused(v):
            continue                                    # the board's pressure sensor is set to "not used"
        level = _num(v.get('/Level'))
        rem, cap = _num(v.get('/Remaining')), _num(v.get('/Capacity'))
        tanks.append({'name': _name(v, 'Tank'), 'level': level,
                      'fluid': FLUIDS.get(v.get('/FluidType'), 'fuel'),
                      'litres': _litres(rem, cap), 'capacity': _litres(cap, cap),
                      'connected': v.get('/Connected') != 0 and level is not None})
    forder = {'fresh': 0, 'waste': 1, 'black': 2, 'lpg': 3}
    tanks.sort(key=lambda t: (forder.get(t['fluid'], 9), t['name']))

    # Truma: the water driver keeps the heater's last answer as JSON
    truma = None
    for name, v in by_kind.get('tank', []):
        raw = v.get('/Hydro/Truma')
        if raw:
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if isinstance(d, dict):
                truma = {k: d.get(k) for k in ('lin', 'room', 'set', 'heat', 'water', 'wt', 'fan', 'err', 'ecls',
                                                'sim', 'pend', 'energy', 'burn', 'sch', 'op', 'v', 'ago')}
                truma['live'] = d.get('lin') == 'ok'
                break
    if inside is None and truma and truma['live'] and _num(truma.get('room')) is not None:
        inside = {'name': 'Truma room', 'c': truma['room'], 'rh': None, 'kind': 'room', 'connected': True, 'io_board': False}

    return {'battery': battery, 'sources': sources, 'charge_a': round(charge_a, 1) if sources else None,
            'dc_load_w': _num(sysv.get('/Dc/System/Power')),
            'inside': inside, 'outside': outside, 'temps': temps, 'tanks': tanks, 'truma': truma,
            'multi': multi, 'bms': bms, 'switches': switches, 'vswitches': vswitches, 'fridge': fridge, 'alarms': alarms,
            'inputs': inputs, 'level': van_level, 'air': air, 'starter_v': starter_v}


def sun_times(lat, lon, when):
    """(sunrise, sunset) as epoch seconds for the day of `when` at the position, or (None, None) in polar
    day or night. NOAA's simplified equations: within a minute or two, plenty for "is it evening"."""
    day = int(when // 86400)
    jd = day + 2440587.5 + 0.5 - lon / 360.0            # Julian date of local noon
    n = jd - 2451545.0
    mean = (280.46 + 0.9856474 * n) % 360
    anomaly = math.radians((357.528 + 0.9856003 * n) % 360)
    ecl_lon = math.radians(mean + 1.915 * math.sin(anomaly) + 0.020 * math.sin(2 * anomaly))
    obliq = math.radians(23.439 - 0.0000004 * n)
    decl = math.asin(math.sin(obliq) * math.sin(ecl_lon))
    ra = math.degrees(math.atan2(math.cos(obliq) * math.sin(ecl_lon), math.cos(ecl_lon))) % 360
    eq_time = 4 * (((mean - ra + 180) % 360) - 180)       # minutes
    cos_h = ((math.sin(math.radians(-0.833)) - math.sin(math.radians(lat)) * math.sin(decl)) /
             (math.cos(math.radians(lat)) * math.cos(decl)))
    if not -1 <= cos_h <= 1:
        return None, None
    half = math.degrees(math.acos(cos_h)) * 4             # minutes from noon to sunset
    noon = day * 86400 + (720 - 4 * lon - eq_time) * 60
    return int(noon - half * 60), int(noon + half * 60)


PHONE_MIN, PHONE_MAX = 40, 80          # the phone's battery is kept between these by switching the USB socket
PHONE_SILENT_S = 20 * 60               # no report this long: the socket goes back on, the phone must never run flat


# io_board.py (switches, climate, tilt) and esp32_hydro_tank.py (tanks) read the same board: one entry
DEVICE_PROCESSES = (('io_board.py', 'I/O extension', 'ioext'), ('esp32_hydro_tank.py', 'I/O extension', 'ioext'),
                    ('fridge_venus.py', 'Fridge', 'fridge'), ('mopeka_venus.py', 'Gas', 'gas'))


def device_list(services, ms_nodes=(), phone_age=None):
    """The header's Devices list: [{'name', 'kind', 'ok', 'ago', 'note'}], the I/O board first.
    services: [(D-Bus name, values)]; one entry per board, fridge or gas sensor (several services each),
    micro sensors from /api/microsensors' nodes (with their age), the display phone from its last report."""
    out, seen = [], {}
    for name, v in services:
        proc = v.get('/Mgmt/ProcessName') or ''
        hit = next((d for d in DEVICE_PROCESSES if d[0] == proc), None)
        if hit:
            # one of each board, one fridge; each gas sensor once (its level and its temperature are two services)
            key = hit[2] if hit[2] != 'gas' else 'gas:' + str(v.get('/Mgmt/Connection') or name)
            label = hit[1] if hit[2] != 'gas' else 'Mopeka'
            note = v.get('/IoBoard/Firmware') and 'firmware %s' % v.get('/IoBoard/Firmware')
        elif name.startswith('com.victronenergy.battery.') and 'serialbattery' in proc:
            key, label, note = name, v.get('/CustomName') or v.get('/ProductName') or 'BMS', None
        else:
            continue
        e = seen.get(key)
        if e is None:
            e = seen[key] = {'name': label, 'kind': key if key in ('io', 'ioext', 'fridge') else ('gas' if hit else 'bms'),
                             'ok': False, 'ago': None, 'note': None}
            out.append(e)
        if hit and hit[2] == 'gas':                             # under the row: what it measures, by its names
            part = v.get('/CustomName') or ('Gas' if '.tank.' in name else 'Temperature')
            e.setdefault('parts', [])
            if part not in e['parts']:
                (e['parts'].insert(0, part) if '.tank.' in name else e['parts'].append(part))
            note = ' · '.join(e['parts'])
            e['note'] = None
        e['ok'] = e['ok'] or v.get('/Connected') == 1
        e['note'] = e['note'] or note
    for e in out:
        e.pop('parts', None)
    if phone_age is not None:
        out.append({'name': 'Android display', 'kind': 'phone', 'ok': phone_age < 300, 'ago': int(phone_age), 'note': None})
    for n in ms_nodes:
        out.append({'name': n.get('name') or n.get('id'), 'kind': 'micro', 'ok': bool(n.get('online')),
                    'ago': n.get('age'), 'note': 'firmware %s' % n['fw'] if n.get('fw') else None})
    order = {'ioext': 0, 'phone': 2, 'micro': 3, 'fridge': 4, 'gas': 5, 'bms': 6}
    return sorted(out, key=lambda e: order.get(e['kind'], 9))


def phone_decision(level, usb_on):
    """1 = switch the USB socket on, 0 = off, None = leave it."""
    if level is None:
        return None
    if level >= PHONE_MAX and usb_on:
        return 0
    if level <= PHONE_MIN and not usb_on:
        return 1
    return None


OUR_SWITCH_PROCESSES = ('io_board.py', 'fridge_venus.py', 'esp32_hydro_tank.py')
SWITCH_ONOFF_TYPES = (0, 1)              # /Settings/Type: 0 = momentary (push), 1 = toggle; no Type = toggle


def venus_onoff(v, base):
    """An output of a switch service that the Venus OS switch pane shows as on/off or push button."""
    kind = v.get(base + 'Settings/Type', 1)
    if kind is None:
        kind = 1
    return base + 'State' in v and kind in SWITCH_ONOFF_TYPES and v.get(base + 'Settings/ShowUIControl') != 0
RELAY_MANUAL = 2                         # localsettings /Settings/Relay/.../Function: 2 = manual
BMS_GROUPS = (('State', ('/Soc', '/Soh', '/Dc/0/', '/Capacity', '/InstalledCapacity', '/ConsumedAmphours', '/TimeToGo', '/TimeToSoC/'),),
              ('Cells', ('/System/MinCell', '/System/MaxCell', '/System/NrOfCells', '/Voltages/', '/Balancing'),),
              ('Temperatures', ('/System/MinCellTemperature', '/System/MaxCellTemperature', '/System/MOSTemperature',
                                '/System/Temperature'),),
              ('Charge limits', ('/Info/',),),
              ('Switches', ('/Io/', '/System/NrOfModules'),),
              ('History', ('/History/',),),
              ('Alarms', ('/Alarms/',),),
              ('Device', ('/ProductName', '/CustomName', '/HardwareVersion', '/FirmwareVersion', '/Serial', '/Connected',
                          '/Mgmt/Connection'),))


def bms_details(values):
    """Everything dbus-serialbattery publishes, grouped for the dashboard's BMS page: [[group, [[path, value]]]].
    Per-cell voltages are left out (shown as bars); values that are lists or empty are skipped."""
    groups, seen = [], set()
    for title, prefixes in BMS_GROUPS:
        rows = []
        for path in sorted(values):
            if path in seen or path.startswith('/Voltages/Cell') or not any(path.startswith(p) for p in prefixes):
                continue
            v = values[path]
            if v is None or v == '' or isinstance(v, (list, dict)):
                continue
            seen.add(path)
            rows.append([path, round(v, 3) if isinstance(v, float) else v])
        if rows:
            groups.append([title, rows])
    return groups


def starlink_view(summary, stats):
    """The Starlink tile: online / asleep / offline with the connection quality, or None when not set up."""
    if not summary or not summary.get('enabled'):
        return None
    state = summary.get('state') or ''
    if not summary.get('reachable'):
        word = 'offline'
    elif 'sleeping' in state:
        word = 'asleep'
    elif state in ('Connected', 'Obstructed'):
        word = 'online'
    else:
        word = 'offline'
    mbps = lambda b: round(b / 1e6, 1) if _num(b) is not None else None
    stats = stats or {}
    return {'state': word, 'detail': state if word == 'offline' and state else (summary.get('error') or ''),
            'latency_ms': _num(summary.get('latency_ms')), 'down_mbps': mbps(summary.get('down_bps')),
            'up_mbps': mbps(summary.get('up_bps')), 'obstructed_pct': _num(summary.get('obstructed_pct')),
            'quality': summary.get('quality_label'), 'outages_24h': stats.get('count'),
            'outage_min_24h': round(stats.get('outage_s', 0) / 60) if stats else None}


# ---------------------------------------------------------------- the app

# Route groups living in their own modules (one per area); App inherits their methods.
ROUTE_MODULES = (routes_system, routes_truma, routes_maint, routes_usage, routes_rules, routes_wifi, routes_updates)


def tank_levels(ours):
    """Our tank services -> {'fresh': (level %, litres), 'grey': (...)}; the graphs on Fresh and Grey water (pure)."""
    out = {}
    for d in ours:
        if d.get('kind') != 'tank':
            continue
        v = d.get('values') or {}
        key = 'grey' if '/Grey/Rods' in v else 'fresh' if '/Hydro/HeightMm' in v and not fresh_unused(v) else None
        level, left = v.get('/Level'), v.get('/Remaining')
        if key and key not in out and isinstance(level, (int, float)):
            out[key] = (round(level, 1), round(left * 1000, 1) if isinstance(left, (int, float)) else None)
    return out


def firmware_list(services, mods, io_latest, ms_nodes, ms_latest):
    """The Update page's list: only what this page updates (the mods, the I/O extension, the micro sensors), with
    the installed and latest version. Venus OS and Victron devices are updated elsewhere and are not listed.
    services: {name: {path: value}} (the D-Bus poll); mods: the update check ({installed, latest, available});
    ms_nodes: [{name, fw}] of the micro sensors. Each row: name, kind, installed, latest, state
    ('update', 'ok', 'unknown' = no newer version known), card (the update card below the list)."""
    rows = [{'name': 'Venus OS mods', 'kind': 'this page and the drivers', 'installed': VERSION + (
                ' (' + mods['installed'][:7] + ')' if mods.get('installed') else ''),
             'latest': (mods.get('latest') or '')[:7] or None,
             'state': 'update' if mods.get('available') else 'ok' if mods.get('latest') else 'unknown', 'note': ''}]
    tank_fw = [v.get('/FirmwareVersion') for v in services.values() if v and v.get('/Mgmt/ProcessName') == 'esp32_hydro_tank.py']
    sw_fw = [v.get('/IoBoard/Firmware') for v in services.values() if v and v.get('/Mgmt/ProcessName') == 'io_board.py']
    if tank_fw or sw_fw:                                # one board, two drivers: the tanks' version first (as its update card)
        io_fw = next((str(x) for x in tank_fw + sw_fw if x), None)
        rows.append({'name': 'I/O extension', 'kind': 'I/O board', 'installed': io_fw, 'latest': io_latest, 'note': '',
                     'card': 'sendercard',
                     'state': 'update' if io_fw and ms.newer(io_latest, io_fw) else 'ok' if io_fw and io_latest else 'unknown'})
    for n in ms_nodes:
        fw = n.get('fw')
        rows.append({'name': n.get('name') or 'Micro sensor', 'kind': 'micro sensor', 'installed': fw, 'latest': ms_latest,
                     'state': 'update' if fw and ms.newer(ms_latest, fw) else 'ok' if fw and ms_latest else 'unknown', 'note': '',
                     'card': 'msfwcard'})
    return rows


class App(routes_updates.UpdateRoutes, routes_wifi.WifiRoutes, routes_system.SystemRoutes, routes_truma.TrumaRoutes, routes_maint.MaintRoutes, routes_usage.UsageRoutes,
          routes_rules.RulesRoutes, routes_ioext.IoextRoutes):
    def __init__(self, opts):
        self.driver_config = opts['driver_config']
        self.init_dir = opts['init_dir']
        self.service_dir = opts['service_dir']
        self.log_dir = opts['log_dir']
        self.rc_local = opts['rc_local']
        self.serialbattery_dir = opts.get('serialbattery_dir')
        # the login: the 6-digit PIN ([web] pin), or the password of older installs
        self.pin = opts.get('pin', '')
        self.password = self.pin or opts.get('password', '')
        # login = no: no PIN needed on the page and the dashboard (changes still need the page's own header,
        # so other websites cannot send any); the I/O extension keeps its PIN, the Pi sends it by itself
        self.login = opts.get('login', True)
        self.weather_on = opts.get('weather', True)        # the dashboard's weather (position goes to Open-Meteo)
        self.code_root = opts.get('code_dir')                # tests: where the code is (default: this folder)
        self.previous_dir = opts.get('previous_dir')         # tests: where the previous version is kept
        self.html = opts.get('html', os.path.join(HERE, 'web', 'index.html'))
        self.dashboard_html = opts.get('dashboard_html', os.path.join(HERE, 'web', 'dashboard.html'))
        self.failures = {}                  # ip -> [count, first time]
        self.bad_headers = {}               # ip -> wrong Authorization headers seen in the current minute
        self._bus = None
        self.recorder = battery_debug.Recorder(interval=opts.get('sample_s', 10))
        self.state_dir = opts.get('state_dir') or os.path.join(HERE, 'state')
        self.http_port = int(opts.get('port') or 8088)
        self.tailscale_host = opts.get('tailscale_host') or ''      # [web] tailscale_host: a MagicDNS name, optional
        self.fw_job = None                       # the running sensor firmware update, see api_sender_update
        self.starlink = starlink_hub.Hub(opts.get('starlink') or {}, opts.get('telegram') or {},
                                         netmon.Store(os.path.join(self.state_dir, 'starlink.json')))
        self._dumps = {}                   # service -> (time, values), filled by poll_dumps
        self._pages = {}                   # page path -> (etag, body, gzip body)
        self._dump_failed = {}             # service -> when it last failed to answer a direct ask
        self._pending = set()
        self._hot = {}                     # service -> until when it is asked every 0.5 s (just written to, a command)
        self._asked = {}                   # service -> when the last background read was sent
        self._writes = {}                  # service -> {path: (when, value)} written from a page: an older read
                                           # that arrives later must not put the old value back
        self.streams = set()               # open /api/events streams (pages that get told about changes)
        self._push_names = set()
        self._push_id = None
        self.own_services = set()          # bus names this process publishes: never asked with a call that waits
        self.gps_info = None               # the last GPS service seen: for telling "no GPS" from "no fix"
        self._weather = None               # {'time', 'lat', 'lon', 'result'}
        self._weather_busy = False
        self._states = None                # (time, service states): svstat is not run on every request
        self.notifier = notifier.Notifier(opts.get('telegram') or {}, self._notify_send, record=self._notify_record)
        self.rawlog_dir = opts.get('rawlog_dir') or rawlog.DEFAULT_DIR
        self.starlink_dev = None          # the dish as a Venus OS device; False = could not be created
        self.phone = None                 # the dashboard phone's last battery report, see api_phone
        self.camera = camera_store.CameraStore(os.path.join(self.state_dir, 'camera'))
        self.camera_sent = 0              # when the last alarm photo went to Telegram
        # the alarm: modes, triggers, the iPhone search, Telegram commands (security.py)
        self.security = security.Security(os.path.join(self.state_dir, 'security.json'), opts.get('security') or {})
        self.phone_pos = security.PhonePosition(os.path.join(self.state_dir, 'phone_position.json'))
        self.started = time.time()
        self._orion_states = {}           # for the engine trigger
        self._scan_busy = self._tg_busy = False
        self._tg_polled = 0
        self._sec_armed = None            # armed at the last tick: Telegram says when auto arms and disarms
        self._alarm_note = 0              # the last "alarm still running" text
        self._code_fails = {}             # ip -> times of wrong disarm codes
        self.alarm_dev = None             # the alarm as a Venus OS device (a digital input); False = not possible
        self._armed_written = None         # what state/van_armed says (security.write_armed)
        self._alarm_dev_state = 'new'      # what Venus OS was last told (a fresh device is told once)
        self.ms_seen = ms.Seen()          # micro sensors heard on UDP 41900 (on_microsensor_hello)
        self.ms_listening = None          # None = not started, True, or the error text
        self.ms_jobs = {}                 # requests to micro sensors, read by the page
        self.ms_fw = None                 # the running micro sensor firmware update
        self.ms_fw_info = None
        self._ms_seen_saved = 0
        self._ms_armed = None             # the arm state the presence nodes were last told
        self._ms_co2_alert = {}           # id -> last "CO2 high" Telegram message

    # ---------------------------------------------------------- plumbing

    @property
    def bus(self):
        return self.real_bus()

    def real_bus(self):
        if self._bus is None:
            self._bus = dbus.SystemBus()
        return self._bus

    # ---------------------------------------------------------- dashboard style
    DASH_STYLES = ('classic', 'brief', 'flow', 'tiles', 'battery')

    def dashboard_style(self):
        """The Home screen the dashboard shows (mods page: Settings → Dashboard), kept in state/dashboard_style."""
        try:
            with open(os.path.join(self.state_dir, 'dashboard_style')) as f:
                style = f.read().strip()
        except OSError:
            return 'classic'
        return style if style in self.DASH_STYLES else 'classic'

    def api_dashboard_style(self, req):
        style = (req.form.get('style') or '').strip().lower()
        if style not in self.DASH_STYLES:
            return jsonr({'ok': False, 'error': 'style must be one of ' + ', '.join(self.DASH_STYLES)}, 400)
        try:
            os.makedirs(self.state_dir, exist_ok=True)
            with open(os.path.join(self.state_dir, 'dashboard_style'), 'w') as f:
                f.write(style + '\n')
        except OSError as e:
            return jsonr({'ok': False, 'error': 'could not save: %s' % e}, 500)
        return jsonr({'ok': True, 'style': style, 'message': 'The dashboard shows the new Home within a few seconds'})

    def water_service_name(self):
        sec = self.sender_section() or {}
        return 'com.victronenergy.tank.%s' % (sec.get('service') or 'esp32_hydro')

    def authed(self, req):
        if not self.login:
            return True                   # login switched off ([web] login = no)
        if not self.password:
            return False
        header = req.headers.get('authorization', '')
        if not header.lower().startswith('basic '):
            return False
        try:
            user_pass = b64decode(header[6:]).decode('utf-8', 'replace')
        except ValueError:
            return False
        given = user_pass.partition(':')[2]
        ok = len(given) == len(self.password)
        for a, b in zip(given.ljust(len(self.password)), self.password):
            ok = ok and a == b            # no early exit on the first wrong character
        return ok

    # 5 wrong tries per 5 minutes (per address): a 6-digit PIN then takes about a year to guess
    GUESS_WINDOW_S, GUESS_MAX = 300, 5

    def throttled(self, ip):
        count, first = self.failures.get(ip, (0, 0))
        if time.time() - first > self.GUESS_WINDOW_S:
            return False
        return count >= self.GUESS_MAX

    def note_failure(self, ip, header=''):
        count, first = self.failures.get(ip, (0, time.time()))
        if time.time() - first > self.GUESS_WINDOW_S:
            count, first = 0, time.time()
            self.bad_headers.pop(ip, None)
        seen = self.bad_headers.setdefault(ip, set())
        if header in seen:
            return              # the same wrong password again (a browser resending it) is not a new guess
        if len(seen) < 32:
            seen.add(header)
        self.failures[ip] = (count + 1, first)

    def check_password(self, req, ip):
        """A request with a password: throttled after too many wrong ones, wrong ones counted. None = go on."""
        header = req.headers.get('authorization')
        if not header or not self.password or not self.login:
            return None
        if self.throttled(ip):
            return 'throttled'
        if not self.authed(req):
            self.note_failure(ip, header)
        return None

    def handle(self, req):
        try:
            return self._route(req)
        except Exception as e:                       # never kill the main loop
            log.exception('request failed')
            return jsonr({'ok': False, 'error': 'internal error: %s' % e}, 500)

    def _route(self, req):
        ip = req.peer[0] if req.peer else ''
        # every request can carry the password (the page's own login sends it as a header), so
        # wrong ones are counted here, for all routes alike
        if self.check_password(req, ip) == 'throttled':
            if req.path.startswith('/api/'):
                return jsonr({'ok': False, 'error': 'too many wrong tries, wait 5 minutes'}, 429)
            return Response(429, 'Too many wrong tries, wait 5 minutes.', 'text/plain')
        if req.method == 'GET' and req.path == '/':
            return self.page(None, req)
        if req.method == 'GET' and req.path in ('/dashboard', '/d'):
            return self.page(self.dashboard_html, req)
        if req.method == 'GET' and req.path in ('/icon-180.png', '/apple-touch-icon.png'):
            return self.icon(req)                      # the home-screen icon: the iPhone fetches it without the PIN
        if req.method == 'GET' and req.path == '/unlock':
            if self.authed(req):
                return Response(302, b'', 'text/plain', {'Location': '/'})
            return Response(401, 'Password needed' if self.password else
                            'No password set in config.ini ([web] password): read-only',
                            'text/plain', {'WWW-Authenticate': 'Basic realm="Venus settings"'})
        if req.method == 'GET' and req.path == '/api/state':
            return self.api_state(req)
        if req.method == 'GET' and req.path.startswith('/fw/'):
            return self.serve_microsensor_fw(req.path) or self.serve_sensor_fw(req.path)   # one-time addresses
        if req.method in ('GET', 'POST') and req.path == '/api/presence':
            return self.api_presence(req, ip)          # the iPhone's Shortcuts: its own token, no PIN
        if req.method in ('GET', 'POST') and req.path == '/api/phone_position':
            return self.api_phone_position(req, ip)    # the iPhone's OwnTracks app: its own token, no PIN
        if req.method == 'POST' and req.path == '/api/microsensor':
            return self.api_microsensor_event(req, ip)  # a micro sensor: its own key, no PIN
        if req.method == 'POST' and req.path == '/api/pin_setup':
            return self.api_pin_setup(req)             # the first PIN: only while none is set
        if req.path == '/ioext' or req.path.startswith('/ioext/'):
            return self.ioext_proxy(req, ip)           # the I/O extension's own page, relayed (its own PIN check)
        if req.method not in ('GET', 'POST'):
            return jsonr({'ok': False, 'error': 'method not allowed'}, 405)
        if not req.path.startswith('/api/'):
            return jsonr({'ok': False, 'error': 'not found'}, 404)

        writes = req.method == 'POST'
        authed = self.authed(req)
        if writes:
            if self.login and not self.password:
                return jsonr({'ok': False, 'error': 'read-only: set a PIN in config.ini '
                              '([web] pin) or switch the login off ([web] login = no)'}, 403)
            if req.headers.get(CSRF_HEADER) != CSRF_VALUE:
                return jsonr({'ok': False, 'error': 'missing request header'}, 403)
            if not authed:
                return jsonr({'ok': False, 'error': 'locked', 'locked': True}, 401)
        elif self.password and not authed:
            return jsonr({'ok': False, 'error': 'locked', 'locked': True}, 401)


        name = (req.method + ' ' + req.path)
        handler = {
            'GET /api/driver_config': self.api_driver_config,
            'POST /api/driver_config': self.api_driver_config_save,
            'GET /api/battery': self.api_battery,
            'GET /api/dashboard': self.api_dashboard,
            'POST /api/dashboard_style': self.api_dashboard_style,
            'GET /api/firmware': self.api_firmware,
            'GET /api/dashboard_climate': self.api_dashboard_climate,
            'POST /api/dashboard_set': self.api_dashboard_set,
            'GET /api/events': self.api_events,
            'POST /api/phone': self.api_phone,
            'GET /api/camera': self.api_camera,
            'POST /api/camera_arm': self.api_camera_arm,
            'GET /api/security': self.api_security,
            'POST /api/security': self.api_security_set,
            'POST /api/security_settings': self.api_security_settings,
            'POST /api/security_phone': self.api_security_phone,
            'POST /api/camera_request': self.api_camera_request,
            'POST /api/camera_photo': self.api_camera_photo,
            'GET /api/camera_image': self.api_camera_image,
            'GET /api/starlink': self.api_starlink,
            'GET /api/setup': self.api_setup,
            'POST /api/scan_start': self.api_scan_start,
            'GET /api/scan': self.api_scan,
            'POST /api/device_add': self.api_device_add,
            'GET /api/fridge': self.api_fridge,
            'POST /api/fridge_set': self.api_fridge_set,
            'GET /api/ioboard': self.api_ioboard,
            'POST /api/ioboard_set': self.api_ioboard_set,
            'POST /api/ioboard_add': self.api_ioboard_add,
            'GET /api/microsensors': self.api_microsensors,
            'GET /api/microsensor_history': self.api_microsensor_history,
            'POST /api/microsensor_add': self.api_microsensor_add,
            'POST /api/microsensor_remove': self.api_microsensor_remove,
            'POST /api/microsensor_cmd': self.api_microsensor_cmd,
            'GET /api/microsensor_job': self.api_microsensor_job,
            'GET /api/microsensor_fw': self.api_microsensor_fw,
            'POST /api/microsensor_update': self.api_microsensor_update,
            'GET /api/mopeka_battery': self.api_mopeka_battery,
            'GET /api/gas_history': self.api_gas_history,
            'GET /api/tank_history': self.api_tank_history,
            'GET /api/starlink_dashboard': self.api_starlink_dashboard,
            'GET /api/starlink_energy': self.api_starlink_energy,
            'GET /api/starlink_log': self.api_starlink_log,
            'POST /api/starlink_test': self.api_starlink_test,
            'POST /api/telegram_test': self.api_telegram_test,
            'GET /api/notifications': self.api_notifications,
            'POST /api/fence_set': self.api_fence_set,
            'GET /api/geofence': self.api_geofence,
            'POST /api/debug_start': self.api_debug_start,
            'GET /api/debug_result': self.api_debug_result,
            'GET /api/update_check': self.api_update_check,
            'POST /api/update_run': self.api_update_run,
            'GET /api/update_log': self.api_update_log,
            'GET /api/sender_fw': self.api_sender_fw,
            'POST /api/sender_update': self.api_sender_update,
            'GET /api/sender_update_log': self.api_sender_update_log,
            'POST /api/sender_update_cancel': self.api_sender_update_cancel,
            'POST /api/sender_live': self.api_sender_live,
            'GET /api/sender_live': self.api_sender_live_values,
            'GET /api/wifi_networks': self.api_wifi_networks,
            'POST /api/sender_use_pi_wifi': self.api_sender_use_pi_wifi,
            'POST /api/sender_cmd': self.api_sender_cmd,
            'GET /api/sender_cmd': self.api_sender_cmd_result,
            'GET /api/rawlog': self.api_rawlog,
            'POST /api/rawlog_clear': self.api_rawlog_clear,
            'GET /api/rawlog_download': self.api_rawlog_download,
            'GET /api/serialbattery': self.api_serialbattery,
            'POST /api/serialbattery': self.api_serialbattery_save,
            'GET /api/raw': self.api_raw,
            'POST /api/raw': self.api_raw_save,
            'POST /api/pair_reset': self.api_pair_reset,
        }.get(name)
        if handler is None:                                 # the routes split out into routes_*.py
            method = next((m.ROUTES[name] for m in ROUTE_MODULES if name in m.ROUTES), None)
            handler = getattr(self, method) if method else None
        if handler is None:
            return jsonr({'ok': False, 'error': 'not found'}, 404)
        return handler(req)

    # -------------------------------------------------------------- pages

    def icon(self, req=None):
        """The app icon (web/icon-180.png) for the iPhone's home screen and the browser tab."""
        path = os.path.join(os.path.dirname(self.html), 'icon-180.png')
        try:
            with open(path, 'rb') as f:
                body = f.read()
        except OSError:
            return Response(404, 'no icon', 'text/plain')
        return Response(200, body, 'image/png', {'Cache-Control': 'max-age=86400'})

    def page(self, path=None, req=None):
        """A page, gzip-compressed once per file version, with an ETag: the browser keeps it and asks again
        (no-cache), so a reload over a slow hotspot is a short 304 instead of the whole 300 kB page."""
        path = path or self.html
        try:
            st = os.stat(path)
            tag = '"%x-%x"' % (int(st.st_mtime), st.st_size)
            cached = self._pages.get(path)
            if not cached or cached[0] != tag:
                with open(path, 'rb') as f:
                    body = f.read()
                cached = self._pages[path] = (tag, body, gzip_bytes(body))
        except OSError:
            return Response(500, '%s missing: copy data/shared_drivers/web too' % os.path.basename(path), 'text/plain')
        headers = {'ETag': tag, 'Cache-Control': 'no-cache', 'Vary': 'Accept-Encoding'}
        if req is not None and req.headers.get('if-none-match') == tag:
            return Response(304, b'', 'text/html; charset=utf-8', headers)
        if req is not None and cached[2] is not None and accepts_gzip(req):
            return Response(200, cached[2], 'text/html; charset=utf-8', dict(headers, **{'Content-Encoding': 'gzip'}))
        return Response(200, cached[1], 'text/html; charset=utf-8', headers)

    # ------------------------------------------------------------- state

    def init_services(self):
        try:
            return sorted(d for d in os.listdir(self.init_dir)
                          if os.path.isdir(os.path.join(self.init_dir, d)))
        except OSError:
            return []

    def link(self, name):
        return os.path.join(self.service_dir, name)

    STATES_S = 8                # svstat is a process start: asked at most this often (a start/stop clears it)

    def service_states(self):
        if self._states and time.time() - self._states[0] < self.STATES_S:
            return [dict(x) for x in self._states[1]]
        result = self._service_states()
        self._states = (time.time(), result)
        return [dict(x) for x in result]

    def _service_states(self):
        names = self.init_services()
        linked = [n for n in names if os.path.lexists(self.link(n))]
        status = {}
        if linked:
            try:
                out = subprocess.run(['svstat'] + [self.link(n) for n in linked],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
                status = parse_svstat(out.stdout.decode('utf-8', 'replace'))
            except (OSError, subprocess.SubprocessError) as e:
                log.warning('svstat failed: %s', e)
        # a driver that has run since before the code last changed still runs the old code
        code = self.code_mtime()
        result = []
        for n in names:
            s = status.get(self.link(n), {})
            secs = s.get('seconds')
            old = bool(code and s.get('state') == 'up' and secs is not None and time.time() - secs < code - 5)
            result.append({'name': n, 'enabled': n in linked, 'state': s.get('state', 'down' if n in linked else 'off'),
                           'seconds': secs, 'pid': s.get('pid'), 'old_code': old})
        return result

    def code_mtime(self):
        """When the drivers' Python files were last changed (an update copies them)."""
        try:
            return max(os.path.getmtime(os.path.join(HERE, f)) for f in os.listdir(HERE) if f.endswith('.py'))
        except (OSError, ValueError):
            return None

    DUMP_KEEP_S = 90            # the poll's values are used up to this age (they are renewed every 5 s)
    DUMP_RETRY_S = 30           # a service that did not answer is not waited for again for this long

    @staticmethod
    def _flatten(raw):
        """GetValue on '/' -> {path: value}. A service with no tree of values answers with a plain list: no values."""
        if not hasattr(raw, 'items'):
            return {}
        return dict(('/' + str(k).lstrip('/'), unwrap(v)) for k, v in raw.items())

    @staticmethod
    def _flatten_items(raw):
        """GetItems on '/' -> {path: value}. Newer drivers (Venus OS's own Shelly and other dbus-fast ones) answer
        GetValue on '/' with a list but give every path with GetItems: {path: {'Value': v, 'Text': t}}."""
        if not hasattr(raw, 'items'):
            return {}
        out = {}
        for k, item in raw.items():
            if hasattr(item, 'get') and 'Value' in item:
                out['/' + str(k).lstrip('/')] = unwrap(item['Value'])
        return out

    def _items_sync(self, name):
        """GetItems with a wait: only where dbus_dump already waits (a service not in the cache)."""
        try:
            raw = self.bus.get_object(name, '/', introspect=False).GetItems(dbus_interface=BUS_ITEM, timeout=2)
        except (dbus.exceptions.DBusException, AttributeError):
            return {}
        values = self._flatten_items(raw)
        if values:
            self.__dict__.setdefault('_use_items', set()).add(name)
        return values

    def dbus_dump(self, name, max_age=None):
        """All values of a service. Served from the background poll (every 5 s), so a page never waits on D-Bus:
        the server answers one request at a time, and one service that is slow to answer held up every page.
        Only a caller that needs the value of right now (after a command) passes max_age and may wait."""
        age = self.DUMP_KEEP_S if max_age is None else max_age
        hit = self._dumps.get(name)
        if hit and hit[1] and time.time() - hit[0] <= age:
            return dict(hit[1])
        if name in self.__dict__.get('own_services', ()):
            # published by this process: a call that waits can't be answered while the loop waits (2 s timeout
            # on every page). The background poll asks it without waiting.
            return dict(hit[1]) if hit and hit[1] else {}
        fails = self.__dict__.setdefault('_dump_failed', {})
        failed = fails.get(name)
        if max_age is None and failed and time.time() - failed < self.DUMP_RETRY_S:
            raise dbus.exceptions.DBusException('%s did not answer a moment ago' % name)
        empty = self.__dict__.setdefault('_dump_empty', {})
        if max_age is None and time.time() - empty.get(name, 0) < self.DUMP_RETRY_S:
            return {}                              # gave nothing a moment ago: not asked value by value again
        try:
            obj = self.bus.get_object(name, '/', introspect=False)
            raw = obj.GetValue(dbus_interface=BUS_ITEM, timeout=2)
        except dbus.exceptions.DBusException:
            fails[name] = time.time()
            if hit and hit[1] and time.time() - hit[0] <= self.DUMP_KEEP_S:
                return dict(hit[1])                # not a card that vanishes for one slow answer
            raise
        fails.pop(name, None)
        values = self._flatten(raw) or self._items_sync(name) or self._probe(name)
        self._dumps[name] = (time.time(), values)
        if values:
            empty.pop(name, None)
        else:
            empty[name] = time.time()              # every page asked it again, up to 2 s a value: the server
        return dict(values)                        # (one request at a time) stayed busy and pages kept "Loading…"

    # What to ask for, one value at a time, from a service that cannot give its whole tree at once
    PROBE = {'gps': ('/ProductName', '/Fix', '/Position/Latitude', '/Position/Longitude', '/Altitude'),
             'dcdc': ('/ProductName', '/CustomName', '/State', '/Mode', '/Dc/0/Voltage', '/Dc/0/Current', '/Dc/0/Power',
                      '/Dc/In/V', '/DeviceOffReason', '/ErrorCode'),
             'battery': ('/ProductName', '/CustomName', '/Soc', '/Dc/0/Voltage', '/Dc/0/Current', '/Dc/0/Power', '/Connected'),
             'temperature': ('/ProductName', '/CustomName', '/Temperature', '/TemperatureType', '/Connected'),
             'tank': ('/ProductName', '/CustomName', '/Level', '/FluidType', '/Connected')}

    def _probe(self, name):
        kind = name.split('.')[2] if name.count('.') >= 2 else ''
        values = {}
        for path in self.PROBE.get(kind, ()):
            try:
                v = self.bus.get_object(name, path, introspect=False).GetValue(dbus_interface=BUS_ITEM, timeout=2)
            except dbus.exceptions.DBusException as e:
                if 'NoReply' in (e.get_dbus_name() or '') or 'Timeout' in (e.get_dbus_name() or ''):
                    break                          # it does not answer: don't wait 2 s for every other value too
                continue
            values[path] = unwrap(v)
        return values

    def poll_dumps(self):
        """Timer: ask every Victron service for its values without blocking, and keep the answers."""
        try:
            names = [str(n) for n in self.bus.list_names() if str(n).startswith('com.victronenergy.')]
        except dbus.exceptions.DBusException:
            return True
        for gone in [n for n in self._dumps if n not in names]:
            del self._dumps[gone]
        for name in names:
            self._dump_async(name)
        return True

    HOT_S = 20                    # after a write or a command: the service is read every 0.5 s for this long

    def mark_hot(self, name, seconds=None):
        self._hot[name] = time.time() + (seconds or self.HOT_S)

    def poll_fast(self):
        """Timer (0.5 s): services just written to or sent a command are read again at once, without waiting, so
        the page shows the device's answer within about a second; the tanks every 2 s."""
        now = time.time()
        for name, until in list(self._hot.items()):
            if now > until:
                del self._hot[name]
            else:
                self._dump_async(name)
        self._fast_n = getattr(self, '_fast_n', 0) + 1
        if self._fast_n % 4 == 0:
            self.poll_tanks()
        return True

    def write_value(self, name, path, value, timeout=4):
        """Every change a page makes on D-Bus: one call to that one service, then the cache holds the new value
        at once (the next refresh shows it; a page server that dropped the cache had to wait on the next read)
        and the service is read every 0.5 s until it settles. Raises DBusException when the device refuses."""
        self.bus.call_blocking(name, path, BUS_ITEM, 'SetValue', 'v', [value], timeout=timeout)
        self.patch_cache(name, path, unwrap(value))
        return True

    def patch_cache(self, name, path, value):
        hit = self._dumps.get(name)
        if hit and hit[1] is not None:
            hit[1][path] = value
        self._writes.setdefault(name, {})[path] = (time.time(), value)
        self.mark_hot(name)
        self.notify_change(name)

    # ------------------------------------------------- push: open pages are told the moment something changes
    # what a page shows and a person changes or waits for; other values (volts, amps) change all the time and
    # are picked up by the pages' normal refresh
    PUSH_PATH = re.compile(r'^/(SwitchableOutput/[^/]+/(State|Dimming|Status)|Level|Hydro/(Truma|CommandResult|Filling)|'
                           r'Mode|State|Alarm|Relay/\d+/State|Ac/ActiveIn/(CurrentLimit|Connected)|IoBoard/Out\dLoad|Connected)$')
    MAX_STREAMS = 8
    PUSH_DELAY_MS = 150           # changes within this time go out as one message

    def notify_change(self, name):
        if not self.streams:
            return
        self._push_names.add(name)
        if self._push_id is None:
            self._push_id = GLib.timeout_add(self.PUSH_DELAY_MS, self._push_flush)

    def _push_flush(self):
        self._push_id = None
        names, self._push_names = sorted(self._push_names), set()
        if names:
            self.push_all('event: changed\ndata: %s\n\n' % to_json({'s': names}))
        return False

    def push_all(self, text):
        for s in list(self.streams):
            s.push(text)

    def push_ping(self):
        """Timer: a comment line now and then keeps the stream open through hotspots and Tailscale."""
        self.push_all(': ping\n\n')
        return True

    def api_events(self, req):
        # full: the oldest stream goes (a phone that went to sleep leaves its connection open for a long time)
        while len(self.streams) >= self.MAX_STREAMS:
            oldest = min(self.streams, key=lambda c: getattr(c, 'stream_at', 0))
            self.streams.discard(oldest)
            close = getattr(oldest, 'close', None)
            if close:
                close()
        return Stream()

    def poll_tanks(self):
        """The tank services again, without waiting, so a level change shows at the next refresh."""
        try:
            names = [str(n) for n in self.bus.list_names() if str(n).startswith('com.victronenergy.tank.')]
        except dbus.exceptions.DBusException:
            return True
        for name in names:
            self._dump_async(name)
        return True

    def _dump_async(self, name):
        """Ask one service for all its values; the answer arrives later in _dumped. Never waits."""
        if name in self._pending:
            return
        self._pending.add(name)
        self.__dict__.setdefault('_asked', {})[name] = time.time()
        items = name in self.__dict__.get('_use_items', ())
        try:
            obj = self.bus.get_object(name, '/', introspect=False)
            (obj.GetItems if items else obj.GetValue)(
                dbus_interface=BUS_ITEM, timeout=6,
                reply_handler=lambda raw, n=name: self._dumped(n, raw, items),
                error_handler=lambda e, n=name: self._pending.discard(n))
        except (dbus.exceptions.DBusException, AttributeError):
            self._pending.discard(name)

    def _items_async(self, name):
        """A service answered GetValue on '/' with no tree: ask it once with GetItems. Never waits."""
        tried = self.__dict__.setdefault('_items_tried', set())
        if name in tried:
            return
        tried.add(name)
        try:
            self.bus.get_object(name, '/', introspect=False).GetItems(
                dbus_interface=BUS_ITEM, timeout=6,
                reply_handler=lambda raw, n=name: self._items_answer(n, raw),
                error_handler=lambda e: None)
        except (dbus.exceptions.DBusException, AttributeError):
            pass

    def _items_answer(self, name, raw):
        if self._flatten_items(raw):
            self.__dict__.setdefault('_use_items', set()).add(name)
            self._dumped(name, raw, True)

    def _dumped(self, name, raw, items=False):
        self._pending.discard(name)
        try:
            flat = self._flatten_items(raw) if items else self._flatten(raw)
            if not flat and not items:
                self._items_async(name)
            old = self._dumps.get(name)
            if not flat and old and old[1]:
                flat = old[1]                      # a list answer: keep the values read one by one
                self._dumps[name] = (time.time(), flat)
                return
            writes = self._writes.get(name)
            if writes:                             # asked before a page wrote: that answer has the old value
                asked, now = self._asked.get(name, 0), time.time()
                for path, (when, value) in list(writes.items()):
                    if now - when > 10:
                        del writes[path]
                    elif asked < when:
                        flat[path] = value
                if not writes:
                    del self._writes[name]
            self._dumps[name] = (time.time(), flat)
            before = old[1] if old else {}
            if before and any(self.PUSH_PATH.match(k) and push_value(k, before.get(k)) != push_value(k, v) for k, v in flat.items()):
                self.notify_change(name)
        except Exception:
            log.debug('bad dump from %s', name)

    def devices(self):
        ours, batteries = [], []
        try:
            names = sorted(str(n) for n in self.bus.list_names() if str(n).startswith('com.victronenergy.'))
        except dbus.exceptions.DBusException:
            return ours, batteries
        for name in names:
            kind = name.split('.')[2] if name.count('.') >= 2 else ''
            if kind not in ('tank', 'temperature', 'battery'):
                continue
            try:
                values = self.dbus_dump(name)
            except dbus.exceptions.DBusException:
                continue
            process = values.get('/Mgmt/ProcessName') or ''
            if process in OUR_PROCESSES:
                ours.append({'service': name, 'kind': kind, 'values': values})
            elif kind == 'battery':
                keep = ('/ProductName', '/CustomName', '/Soc', '/Dc/0/Voltage', '/Dc/0/Current',
                        '/Dc/0/Power', '/Dc/0/Temperature', '/Connected')
                batteries.append({'service': name, 'kind': kind,
                                  'values': dict((k, values.get(k)) for k in keep)})
        return ours, batteries

    def battery_names(self):
        try:
            return sorted(str(n) for n in self.bus.list_names()
                          if str(n).startswith('com.victronenergy.battery.'))
        except dbus.exceptions.DBusException:
            return []

    def battery_recorder(self):
        """The Battery tab's history."""
        return self.recorder

    def sample_batteries(self):
        """Timer: remember what every battery reports, for the graphs on the Battery tab."""
        names = self.battery_names()
        rec = self.battery_recorder()
        for name in names:
            try:
                rec.add(name, self.dbus_dump(name))
            except dbus.exceptions.DBusException as e:
                log.debug('battery %s: %s', name, e)
        rec.forget_missing(names)
        return True

    def api_battery(self, req):
        q = req.query
        raw = q.get('window', '')
        window = max(60, min(6 * 3600, int(raw))) if raw.isdigit() else 3600
        rec = self.battery_recorder()
        names = rec.services()
        service = q.get('service') or ''
        if service not in names:
            service = names[0] if names else ''
        batteries = [{'service': n, 'name': (rec.latest[n][1].get('/CustomName') or
                                             rec.latest[n][1].get('/ProductName') or n)}
                     for n in names]
        out = {'ok': True, 'batteries': batteries, 'service': service, 'interval': rec.interval,
               'window': window}
        if service:
            out['info'] = rec.info(service)
            out['history'] = rec.history(service, window)
        return jsonr(out)

    def api_rawlog(self, req):
        source = req.query.get('source', '')
        if source not in rawlog.SOURCES:
            source = rawlog.SOURCES[0]
        raw = req.query.get('lines', '')
        count = max(10, min(1000, int(raw))) if raw.isdigit() else 200
        sources = []
        for name in rawlog.SOURCES:
            try:
                size = os.path.getsize(rawlog.path_of(name, self.rawlog_dir))
            except OSError:
                size = 0
            sources.append({'name': name, 'bytes': size})
        return jsonr({'ok': True, 'source': source, 'sources': sources, 'dir': os.path.dirname(rawlog.path_of(source, self.rawlog_dir)),
                      'lines': rawlog.read_tail(source, count, self.rawlog_dir)})

    def api_rawlog_download(self, req):
        """The whole log of a source as a file (long-term tests)."""
        source = req.query.get('source', '')
        if source not in rawlog.SOURCES:
            return jsonr({'ok': False, 'error': 'unknown source'}, 400)
        try:
            with open(rawlog.path_of(source, self.rawlog_dir), 'rb') as f:
                body = f.read()
        except OSError:
            body = b''
        name = 'venusosmods-%s-%s.log' % (source, time.strftime('%Y%m%d-%H%M'))
        return Response(200, body, 'text/plain; charset=utf-8', {'Content-Disposition': 'attachment; filename="%s"' % name})

    def api_rawlog_clear(self, req):
        source = req.form.get('source', '')
        if source not in rawlog.SOURCES:
            return jsonr({'ok': False, 'error': 'unknown source'}, 400)
        rawlog.clear(source, self.rawlog_dir)
        return jsonr({'ok': True})

    def api_starlink(self, req):
        raw = req.query.get('window', '')
        window = max(60, min(2 * 3600, int(raw))) if raw.isdigit() else 3600
        m = self.starlink
        out = dict(m.summary(), ok=True, window=window, interval=m.interval, host=m.host)
        out['status'] = m.status
        out['history'] = m.history.history(window)
        out['hist_error'] = m.hist_error
        return jsonr(out)

    # ---------------------------------------------------- Starlink in Venus OS
    STARLINK_PATHS = ('/Starlink/State', '/Starlink/Label', '/Starlink/DownMbps', '/Starlink/UpMbps', '/Starlink/LatencyMs',
                      '/Starlink/DropPercent', '/Starlink/ObstructedPercent', '/Starlink/Alerts', '/Starlink/Throttled')

    def publish_starlink(self):
        """
        Timer: show the dish in Venus OS. There is no Starlink device type, so it is a tank-type service whose
        level is the connection quality (0-100 %): it appears in the Device list and on the Levels page, and in VRM.
        """
        hub = self.starlink
        if not hub.enabled or not hub.venus_service or self.starlink_dev is False:
            return True
        if self.starlink_dev is None:
            try:
                import venus_service
                if venus_service.VeDbusService is None:
                    raise RuntimeError('velib_python not found')
                self.starlink_dev = venus_service.TankDevice(
                    self.bus, 'starlink', product_name='Starlink', connection='Starlink dish %s' % hub.host,
                    fluid_type=venus_service.FLUID_RAW_WATER, default_instance=hub.venus_instance,
                    custom_name='Starlink connection', timeout_s=60, extra_paths=self.STARLINK_PATHS)
                self.own_services.add(self.starlink_dev.servicename)
            except Exception as e:                                   # noqa: BLE001 - a missing nicety must not stop the page
                log.warning('Starlink is not shown in Venus OS: %s', e)
                self.starlink_dev = False
                return True
        dev = self.starlink_dev
        st = hub.status
        if st is not None and hub.time is not None and hub.clock() - hub.time < 30:
            score, label = starlink.quality(st)
            alerts = ', '.join(st.get('alerts') or [])
            dev.publish(level=score, extra={
                '/Starlink/State': st.get('state'), '/Starlink/Label': label,
                '/Starlink/DownMbps': None if st.get('down_bps') is None else round(st['down_bps'] / 1e6, 1),
                '/Starlink/UpMbps': None if st.get('up_bps') is None else round(st['up_bps'] / 1e6, 1),
                '/Starlink/LatencyMs': None if st.get('latency_ms') is None else round(st['latency_ms'], 1),
                '/Starlink/DropPercent': None if st.get('drop_rate') is None else round(st['drop_rate'] * 100, 2),
                '/Starlink/ObstructedPercent': None if st.get('obstructed_pct') is None else round(st['obstructed_pct'], 2),
                '/Starlink/Alerts': alerts, '/Starlink/Throttled': int(bool(st.get('limit_down') or st.get('limit_up')))})
        else:
            dev.check_timeout()                                      # no news for a minute: disconnected, level cleared
        return True

    # ------------------------------------------------------ Mopeka battery
    def mopeka_values(self):
        ours, _ = self.devices()
        for d in ours:
            if d['kind'] == 'tank' and d['values'].get('/Mopeka/BatteryPercent') is not None:
                return d['values']
        return None

    def record_mopeka(self):
        """Timer: remember the gas sensor's battery, and warn when it runs low."""
        v = self.mopeka_values()
        if v is None:
            return True
        volts, pct = v.get('/BatteryVoltage'), v.get('/Mopeka/BatteryPercent')
        now = int(time.time())
        self.starlink.store.add_series('mopeka_battery', [now, volts, pct])
        level, left = v.get('/Level'), v.get('/Remaining')
        if isinstance(level, (int, float)):                    # the bottle's level, for the graph on the Gas tab
            self.starlink.store.add_series('gas', [now, round(level, 1), None if left is None else round(left * 1000, 2),
                                                   v.get('/Temperature')], keep=4000)
        self.starlink.store.save()
        hub = self.starlink
        if hub.tg['kinds']['sensor'] and pct is not None and pct <= hub.tg['sensor_pct']:
            hub.alert('mopeka-battery', 'The gas sensor battery is low: %d %% (%s V). Replace it soon.' % (
                pct, '–' if volts is None else '%.2f' % volts), cooldown=12 * 3600)
        return True

    def api_mopeka_battery(self, req):
        v = self.mopeka_values() or {}
        rows = self.starlink.store.data.get('series', {}).get('mopeka_battery', [])
        return jsonr({'ok': True, 'available': bool(v), 'volts': v.get('/BatteryVoltage'), 'percent': v.get('/Mopeka/BatteryPercent'),
                      'low_at': self.starlink.tg['sensor_pct'], 'series': rows[-1500:]})

    def api_gas_history(self, req):
        raw = req.query.get('window', '')
        window = max(3600, min(60 * 86400, int(raw))) if raw.isdigit() else 86400
        rows = self.starlink.store.data.get('series', {}).get('gas', [])
        since = time.time() - window
        v = self.mopeka_values() or {}
        return jsonr({'ok': True, 'available': bool(v), 'window': window, 'level': v.get('/Level'),
                      'rows': [r for r in rows if r[0] >= since]})

    def record_tanks(self):
        """Timer (10 min): fresh and grey water levels, for the graphs on their tabs."""
        now = int(time.time())
        for key, (level, litres) in tank_levels(self.devices()[0]).items():
            self.starlink.store.add_series(key, [now, level, litres], keep=4500)     # about 4 weeks
        self.starlink.store.save()
        return True

    def api_tank_history(self, req):
        tank = req.query.get('tank', '')
        if tank not in ('fresh', 'grey'):
            return jsonr({'ok': False, 'error': 'tank must be fresh or grey'}, 400)
        raw = req.query.get('window', '')
        window = max(3600, min(60 * 86400, int(raw))) if raw.isdigit() else 7 * 86400
        now = tank_levels(self.devices()[0]).get(tank)
        since = time.time() - window
        rows = [r for r in self.starlink.store.data.get('series', {}).get(tank, []) if r[0] >= since]
        return jsonr({'ok': True, 'available': bool(now), 'window': window, 'level': now[0] if now else None,
                      'rows': rows})

    # ------------------------------------------------------ setup guide
    # kind -> (service folder and config section, config kind, default name)
    KINDS = {'gas': ('mopeka_standard', 'mopeka', 'Gas bottle'), 'fridge': ('fridge', 'fridge', 'Fridge'),
             'water': ('esp32_hydro', 'esp32', 'Fresh water')}
    SCAN_SECONDS = 20
    scan_until = 0.0

    def managed_objects(self):
        om = dbus.Interface(self.bus.get_object('org.bluez', '/'), 'org.freedesktop.DBus.ObjectManager')
        return om.GetManagedObjects(timeout=4)

    def adapter_path(self):
        try:
            for path, ifaces in self.managed_objects().items():
                if 'org.bluez.Adapter1' in ifaces and str(path).endswith('/hci0'):
                    return str(path)
        except dbus.exceptions.DBusException:
            pass
        return None

    def api_scan_start(self, req):
        now = time.time()
        if now < self.scan_until:
            return jsonr({'ok': True, 'seconds': int(self.scan_until - now)})
        path = self.adapter_path()
        if not path:
            return jsonr({'ok': False, 'error': 'No Bluetooth adapter found. Is Bluetooth switched on in Venus OS (Settings > General)?'}, 503)
        try:
            adapter = dbus.Interface(self.bus.get_object('org.bluez', path), 'org.bluez.Adapter1')
            adapter.SetDiscoveryFilter({'Transport': dbus.String('le'), 'DuplicateData': dbus.Boolean(True)})
            adapter.StartDiscovery()
            self.scan_owned = True
        except dbus.exceptions.DBusException as e:
            if not (e.get_dbus_name() or '').endswith('InProgress'):
                return jsonr({'ok': False, 'error': 'Bluetooth would not start scanning: %s' % e}, 503)
            self.scan_owned = False                       # a driver is already scanning: its advertisements reach us too
        self.scan_until = now + self.SCAN_SECONDS
        GLib.timeout_add_seconds(self.SCAN_SECONDS, self._scan_stop, path)
        return jsonr({'ok': True, 'seconds': self.SCAN_SECONDS})

    def _scan_stop(self, path):
        if getattr(self, 'scan_owned', False):
            try:
                dbus.Interface(self.bus.get_object('org.bluez', path), 'org.bluez.Adapter1').StopDiscovery()
            except dbus.exceptions.DBusException:
                pass
        return False

    def configured_macs(self):
        out = {}
        for sec in ct.read_driver_config(self.read_text(self.driver_config)):
            mac = devices.normalize_mac(sec['values'].get('mac'))
            if mac:
                out[mac] = sec['section']
        return out

    def api_scan(self, req):
        show_all = req.query.get('all') == '1'
        known = self.configured_macs()
        found, others = [], 0
        try:
            objects = self.managed_objects()
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'Bluetooth is not answering: %s' % e}, 503)
        for path, ifaces in objects.items():
            d = ifaces.get('org.bluez.Device1')
            if not d or 'RSSI' not in d:                                      # not heard recently
                continue
            mfr = dict((int(k), bytes(bytearray(v))) for k, v in (d.get('ManufacturerData') or {}).items())
            name = str(d.get('Name', d.get('Alias', '')))
            info = devices.classify(name, [str(u).lower() for u in d.get('UUIDs', [])], mfr)
            mac = str(d['Address']).upper()
            rssi = int(d['RSSI'])
            if info is None:
                others += 1
                if not show_all or mac.replace(':', '') == name.replace('-', ''):
                    continue
                info = {'kind': None, 'label': name or 'Unnamed device', 'name': name}
            found.append(dict(info, mac=mac, rssi=rssi, bars=devices.bars(rssi), known=known.get(mac)))
        found.sort(key=lambda x: -x['rssi'])
        return jsonr({'ok': True, 'scanning': time.time() < self.scan_until, 'devices': found, 'others': others})

    def api_setup(self, req):
        sections = ct.read_driver_config(self.read_text(self.driver_config))
        states = dict((s['name'], s) for s in self.service_states())
        ours, batteries = self.devices()
        live = set(d['service'].split('.')[-1] for d in ours)
        out = {}
        for kind, (service, ckind, label) in self.KINDS.items():
            sec = next((x for x in sections if x['kind'] == ckind), None)
            st = states.get(service, {})
            out[kind] = {'configured': sec is not None, 'section': sec['section'] if sec else None,
                         'mac': devices.normalize_mac(sec['values'].get('mac')) if sec else None,
                         'name': (sec['values'].get('custom_name') or label) if sec else None,
                         'enabled': bool(st.get('enabled')), 'running': st.get('state') == 'up',
                         'connected': any(l.startswith(service) or l.startswith(sec['values'].get('service') or '-')
                                          for l in live) if sec else False}
        hub = self.starlink
        sb = self.serialbattery_path()
        out['starlink'] = dict(hub.summary(), venus=hub.venus_service)
        out['battery'] = {'installed': bool(sb), 'found': len(batteries)}
        out['first_run'] = not any(out[k]['configured'] for k in self.KINDS)
        out['bluetooth'] = self.adapter_path() is not None
        out['gas_presets'] = [{'label': p['label']} for p in ct.SCHEMA['mopeka']['presets']]
        return jsonr(dict(out, ok=True))

    def api_device_add(self, req):
        f = req.form
        kind = f.get('kind', '')
        if kind not in self.KINDS:
            return jsonr({'ok': False, 'error': 'unknown device type'}, 400)
        service, ckind, label = self.KINDS[kind]
        text = self.read_text(self.driver_config)
        parsed = ct.parse_ini(text)
        section = next((x for x in parsed if x.lower() == service), service)
        values = {}
        mac = f.get('mac', '').strip() if kind != 'water' else ''
        if kind == 'water':
            host = f.get('host', '').strip()
            if host and not re.match(r'^[A-Za-z0-9.-]{1,64}$', host):
                return jsonr({'ok': False, 'error': 'that is not an address like 192.168.1.40'}, 400)
            values['sensor_host'] = host
        if mac:
            values['mac'] = devices.normalize_mac(mac)
            if not values['mac']:
                return jsonr({'ok': False, 'error': 'that is not a Bluetooth address like AA:BB:CC:DD:EE:FF'}, 400)
        elif kind == 'fridge':
            return jsonr({'ok': False, 'error': 'the fridge needs its Bluetooth address: scan for it first'}, 400)
        name = f.get('name', '').strip()
        if kind == 'gas':
            values['custom_name'] = name or label
            preset = f.get('preset', '')
            presets = ct.SCHEMA['mopeka']['presets']
            if preset.isdigit() and int(preset) < len(presets):
                values.update(presets[int(preset)]['values'])
        elif kind == 'water':
            values['custom_name'] = name or label
        else:
            values['control'] = 'yes'
            values['poll_interval'] = {'fast': '60', 'normal': '300', 'slow': '900'}.get(f.get('speed', 'normal'), '300')
            if section in parsed:                         # re-adding keeps the speed the user chose
                values = {'mac': values['mac']}
        clean, errors = ct.validate_section(ckind, values)
        if errors:
            return jsonr({'ok': False, 'errors': errors, 'error': 'Please check: ' + '; '.join(errors.values())}, 400)
        new = ct.set_values(text, section, dict((k, v if v != '' else None) for k, v in clean.items()))
        problem = ct.check_syntax(new)
        if problem:
            return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 400)
        ct.write_file(self.driver_config, new)
        was_running = self.set_service(service, 'enable')
        if was_running:
            self.restart_service(service)                 # pick up the new address
        return jsonr({'ok': True, 'kind': kind, 'section': section, 'service': service, 'restarted': was_running,
                      'message': '%s added. It shows up in Venus OS within a minute.' % label})

    # ------------------------------------------------------------ dashboard (web/dashboard.html)
    DASH_KINDS = ('system', 'battery', 'solarcharger', 'dcdc', 'alternator', 'charger', 'vebus', 'multi',
                  'acsystem', 'inverter', 'tank', 'temperature', 'switch', 'digitalinput')

    def dashboard_services(self):
        """[(service name, values)] of everything the dashboard shows, from the background poll."""
        try:
            names = sorted(str(n) for n in self.bus.list_names() if str(n).startswith('com.victronenergy.'))
        except dbus.exceptions.DBusException:
            return []
        out = []
        for name in names:
            kind = name.split('.')[2] if name.count('.') >= 2 else ''
            if kind not in self.DASH_KINDS:
                continue
            try:
                # never waits: tanks are kept fresh by poll_tanks (every 2 s), the rest by poll_dumps
                out.append((name, self.dbus_dump(name)))
            except dbus.exceptions.DBusException:
                continue
        return out

    RELAY_PATHS = {0: '/Settings/Relay/Function', 1: '/Settings/Relay/1/Function'}

    def relay_settings(self):
        """{n: {'function', 'name'}} of the GX relays, read from localsettings at most once a minute."""
        hit = getattr(self, '_relays', None)
        if hit and time.time() - hit[0] < 60:
            return hit[1]
        out = {}
        for n, path in self.RELAY_PATHS.items():
            try:
                fn = unwrap(self.bus.get_object('com.victronenergy.settings', path, introspect=False)
                            .GetValue(dbus_interface=BUS_ITEM, timeout=2))
            except dbus.exceptions.DBusException:
                continue
            name = None
            try:
                name = unwrap(self.bus.get_object('com.victronenergy.settings', '/Settings/Relay/%d/CustomName' % n,
                                                  introspect=False).GetValue(dbus_interface=BUS_ITEM, timeout=2)) or None
            except dbus.exceptions.DBusException:
                pass
            out[n] = {'function': fn, 'name': name}
        self._relays = (time.time(), out)
        return out

    def record_climate(self):
        """Timer: inside/outside temperature, humidity and CO2 for the dashboard's 7-day graph."""
        try:
            row = climate_row(dashboard_data(self.dashboard_services(), self.relay_settings()), time.time())
        except Exception:                                   # noqa: BLE001 - a graph is no reason to stop
            log.debug('climate', exc_info=True)
            return True
        if row:
            self.starlink.store.add_series('climate', row, keep=CLIMATE_KEEP)
            self.starlink.store.save()
        return True

    def api_dashboard_climate(self, req):
        since = time.time() - 7 * 86400
        rows = self.starlink.store.data.get('series', {}).get('climate', [])
        return jsonr({'ok': True, 'step': CLIMATE_STEP_S, 'rows': [r for r in rows if r[0] >= since]})

    def status_messages(self):
        """The alarms and warnings Venus OS and the drivers report right now (Overview › System)."""
        try:
            return dashboard_data(self.dashboard_services(), self.relay_settings()).get('alarms', [])
        except Exception:                                   # noqa: BLE001 - the list is a nicety
            log.debug('status messages', exc_info=True)
            return []

    LIVE_EVERY_S = 5

    def van_level_live(self):
        """The Van level page is open: the board and its values are read about every 0.5 s, not every 2 to 5 s."""
        now = time.time()
        if now - getattr(self, '_level_live', 0) < self.LIVE_EVERY_S:
            return
        self._level_live = now
        for name in [n for n, hit in self._dumps.items() if hit and hit[1] and '/IoBoard/Live' in hit[1]]:
            self.mark_hot(name, 2 * self.LIVE_EVERY_S)
            try:
                self.bus.get_object(name, '/IoBoard/Live', introspect=False).SetValue(
                    dbus.Int32(int(now), variant_level=1), dbus_interface=BUS_ITEM, timeout=4,
                    reply_handler=lambda *a: None, error_handler=lambda e: None)
            except (dbus.exceptions.DBusException, AttributeError):
                pass

    def api_dashboard(self, req):
        if req.query.get('page') == 'tilt':
            self.van_level_live()
        out = dashboard_data(self.dashboard_services(), self.relay_settings())
        if out.get('truma') is not None and not (out['truma'].get('sch') or {}).get('active'):
            out['truma']['sch'] = self.truma_sched_view()      # schedules run on the Pi (routes_truma)
        if out.get('truma') is not None:
            out['truma']['want'] = self.truma_want()            # a change on its way, the same on every page
            out['truma']['ui'] = truma_job.UI                   # presets and labels, the same on every page
        try:
            sl = starlink_view(self.starlink.summary(), netmon.availability(self.starlink.store, 86400))
        except Exception:                                   # noqa: BLE001 - the tile is a nicety
            log.debug('starlink tile', exc_info=True)
            sl = None
        sun = None
        try:
            pos = self.weather_position()
            if pos and pos.get('lat') is not None and pos.get('lon') is not None:
                rise, set_ = sun_times(float(pos['lat']), float(pos['lon']), time.time())
                sun = {'rise': rise, 'set': set_}
        except (TypeError, ValueError, AttributeError):
            sun = None
        phone = None
        if self.phone:
            phone = dict(self.phone, age=int(time.time() - self.phone['time']), min=PHONE_MIN, max=PHONE_MAX)
        return jsonr(dict(out, starlink=sl, sun=sun, phone=phone, weather=self.weather(), camera=self.camera.summary(), security=self.security_view(), version=VERSION, ok=True, time=int(time.time()), style=self.dashboard_style(),
                          authed=self.authed(req), password_set=bool(self.password) or not self.login, login=self.login))

    def _dashboard_switch(self, what, service, output, raw):
        """A Venus OS on/off switch (switch pane) or a GX relay set to manual. Nothing else."""
        if raw not in ('0', '1'):
            return jsonr({'ok': False, 'error': 'value must be 0 or 1'}, 400)
        value = dbus.Int32(int(raw), variant_level=1)
        if what == 'relay':
            n = int(output) if output in ('0', '1') else -1
            if self.relay_settings().get(n, {}).get('function') != RELAY_MANUAL:
                return jsonr({'ok': False, 'error': 'this relay is not set to manual in Venus OS'}, 409)
            name, path = 'com.victronenergy.system', '/Relay/%d/State' % n
        else:
            if not service.startswith('com.victronenergy.switch.') or not re.match(r'^[A-Za-z0-9_]{1,40}$', output):
                return jsonr({'ok': False, 'error': 'wrong switch'}, 400)
            try:
                v = self.dbus_dump(service)
            except dbus.exceptions.DBusException:
                return jsonr({'ok': False, 'error': 'device not found'}, 404)
            base = '/SwitchableOutput/%s/' % output
            if v.get('/Mgmt/ProcessName') in OUR_SWITCH_PROCESSES or not venus_onoff(v, base):
                return jsonr({'ok': False, 'error': 'not an on/off switch of Venus OS'}, 400)
            name, path = service, base + 'State'
        try:
            self.write_value(name, path, value)
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'the device did not accept it: %s' % e}, 502)
        return jsonr({'ok': True})

    # ---- the alarm camera: the dashboard phone's front camera (camera_store.py)
    CAMERA_TELEGRAM_S = 30            # at most one alarm photo to Telegram per this many seconds

    def api_camera(self, req):
        return jsonr(dict(self.camera.summary(), ok=True, photos=self.camera.photos()[:12]))

    def api_camera_arm(self, req):
        """The older on/off switch (app 1.1.x, dashboard): the alarm's mode on or off."""
        armed = req.form.get('armed', '')
        if armed not in ('0', '1'):
            return jsonr({'ok': False, 'error': 'armed must be 0 or 1'}, 400)
        if armed == '0' and (self.security.mode != 'off' or self.security.alarm):
            bad = self.check_code(req)
            if bad:
                return bad
        self.set_security_mode('on' if armed == '1' else 'off', 'the dashboard')
        return jsonr({'ok': True, 'armed': self.camera.armed})

    def api_camera_request(self, req):
        """'Take photo': the dashboard phone sees the request at its next refresh (a few seconds)."""
        return jsonr({'ok': True, 'request': self.camera.ask()})

    def api_camera_photo(self, req):
        """A JPEG from the phone (body = the image). Motion while armed also goes to Telegram."""
        reason = req.query.get('reason', '')
        if not req.headers.get('content-type', '').startswith('image/jpeg'):
            return jsonr({'ok': False, 'error': 'send the photo as image/jpeg'}, 400)
        pid, error = self.camera.add(req.body, reason, req.query.get('req'))
        if error:
            return jsonr({'ok': False, 'error': error}, 400)
        telegram = False
        sec = self.security
        if reason == 'motion' and sec.trigger('movement'):
            self.alarm_started()
        if sec.alarm and (reason == 'request' or (reason == 'motion' and time.time() - self.camera_sent >= self.CAMERA_TELEGRAM_S)):
            telegram = self.starlink.send_photo(self.camera.path(pid), self.alarm_caption())
            if telegram:
                self.camera_sent = time.time()
        return jsonr({'ok': True, 'id': pid, 'telegram': telegram})

    # ---- the alarm (security.py): modes off / on / auto, triggers, reports to Telegram, Telegram commands
    SECURITY_TICK_S, PHONE_SCAN_S = 5, 60
    TG_POLL_S, TG_POLL_ALARM_S = 20, 5
    ALARM_NOTE_S = 300                    # "still running" text when no photo came for this long

    def security_view(self):
        v = self.security.view()
        ble = self.phone_ble_state()
        # the board's own Bluetooth (the pairing needs it): 1, 0, None = not known
        v['bt'] = next((hit[1]['/Hydro/Bluetooth'] for hit in list(self._dumps.values())
                        if hit and hit[1] and '/Hydro/Bluetooth' in hit[1]), None)
        v.update(ble=None if not ble else {k: ble.get(k) for k in ('paired', 'pairing', 'msg', 'seen', 'rssi', 'fresh')})
        v.update(telegram=self.starlink.tg_ready(), gps=bool(self.notifier.last.get('gps')),
                 camera_age=None if not self.phone else int(time.time() - self.phone['time']),
                 since_text=time.strftime('%H:%M', time.localtime(v['alarm']['since'])) if v['alarm'] else None)
        return v

    def api_security(self, req):
        v = self.security_view()
        if self.security.hook_token and (self.authed(req) or not self.login):
            v['webhook_token'] = self.security.hook_token  # for the Shortcuts set-up; only with the PIN
        if self.security.track_token and (self.authed(req) or not self.login):
            v['track_token'] = self.security.track_token
            v['track_ago'] = self.phone_pos.pos and max(0, int(time.time() - self.phone_pos.pos['time']))
        return jsonr(dict(v, ok=True))

    def wrong_token(self, req, ip, token, want, what):
        """The error answer for a wrong token (counted like a wrong password), or None."""
        if self.throttled(ip):
            return jsonr({'ok': False, 'error': 'too many wrong tries, wait 5 minutes'}, 429)
        if not want:
            return jsonr({'ok': False, 'error': 'the %s link is switched off (mods page → Alarm)' % what}, 403)
        token = str(token or '')
        ok = len(token) == len(want)
        for x, y in zip(token.ljust(len(want)), want):
            ok = ok and x == y                         # no early exit on the first wrong character
        if ok:
            return None
        self.note_failure(ip, '%s:%s' % (what, token[:64]))
        log.warning('alarm: wrong %s token from %s', what, ip)
        return jsonr({'ok': False, 'error': 'wrong token'}, 403)

    def api_phone_position(self, req, ip):
        """Where the iPhone is: OwnTracks in HTTP mode posts JSON to ?token=...; a Shortcut can call it with lat and lon.
        Only for the map: the alarm's "in the van" does not use it."""
        bad = self.wrong_token(req, ip, (req.query or {}).get('token'), self.security.track_token, 'position')
        if bad:
            return bad
        now = time.time()
        d = dict(req.query or {})
        if req.body.strip():
            try:
                d = json.loads(req.body.decode('utf-8'))
            except ValueError:
                return jsonr({'ok': False, 'error': 'send JSON'}, 400)
        elif 'lat' not in d:
            return jsonr([])                           # OwnTracks sends empty messages too
        try:
            pos = security.parse_position(d, now)
        except ValueError as e:
            return jsonr({'ok': False, 'error': str(e)}, 400)
        if pos:
            self.phone_pos.put(pos, now)
        return jsonr([])                               # what OwnTracks expects: no messages for it

    def phone_on_map(self, gps):
        """The iPhone for /api/geofence, or None (off, or nothing received yet)."""
        p = self.phone_pos.pos
        if not p or not self.security.track_token:
            return None
        return {'lat': p['lat'], 'lon': p['lon'], 'acc': p['acc'], 'batt': p['batt'], 'ago': max(0, int(time.time() - p['time'])),
                'distance_m': round(notifier.distance_m(p['lat'], p['lon'], gps['lat'], gps['lon'])) if gps else None}

    def api_presence(self, req, ip):
        """The iPhone's Shortcuts automation: GET or POST /api/presence with token=... and event=arrive|leave
        (query or form). Its own secret token instead of the PIN, so a Shortcut needs no login. Wrong tokens count
        like wrong passwords (5 per 5 minutes per address)."""
        sec = self.security
        args = dict(req.query or {})
        args.update(req.form or {})
        bad = self.wrong_token(req, ip, args.get('token'), sec.hook_token, 'Shortcuts')
        if bad:
            return bad
        event = str(args.get('event') or '').strip().lower()
        try:
            back = sec.webhook(event)
        except ValueError as e:
            return jsonr({'ok': False, 'error': str(e)}, 400)
        log.info('alarm: Shortcuts says the iPhone %s', 'arrived' if event == 'arrive' else 'left')
        if back == 'back':
            self.starlink.alert('security-back', '✅ Your iPhone is back in the van: the alarm stopped (auto).', cooldown=0)
            self._notify_record('Alarm stopped: iPhone back (auto, Shortcuts)')
        self.security_sync()
        return jsonr({'ok': True, 'event': event, 'armed': sec.armed(), 'mode': sec.mode})

    def set_security_mode(self, mode, by):
        sec = self.security
        running = sec.alarm is not None
        sec.set_mode(mode)
        self._sec_armed = sec.armed()
        self.notify_change('security')
        log.info('alarm mode %s (%s)', mode, by)
        self._notify_record('Alarm %s (%s)' % ({'off': 'off', 'on': 'armed', 'auto': 'on auto'}[mode], by))
        if running and mode == 'off':
            self.starlink.alert('security-mode', '✅ Alarm stopped and switched off (%s).' % by, cooldown=0)
        self.security_sync()

    CODE_TRIES, CODE_WINDOW_S = 5, 300

    def check_code(self, req):
        """None when the disarm code is right, else the error response (5 wrong tries per 5 minutes, per address)."""
        ip = req.peer[0] if req.peer else ''
        now = time.time()
        tries = [t for t in self._code_fails.get(ip, []) if now - t < self.CODE_WINDOW_S]
        if len(tries) >= self.CODE_TRIES:
            return jsonr({'ok': False, 'error': 'too many wrong codes, wait 5 minutes', 'code': True}, 429)
        if self.security.code_ok(req.form.get('code')):
            self._code_fails.pop(ip, None)
            return None
        tries.append(now)
        self._code_fails[ip] = tries
        log.warning('alarm: wrong disarm code from %s', ip)
        self._notify_record('Alarm: wrong disarm code (%s)' % ip)
        if len(tries) >= 3:
            self.starlink.alert('security-code', '⚠️ %d wrong alarm codes were entered (%s).' % (len(tries), ip), cooldown=0)
        return jsonr({'ok': False, 'error': 'wrong code' if req.form.get('code') else 'enter the code', 'code': True}, 403)

    def api_security_set(self, req):
        f = req.form
        action = f.get('action', '')
        sec = self.security
        if ((action == 'disarm' or f.get('mode') == 'off') and (sec.mode != 'off' or sec.alarm)) or 'code' in f:
            bad = self.check_code(req)                    # switching off needs the code (and a code sent along must be right)
            if bad:
                return bad
        if action == 'disarm':
            self.set_security_mode('off', 'the mods page')
        elif action == 'test':
            if self.security.start('test'):
                self.alarm_started()
        elif f.get('mode') in security.MODES:
            self.set_security_mode(f['mode'], f.get('by') == 'dashboard' and 'the dashboard' or 'the mods page')
        else:
            return jsonr({'ok': False, 'error': 'mode must be off, on or auto'}, 400)
        return jsonr(dict(self.security_view(), ok=True))

    def api_security_settings(self, req):
        f = req.form
        values = {}
        if self.security.armed() or self.security.alarm or f.get('disarm_code'):
            bad = self.check_code(req)                    # armed (triggers!) or a new code: the current code first
            if bad:
                return bad
        if f.get('disarm_code'):
            if not (f['disarm_code'].isdigit() and 4 <= len(f['disarm_code']) <= 8):
                return jsonr({'ok': False, 'error': 'the new code has to be 4 to 8 digits'}, 400)
            values['disarm_code'] = f['disarm_code']
        if f.get('webhook') in ('new', 'off'):           # the Shortcuts link: a new token, or none (switched off)
            values['webhook_token'] = os.urandom(12).hex() if f['webhook'] == 'new' else None
        if f.get('track') in ('new', 'off'):             # the iPhone's position: the same
            values['track_token'] = os.urandom(12).hex() if f['track'] == 'new' else None
        if f.get('webhook_hold_h', '') != '':
            try:
                n = int(f['webhook_hold_h'])
            except ValueError:
                return jsonr({'ok': False, 'error': 'webhook_hold_h has to be a number'}, 400)
            if not 0 <= n <= 48:
                return jsonr({'ok': False, 'error': 'webhook_hold_h has to be between 0 and 48'}, 400)
            values['webhook_hold_h'] = str(n)
        if 'phone_mac' in f:
            mac = security.norm_mac(f['phone_mac'])
            if f['phone_mac'].strip() and not mac:
                return jsonr({'ok': False, 'error': 'the Wi-Fi address looks like 12:34:56:78:9a:bc'}, 400)
            values['phone_mac'] = mac or None
        for key, lo, hi in (('phone_away_min', 2, 120), ('interval_s', 15, 600)):
            if f.get(key, '') != '':
                try:
                    n = int(f[key])
                except ValueError:
                    return jsonr({'ok': False, 'error': '%s has to be a number' % key}, 400)
                if not lo <= n <= hi:
                    return jsonr({'ok': False, 'error': '%s has to be between %d and %d' % (key, lo, hi)}, 400)
                values[key] = str(n)
        for t in security.TRIGGERS:
            if f.get('trigger_' + t) in ('0', '1'):
                values['trigger_' + t] = 'yes' if f['trigger_' + t] == '1' else 'no'
        if not values:
            return jsonr({'ok': False, 'error': 'nothing to save'}, 400)
        old_mac = self.security.phone_mac
        text = self.read_text(self.driver_config)
        new = ct.set_values(text, 'security', values)
        problem = ct.check_syntax(new)
        if problem:
            return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 400)
        ct.write_file(self.driver_config, new)
        self.reload_security()
        if f.get('track') == 'off':
            self.phone_pos.clear()
        if 'webhook_token' in values:
            self.security.hook_until = None                # a new or no link: an old "arrive" no longer counts
            self.security.save()
            self.security_sync()
        if self.security.phone_mac != old_mac:
            self.security.phone_scanned = self.security.phone_seen = None   # a new phone: start again
            self.security_scan()
        return jsonr(dict(self.security_view(), ok=True, message='Saved'))

    def reload_security(self):
        self.security.configure(ct.parse_ini(self.read_text(self.driver_config)).get('security', {}))
        self.security_sync()

    def _reason(self):
        a = self.security.alarm or {}
        return security.REASON_TEXT.get(a.get('reason'), a.get('reason') or '')

    def alarm_caption(self):
        gps = self.notifier.last.get('gps')
        text = '🚨 ALARM: %s · %s' % (self._reason(), time.strftime('%H:%M:%S'))
        if gps:
            text += ' · ' + notifier.map_link(gps['lat'], gps['lon'])
        return text + ' · send "disarm" to stop'

    def alarm_started(self):
        reason = self._reason()
        log.warning('ALARM: %s', reason)
        self._notify_record('ALARM: %s' % reason)
        gps = self.notifier.last.get('gps')
        where = (' ' + notifier.map_link(gps['lat'], gps['lon'])) if gps else ''
        self.starlink.alert('security-alarm', '🚨🚨 ALARM in the van: %s (%s).%s Photos and the position every %d s until '
                            'you send "disarm" (or switch it off on the mods page).' % (
                                reason, time.strftime('%H:%M'), where, self.security.interval_s), cooldown=0)
        self._alarm_note = time.time()
        self.security_sync()
        self.security_report()

    def security_sync(self):
        """The dashboard phone's camera watches while the alarm is armed (and movement is a trigger) or running."""
        sec = self.security
        want = bool((sec.armed() and sec.triggers.get('movement')) or sec.alarm)
        if self.camera.armed != want:
            self.camera.set_armed(want)
        armed = bool(sec.armed())
        if armed != self._armed_written and security.write_armed(armed):
            self._armed_written = armed                   # the I/O board's "Van moving" reads it
        self.publish_alarm()                               # and the alarm in Venus OS

    def security_report(self):
        """A running alarm: a photo from the dashboard phone and the position (a Telegram live location)."""
        sec = self.security
        sec.last_report = time.time()
        self.camera.ask()                                  # the photo comes back as reason=request
        gps = self.notifier.last.get('gps')
        if gps and self.starlink.tg_ready():
            chat = self.starlink.tg['chat_id']
            if sec.live_message:
                self.starlink.tg_call('editMessageLiveLocation', {'chat_id': chat, 'message_id': sec.live_message,
                                                                  'latitude': gps['lat'], 'longitude': gps['lon']})
            else:
                def done(answer):
                    mid = ((answer or {}).get('result') or {}).get('message_id')
                    if mid and sec.alarm:
                        sec.live_message = mid
                        sec.save()
                self.starlink.tg_call('sendLocation', {'chat_id': chat, 'latitude': gps['lat'], 'longitude': gps['lon'],
                                                       'live_period': 86400}, done)
        if time.time() - max(self.camera_sent, self._alarm_note) >= self.ALARM_NOTE_S:
            self._alarm_note = time.time()                 # no photos arrive (phone off?): a text now and then
            self.starlink.alert('security-note', '🚨 The alarm is still running (%s), but no photo comes from the '
                                'dashboard phone. Send "disarm" to stop.' % self._reason(), cooldown=0)

    def security_tick(self):
        """Timer: keep the camera in step, report while the alarm runs, tell when auto arms or disarms."""
        try:
            sec = self.security
            if sec.phone_track():
                self.notify_change('security')
            armed = sec.armed()
            if self._sec_armed is not None and armed != self._sec_armed and sec.mode == 'auto':
                self.starlink.alert('security-auto', '🔒 Alarm armed: your iPhone left the van.' if armed else
                                    '🔓 Alarm disarmed: your iPhone is back in the van.', cooldown=0)
                self._notify_record('Alarm %s (auto)' % ('armed' if armed else 'disarmed'))
            self._sec_armed = armed
            self.security_sync()
            self.ms_sync_arm()
            if sec.report_due():
                self.security_report()
            if time.time() - self._tg_polled >= (self.TG_POLL_ALARM_S if sec.alarm else self.TG_POLL_S):
                self.telegram_poll()
        except Exception:                                      # never stop the timer
            log.exception('alarm tick failed')
        return True

    ALARM_INSTANCE = 35

    def publish_alarm(self):
        """The alarm in Venus OS: a digital input "Van alarm" that is in alarm while the alarm runs. Venus OS shows a
        notification (on the screen, in VRM) named "Alarm triggered: <reason>"."""
        if self.alarm_dev is False:
            return
        if self.alarm_dev is None:
            try:
                import venus_service
                if venus_service.VeDbusService is None:
                    raise RuntimeError('velib_python not found')
                self.alarm_dev = venus_service.DigitalInputDevice(
                    self.bus, VAN_ALARM, product_name='Van alarm', connection='Venus OS mods',
                    default_instance=self.ALARM_INSTANCE, custom_name='Van alarm', timeout_s=3600)
            except Exception as e:                                   # noqa: BLE001 - the page works without it
                log.warning('The alarm is not shown in Venus OS: %s', e)
                self.alarm_dev = False
                return
        a = self.security.alarm
        state = (a['reason'], a['since']) if a else None
        if state != self._alarm_dev_state:
            self._alarm_dev_state = state
            self.alarm_dev.publish(2 if a else 0, 'Alarm triggered: %s' % self._reason() if a else 'Van alarm')
        else:
            self.alarm_dev.mark_seen()

    PHONE_BLE_FILE = os.path.join(HERE, 'state', 'phone_ble.json')   # written by io_board.py
    BLE_SEEN_S, BLE_FRESH_S = 90, 180

    def phone_ble_state(self):
        """The I/O extension's view of the iPhone over Bluetooth, or None (no firmware 5.4, no recent answer)."""
        try:
            with open(self.PHONE_BLE_FILE) as f:
                st = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(st, dict):
            return None
        st['fresh'] = time.time() - (st.get('time') or 0) < self.BLE_FRESH_S
        return st

    def security_scan(self):
        """Timer: is the iPhone in the van? Bluetooth through the I/O extension (works with a sleeping iPhone),
        and / or its Wi-Fi address (ARP, its own process: an ARP sweep takes a few seconds). Either one is enough."""
        sec = self.security
        ble = self.phone_ble_state()
        if ble and ble.get('fresh'):
            sec.phone_ble = bool(ble.get('paired'))
        ble_known = bool(ble and ble.get('fresh') and ble.get('paired'))
        ble_here = ble_known and isinstance(ble.get('seen'), int) and 0 <= ble['seen'] <= self.BLE_SEEN_S

        def result(present, ip=None, how=None):
            if sec.scanned(present, ip, how) == 'back':
                self.starlink.alert('security-back', '✅ Your iPhone is back in the van: the alarm stopped (auto).', cooldown=0)
                self._notify_record('Alarm stopped: iPhone back (auto)')
            self.security_sync()

        if not sec.phone_mac:
            if ble_known:                              # Bluetooth only (no answer from the board: no verdict)
                result(ble_here, how='bluetooth')
            return True
        if self._scan_busy:
            return True
        self._scan_busy = True

        def done(rc, out):
            self._scan_busy = False
            try:
                r = json.loads(out.decode('utf-8', 'replace'))
            except ValueError:
                r = {'error': 'no answer (%s)' % rc}
            if r.get('error'):
                log.warning('iPhone search: %s', r['error'])
                if ble_known:
                    result(ble_here, how='bluetooth')
                return
            if ble_here:
                result(True, r.get('ip'), 'bluetooth')
            else:
                result(bool(r.get('present')), r.get('ip'), 'wifi' if r.get('present') else None)
        starlink_hub.run_async([sys.executable, os.path.join(HERE, 'security.py'), 'scan', sec.phone_mac], done, timeout=25)
        return True

    def api_security_phone(self, req):
        """Pair the iPhone with the I/O extension over Bluetooth (or forget it): the board restarts into pairing mode."""
        action = req.form.get('action', '')
        if action not in ('pair', 'forget'):
            return jsonr({'ok': False, 'error': 'action must be pair or forget'}, 400)
        if self.security.armed() or self.security.alarm:
            bad = self.check_code(req)
            if bad:
                return bad
        ok, error, status = self.send_sender_command('phone ' + action)
        if not ok:
            return jsonr({'ok': False, 'error': error}, status)
        if action == 'forget':
            self.security.phone_ble = False
        return jsonr({'ok': True, 'message': 'Sent to the I/O extension. ' + (
            'It restarts as "Van alarm" for 3 minutes: on the iPhone open Settings → Bluetooth, tap "Van alarm", then Pair.'
            if action == 'pair' else 'It forgets the iPhone.')})

    def telegram_poll(self):
        """Commands to the bot from the owner's chat: disarm, arm, auto, status."""
        if self._tg_busy or not self.starlink.tg_ready():
            return
        self._tg_busy = True
        self._tg_polled = time.time()
        sec = self.security

        def done(answer):
            self._tg_busy = False
            if not answer or not answer.get('ok'):
                return
            offset, commands = security.telegram_commands(answer.get('result'), self.starlink.tg['chat_id'],
                                                          newer_than=self.started - 60)
            if offset and offset != sec.tg_offset:
                sec.tg_offset = offset
                sec.save()
            for c in commands:
                self.telegram_command(c)
        params = {'timeout': 0, 'allowed_updates': '["message"]'}
        if sec.tg_offset:
            params['offset'] = sec.tg_offset
        self.starlink.tg_call('getUpdates', params, done)

    def telegram_command(self, c):
        sec = self.security
        if c == 'disarm':
            was = sec.alarm is not None
            sec.disarm()
            self._sec_armed = False
            self.security_sync()
            self._notify_record('Alarm off (Telegram)')
            self.starlink.alert('security-cmd', '✅ Alarm stopped and switched off.' if was else '🔓 Alarm off.', cooldown=0)
        elif c in ('arm', 'auto'):
            sec.set_mode('on' if c == 'arm' else 'auto')
            self._sec_armed = sec.armed()
            self.security_sync()
            self._notify_record('Alarm %s (Telegram)' % ('armed' if c == 'arm' else 'on auto'))
            self.starlink.alert('security-cmd', sec.status_text(), cooldown=0)
        elif c == 'status':
            self.starlink.alert('security-cmd', sec.status_text(), cooldown=0)
        elif c == 'code':                                  # only the owner's chat gets here
            self.starlink.alert('security-cmd', '🔑 The disarm code is %s%s.' % (
                sec.code, ' (the first code)' if sec.code == security.DEFAULT_CODE else ''), cooldown=0)

    def api_camera_image(self, req):
        pid = req.query.get('id') or ((self.camera.photos()[:1] or [{}])[0].get('id'))
        data = self.camera.read(pid)
        if data is None:
            return jsonr({'ok': False, 'error': 'no such photo'}, 404)
        return Response(200, data, 'image/jpeg')

    # ---- the dashboard phone's battery: kept between PHONE_MIN and PHONE_MAX with the I/O board's USB socket
    def api_phone(self, req):
        """The phone app reports its battery about once a minute; the Pi switches the USB socket."""
        try:
            level = int(req.form.get('level', ''))
        except ValueError:
            return jsonr({'ok': False, 'error': 'level must be a number'}, 400)
        if not 0 <= level <= 100:
            return jsonr({'ok': False, 'error': 'level must be 0-100'}, 400)
        auto = req.form.get('auto', '1') != '0'
        self.phone = {'level': level, 'charging': req.form.get('charging') == '1', 'auto': auto, 'time': time.time(),
                      'camera': (req.form.get('camera') or '')[:160],             # the alarm camera's state, for the dashboard
                      'switched': (self.phone or {}).get('switched')}
        action = None
        if auto:
            name, v, others = self.ioboard_services()
            if name and '/SwitchableOutput/usb/State' in v:
                action = phone_decision(level, bool(v.get('/SwitchableOutput/usb/State')))
                if action is not None and self._set_usb(name, action):
                    self.phone['switched'] = action
        return jsonr({'ok': True, 'usb': action})

    def _set_usb(self, name, on):
        try:
            self.write_value(name, '/SwitchableOutput/usb/State', dbus.Int32(int(on), variant_level=1))
            log.info('phone charging %s', 'on' if on else 'off')
            return True
        except dbus.exceptions.DBusException as e:
            log.warning('phone charging: %s', e)
            return False

    def phone_watchdog(self):
        """Timer: the phone has gone quiet with its USB socket switched off by us -> on again."""
        p = self.phone
        if p and p.get('switched') == 0 and time.time() - p['time'] > PHONE_SILENT_S:
            name, v, others = self.ioboard_services()
            if name and self._set_usb(name, 1):
                p['switched'] = 1
                log.warning('phone silent for %d min: USB socket on again', PHONE_SILENT_S // 60)
        return True

    def api_dashboard_set(self, req):
        """The dashboard's Victron controls. Only these four, each checked: nothing else can be written."""
        what, service, raw = req.form.get('what', ''), req.form.get('service', ''), req.form.get('value', '')
        if what in ('switch', 'relay'):
            return self._dashboard_switch(what, service, req.form.get('output', ''), raw)
        kinds = {'multi_mode': 'vebus', 'multi_limit': 'vebus', 'solar_mode': 'solarcharger', 'dcdc_mode': 'dcdc'}
        if what not in kinds:
            return jsonr({'ok': False, 'error': 'unknown control'}, 400)
        if not service.startswith('com.victronenergy.%s.' % kinds[what]):
            return jsonr({'ok': False, 'error': 'wrong device for this control'}, 400)
        try:
            v = self.dbus_dump(service)
        except dbus.exceptions.DBusException:
            return jsonr({'ok': False, 'error': 'device not found'}, 404)
        try:
            number = float(raw)
        except ValueError:
            return jsonr({'ok': False, 'error': 'not a number'}, 400)
        if what == 'multi_mode':
            if v.get('/ModeIsAdjustable') == 0 or int(number) != number or int(number) not in MULTI_MODES:
                return jsonr({'ok': False, 'error': 'mode cannot be set'}, 400)
            path, value = '/Mode', dbus.Int32(int(number), variant_level=1)
        elif what == 'multi_limit':
            if v.get('/Ac/ActiveIn/CurrentLimitIsAdjustable') == 0 or _num(v.get('/Ac/ActiveIn/CurrentLimit')) is None:
                return jsonr({'ok': False, 'error': 'the shore current limit cannot be set (set on the MultiPlus or a panel)'}, 409)
            if not 1 <= number <= 50:
                return jsonr({'ok': False, 'error': 'limit must be between 1 and 50 A'}, 400)
            path, value = '/Ac/ActiveIn/CurrentLimit', dbus.Double(number, variant_level=1)
        else:
            if v.get('/Mode') not in (1, 4):
                return jsonr({'ok': False, 'error': 'this device cannot be switched from Venus OS'}, 409)
            if number not in (1, 4):
                return jsonr({'ok': False, 'error': 'value must be 1 (on) or 4 (off)'}, 400)
            path, value = '/Mode', dbus.Int32(int(number), variant_level=1)
        try:
            self.write_value(service, path, value)
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'the device did not accept it: %s' % e}, 502)
        return jsonr({'ok': True})

    # --------------------------------------------------------- fridge controls
    FRIDGE_OUTPUTS = ('power', 'eco', 'setpoint', 'setpoint2')

    def fridge_switch(self):
        try:
            names = [str(n) for n in self.bus.list_names() if str(n).startswith('com.victronenergy.switch.')]
        except dbus.exceptions.DBusException:
            return None, {}
        for name in names:
            try:
                values = self.dbus_dump(name)          # from the cache: a request never waits on D-Bus
            except dbus.exceptions.DBusException:
                continue
            if values.get('/Mgmt/ProcessName') == 'fridge_venus.py':
                return name, values
        return None, {}

    def api_fridge(self, req):
        name, v = self.fridge_switch()
        if not name:
            return jsonr({'ok': True, 'available': False})
        zones = []
        for ch in ('setpoint', 'setpoint2'):
            base = '/SwitchableOutput/%s/' % ch
            if base + 'Name' in v:
                zones.append({'output': ch, 'name': v.get(base + 'Settings/CustomName') or v.get(base + 'Name'),
                              'target': v.get(base + 'Dimming'), 'current': v.get(base + 'Measurement'),
                              'min': v.get(base + 'Settings/DimmingMin'), 'max': v.get(base + 'Settings/DimmingMax'),
                              'step': v.get(base + 'Settings/StepSize') or 1})
        return jsonr({'ok': True, 'available': True, 'service': name, 'connected': v.get('/Connected'),
                      'power': v.get('/SwitchableOutput/power/State'), 'eco': v.get('/SwitchableOutput/eco/State'), 'zones': zones})

    def api_fridge_set(self, req):
        output, raw = req.form.get('output', ''), req.form.get('value', '')
        if output not in self.FRIDGE_OUTPUTS:
            return jsonr({'ok': False, 'error': 'unknown control'}, 400)
        name, v = self.fridge_switch()
        if not name:
            return jsonr({'ok': False, 'error': 'the fridge controls are not available (the fridge has not been read yet, or control = no)'}, 409)
        try:
            if output in ('power', 'eco'):
                if raw not in ('0', '1'):
                    return jsonr({'ok': False, 'error': 'value must be 0 or 1'}, 400)
                path, value = '/SwitchableOutput/%s/State' % output, dbus.Int32(int(raw), variant_level=1)
            else:
                target = float(raw)
                lo = v.get('/SwitchableOutput/%s/Settings/DimmingMin' % output)
                hi = v.get('/SwitchableOutput/%s/Settings/DimmingMax' % output)
                if lo is not None and hi is not None and not lo <= target <= hi:
                    return jsonr({'ok': False, 'error': 'the set point must be between %g and %g' % (lo, hi)}, 400)
                path, value = '/SwitchableOutput/%s/Dimming' % output, dbus.Double(target, variant_level=1)
        except ValueError:
            return jsonr({'ok': False, 'error': 'not a number'}, 400)
        try:
            self.write_value(name, path, value)
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'the driver did not accept it: %s' % e}, 502)
        return jsonr({'ok': True, 'message': 'Sent. The fridge takes a few seconds to answer.'})

    # ------------------------------------------------------------ I/O board (io_board.py)
    IOBOARD_OUTPUTS = ('ebl', 'out1', 'out2', 'usb')

    def ioboard_services(self):
        """The I/O board driver's services: (switch name, switch values, [(name, values)] of its inputs and climate)."""
        try:
            names = [str(n) for n in self.bus.list_names() if str(n).startswith('com.victronenergy.')]
        except dbus.exceptions.DBusException:
            return None, {}, []
        switch, sv, others = None, {}, []
        for name in sorted(names):
            kind = name.split('.')[2] if name.count('.') >= 2 else ''
            if kind not in ('switch', 'digitalinput', 'temperature'):
                continue
            try:
                values = self.dbus_dump(name)          # from the cache: a request never waits on D-Bus
            except dbus.exceptions.DBusException:
                continue
            if values.get('/Mgmt/ProcessName') != 'io_board.py':
                continue
            if kind == 'switch':
                switch, sv = name, values
            else:
                others.append((name, values))
        return switch, sv, others

    def api_ioboard(self, req):
        name, v, others = self.ioboard_services()
        if not name:
            return jsonr({'ok': True, 'available': False})
        outputs = []
        for ch in self.IOBOARD_OUTPUTS:
            base = '/SwitchableOutput/%s/' % ch
            if base + 'Name' in v:
                outputs.append({'output': ch, 'name': v.get(base + 'Settings/CustomName') or v.get(base + 'Name'),
                                'state': v.get(base + 'State'), 'available': v.get(base + 'Status') != 0x20,
                                'load': v.get('/IoBoard/Out%sLoad' % ch[-1]) if ch in ('out1', 'out2') else None})
        inputs, climate = [], None
        for svc, values in others:
            if svc.startswith('com.victronenergy.temperature.'):
                climate = {'name': values.get('/CustomName'), 'c': values.get('/Temperature'),
                           'rh': values.get('/Humidity'), 'dew': values.get('/DewPoint'), 'connected': values.get('/Connected')}
            else:
                inputs.append({'service': svc, 'key': svc.rsplit('_', 1)[-1] if re.search(r'_in[123]$', svc) else None,
                               'name': values.get('/CustomName') or values.get('/ProductName'),
                               'alarm': values.get('/Alarm'), 'state': values.get('/State')})
        io = dict((k.split('/')[-1], v.get(k)) for k in v if k.startswith('/IoBoard/'))
        try:
            unused = json.loads(v.get('/IoBoard/Unused') or '[]')
        except (TypeError, ValueError):
            unused = []
        return jsonr({'ok': True, 'available': True, 'service': name, 'connected': v.get('/Connected'), 'unused': unused,
                      'name': v.get('/CustomName'), 'outputs': outputs, 'inputs': inputs, 'climate': climate, 'io': io})

    IOBOARD_DEFAULTS = {'custom_name': 'I/O board',
                        'in1_mode': 'alarm', 'in2_mode': 'off', 'in3_mode': 'off',
                        'movement_alarm': 'no', 'dew_warning': 'yes', 'climate_service': 'yes'}

    def api_ioboard_add(self, req):
        """Set up the I/O board driver from the page: [io_board] in config.ini (kept if it is there) and the service on."""
        text = self.read_text(self.driver_config) or ''
        parsed = ct.parse_ini(text)
        section = next((x for x in parsed if ct.kind_of(x, parsed[x]) == 'io_board'), 'io_board')
        if section not in parsed:
            values = dict(self.IOBOARD_DEFAULTS)
            clean, errors = ct.validate_section('io_board', values)
            if errors:
                return jsonr({'ok': False, 'error': 'Please check: ' + '; '.join(errors.values())}, 400)
            new = ct.set_values(text, section, clean)
            problem = ct.check_syntax(new)
            if problem:
                return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 400)
            ct.write_file(self.driver_config, new)
        if 'io_board' not in self.init_services():
            return jsonr({'ok': False, 'error': 'the io_board service is missing: update the Venus OS mods first'}, 409)
        was_running = self.set_service('io_board', 'enable')
        if was_running:
            self.restart_service('io_board')
        return jsonr({'ok': True, 'section': section, 'message': 'I/O board driver on. It shows up in Venus OS within a minute.'})

    def api_ioboard_set(self, req):
        output, raw = req.form.get('output', ''), req.form.get('value', '')
        if output not in self.IOBOARD_OUTPUTS:
            return jsonr({'ok': False, 'error': 'unknown control'}, 400)
        if raw not in ('0', '1'):
            return jsonr({'ok': False, 'error': 'value must be 0 or 1'}, 400)
        name, v, others = self.ioboard_services()
        if not name:
            return jsonr({'ok': False, 'error': 'the I/O board driver is not running (install.sh io_board)'}, 409)
        try:
            self.write_value(name, '/SwitchableOutput/%s/State' % output, dbus.Int32(int(raw), variant_level=1))
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'the driver did not accept it: %s' % e}, 502)
        return jsonr({'ok': True, 'message': 'Sent. The board answers within a few seconds.'})

    def api_starlink_dashboard(self, req):
        m = self.starlink
        out = dict(m.dashboard(), ok=True, enabled=m.enabled, usage=m.usage())
        out['summary'] = m.summary()
        return jsonr(out)

    def api_starlink_energy(self, req):
        m = self.starlink
        return jsonr({'ok': True, 'enabled': m.enabled, 'energy': m.energy(), 'usage': m.usage(),
                      'hist_error': m.hist_error, 'hist_time': m.hist_time})

    def api_starlink_log(self, req):
        raw = req.query.get('window', '')
        window = max(3600, min(90 * 86400, int(raw))) if raw.isdigit() else 86400
        return jsonr(dict(self.starlink.log_view(window), ok=True, window=window))

    def api_starlink_test(self, req):
        m = self.starlink
        if not m.start_speedtest(manual=True):
            return jsonr({'ok': False, 'error': 'a test is already running'}, 409)
        return jsonr({'ok': True, 'message': 'Speed test started (about %d MB of data)' % (m.test_down_mb + m.test_up_mb)})

    # ------------------------------------------------------- notifications
    def _notify_send(self, key, text, cooldown):
        return self.starlink.alert(key, text, cooldown)

    def _notify_record(self, text):
        self.starlink.store.add_series('notify', [int(time.time()), text], keep=100)
        self.starlink.store.save()

    @staticmethod
    def _alarm_rows(device, values):
        for path, v in values.items():
            if (path.startswith('/Alarms/') or path == '/Alarm') and isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                yield {'device': device, 'path': path, 'value': v}

    def notify_snapshot(self):
        """What the notifier needs, read from the Victron devices on D-Bus."""
        snap = {'batteries': [], 'alarms': [], 'gps': None, 'dcdc': [], 'outdoor': None, 'forecast': self.forecast()}
        self.gps_info = None
        try:
            names = sorted(str(n) for n in self.bus.list_names() if str(n).startswith('com.victronenergy.'))
        except dbus.exceptions.DBusException:
            return snap
        for name in names:
            kind = name.split('.')[2] if name.count('.') >= 2 else ''
            if kind in ('settings', 'platform'):
                continue
            try:
                v = self.dbus_dump(name)
            except Exception as e:                              # one odd service must not stop the others
                log.debug('notifications: %s: %s', name, e)
                continue
            label = v.get('/CustomName') or v.get('/ProductName') or name.split('.')[-1]
            # the van's alarm has its own Telegram messages; the I/O board's "Van moving" (tilt sensor) also
            # feels people inside, so it only counts while the van alarm is armed
            quiet = name.endswith('.' + VAN_ALARM) or (kind == 'digitalinput' and name.endswith('_move')
                                                       and not self.security.armed())
            if not quiet:
                snap['alarms'].extend(self._alarm_rows(label, v))
            if kind == 'battery' and isinstance(v.get('/Soc'), (int, float)):
                snap['batteries'].append({'name': label, 'soc': float(v['/Soc'])})
            elif kind == 'gps' and snap['gps'] is None:
                self.gps_info = {'service': name, 'fix': v.get('/Fix'), 'lat': v.get('/Position/Latitude')}
                lat, lon = v.get('/Position/Latitude'), v.get('/Position/Longitude')
                if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and v.get('/Fix', 1):
                    snap['gps'] = {'lat': float(lat), 'lon': float(lon)}
                    if isinstance(v.get('/Altitude'), (int, float)):
                        snap['gps']['alt'] = float(v['/Altitude'])      # for the micro sensors' CO2 pressure compensation
            elif kind == 'temperature' and snap['outdoor'] is None and v.get('/TemperatureType') == 4 \
                    and isinstance(v.get('/Temperature'), (int, float)) and v.get('/Connected', 1):
                snap['outdoor'] = float(v['/Temperature'])
            elif kind == 'dcdc':
                snap['dcdc'].append({'name': label, 'state': v.get('/State'), 'mode': v.get('/Mode'),
                                     'volts': v.get('/Dc/0/Voltage'), 'amps': v.get('/Dc/0/Current')})
        return snap

    def notify_check(self):
        """Timer: look at the camper and send what changed."""
        try:
            snap = self.notify_snapshot()
            self.notifier.check(snap)
            self.record_track(snap.get('gps'))
            self._orion_states, started = security.engine_started(self._orion_states, snap.get('dcdc'))
            if started and self.security.trigger('engine'):
                self.alarm_started()
            if self.security.moved(snap.get('gps')) and self.security.trigger('geofence'):
                self.alarm_started()
        except Exception:                                      # a bad reading must never stop the timer
            log.exception('notification check failed')
        return True

    TRACK_STEP_M, TRACK_EVERY_S = 25, 900

    def record_track(self, gps):
        """Remember where the camper has been (a point after every 25 m, or every 15 minutes), for the map."""
        if not gps:
            return
        rows = self.starlink.store.data.setdefault('series', {}).setdefault('track', [])
        now = time.time()
        if rows and now - rows[-1][0] < self.TRACK_EVERY_S and \
                notifier.distance_m(rows[-1][1], rows[-1][2], gps['lat'], gps['lon']) < self.TRACK_STEP_M:
            return
        self.starlink.store.add_series('track', [int(now), round(gps['lat'], 6), round(gps['lon'], 6)], keep=400)
        self.starlink.store.save()

    # ------------------------------------------------------------- weather
    WEATHER_EVERY_S = 1800
    WEATHER_URL = 'https://api.open-meteo.com/v1/forecast'          # free, no key; only changed by the tests

    def forecast(self):
        w = self._weather
        return w['result'] if w and time.time() - w['time'] < 3 * 3600 else None

    def weather(self):
        """Today and the next 3 days for the dashboard, or None (no position, no internet, switched off)."""
        w = self._weather
        return w.get('days') if w and self.weather_on and time.time() - w['time'] < 6 * 3600 else None

    def weather_position(self):
        gps = self.notifier.last.get('gps')
        if gps:
            return gps
        rows = self.starlink.store.data.get('series', {}).get('track', [])
        return {'lat': rows[-1][1], 'lon': rows[-1][2]} if rows else None      # where the camper was last seen

    def poll_weather(self):
        """Timer: the next 24 hours of temperature at the camper's position, every half hour or after a drive."""
        n = self.notifier
        pos = self.weather_position()
        if not pos or self._weather_busy or not (n.on['freeze'] or n.on['cold'] or self.weather_on):
            return True
        w = self._weather
        if w and time.time() - w['time'] < self.WEATHER_EVERY_S and \
                notifier.distance_m(pos['lat'], pos['lon'], w['lat'], w['lon']) < 10000:
            return True
        self._weather_busy = True
        url = ('%s?latitude=%.3f&longitude=%.3f&current=temperature_2m,weather_code,wind_speed_10m&hourly=temperature_2m'
               '&forecast_hours=24&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max'
               '&forecast_days=4&timezone=auto') % (self.WEATHER_URL, pos['lat'], pos['lon'])

        def done(rc, out):
            self._weather_busy = False
            text = out.decode('utf-8', 'replace') if rc == 0 else ''
            result = notifier.parse_forecast(text) if text else None
            if result:
                self._weather = {'time': time.time(), 'lat': pos['lat'], 'lon': pos['lon'], 'result': result,
                                 'days': notifier.parse_weather(text)}
            else:
                log.warning('Could not read the weather forecast')
        starlink_hub.run_async(['curl', '-s', '-m', '15', url], done, timeout=20)
        return True

    def api_notifications(self, req):
        tg = self.starlink.tg
        rows = self.starlink.store.data.get('series', {}).get('notify', [])
        return jsonr({'ok': True, 'ready': bool(tg['enabled'] and tg['token'] and tg['chat_id']),
                      'live': self.notifier.view(), 'recent': rows[-15:][::-1],
                      'kinds': [{'group': g, 'id': k, 'label': l, 'field': f} for g, k, l, _p, f in notifier.TG_KINDS]})

    def api_geofence(self, req):
        """The map: the camper, its track and the alarm's geofence (where the van was when the alarm was armed)."""
        sec = self.security
        gps = self.notifier.last.get('gps')
        rows = self.starlink.store.data.get('series', {}).get('track', [])
        home = sec.view()['arm_pos']
        distance = state = None
        if home and gps:
            distance = round(notifier.distance_m(home['lat'], home['lon'], gps['lat'], gps['lon']))
            state = 'out' if distance > sec.fence_m else 'in'
        phone = self.phone_on_map(gps) if self.authed(req) or not self.login else None
        return jsonr({'ok': True, 'gps': gps, 'phone': phone, 'home': home, 'radius': sec.fence_m, 'distance_m': distance, 'state': state,
                      'armed': sec.armed(), 'on': sec.triggers.get('geofence'), 'track': rows[-200:],
                      'gps_found': bool(self.gps_info), 'gps_fix': bool(self.gps_info and self.gps_info.get('fix'))})

    def api_fence_set(self, req):
        """The alarm's geofence distance ([security] fence_m), applied at once. While armed: the code first."""
        f = req.form
        try:
            radius = int(float(f.get('radius', '')))
        except ValueError:
            return jsonr({'ok': False, 'error': 'the distance has to be a number of metres'}, 400)
        if not 20 <= radius <= 100000:
            return jsonr({'ok': False, 'error': 'the distance has to be between 20 m and 100 km'}, 400)
        if self.security.armed() or self.security.alarm:
            bad = self.check_code(req)
            if bad:
                return bad
        text = self.read_text(self.driver_config)
        new = ct.set_values(text, 'security', {'fence_m': str(radius)})
        problem = ct.check_syntax(new)
        if problem:
            return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 500)
        ct.write_file(self.driver_config, new)
        self.security.fence_m = radius
        return jsonr({'ok': True, 'message': 'Saved'})

    def api_telegram_test(self, req):
        m = self.starlink
        if not (m.tg['enabled'] and m.tg['token'] and m.tg['chat_id']):
            return jsonr({'ok': False, 'error': 'Telegram is not set up: enable it and fill in the bot token and chat ID, save and restart the page'}, 400)
        m.test_message()
        return jsonr({'ok': True, 'message': 'Test message queued'})

    # ----------------------------------------------------- network tools
    DEBUG_HOST_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.:_-]{0,99}$')
    DEBUG_URL_RE = re.compile(r'^https?://[A-Za-z0-9][A-Za-z0-9.:_/?&=%+~#@,;!*()\[\]-]{0,200}$')

    def api_debug_start(self, req):
        tool, target = req.form.get('tool', ''), req.form.get('target', '').strip()
        host_tools = {'ping': (['ping', '-c', '4', '-W', '2'], 14), 'traceroute': (['traceroute', '-n', '-m', '15', '-w', '1', '-q', '1'], 35),
                      'dns': (['nslookup'], 12)}
        if tool in host_tools:
            if not self.DEBUG_HOST_RE.match(target):
                return jsonr({'ok': False, 'error': 'enter a host name or an IP address'}, 400)
            argv, limit = host_tools[tool]
            argv = argv + [target]
        elif tool == 'http':
            if not self.DEBUG_URL_RE.match(target):
                return jsonr({'ok': False, 'error': 'enter a URL starting with http:// or https://'}, 400)
            argv, limit = ['curl', '-sS', '-I', '-m', '10', '-w', '\n--- total %{time_total}s, connect %{time_connect}s, remote %{remote_ip}\n', target], 14
        else:
            return jsonr({'ok': False, 'error': 'unknown tool'}, 400)
        self.jobs = dict((k, v) for k, v in getattr(self, 'jobs', {}).items() if time.time() - v['time'] < 600)
        job_id = str(int(time.time() * 1000))
        job = self.jobs[job_id] = {'time': time.time(), 'done': False, 'out': '', 'cmd': ' '.join(argv[:3]) + ' ...'}

        def finished(rc, out):
            text = out.decode('utf-8', 'replace')[:20000]
            if rc is None:
                text += '\n(stopped after %d s)' % limit
            elif rc != 0 and not text.strip():
                text = 'exit code %s, no output' % rc
            job.update(done=True, out=text, rc=rc)
        starlink_hub.run_async(argv, finished, timeout=limit)
        return jsonr({'ok': True, 'job': job_id})

    def api_debug_result(self, req):
        job = getattr(self, 'jobs', {}).get(req.query.get('job', ''))
        if job is None:
            return jsonr({'ok': False, 'error': 'unknown job'}, 404)
        return jsonr({'ok': True, 'done': job['done'], 'out': job['out']})

    # ------------------------------------------------------------- updates
    UPDATE_REPO = 'mich-crypto/Venusosmods'
    update_info = None

    def installed_version(self):
        try:
            with open(os.path.join(HERE, '.version')) as f:
                return f.read().strip()[:40] or None
        except OSError:
            return None

    def api_firmware(self, req):
        """Every device's firmware for the Update page (the checks of GitHub are made by their own routes)."""
        services = {n: d for n, (t, d) in list(self._dumps.items()) if d}
        info = self.update_info or {}
        installed = self.installed_version()
        mods = {'installed': installed, 'latest': info.get('latest'),
                'available': bool(info.get('latest') and installed and installed != info.get('latest'))}
        nodes = []
        for nid, v in sorted(self.ms_configured().items()):
            st = ms.read_json(ms.state_path(self.state_dir, nid), {}) or {}
            nodes.append({'name': v.get('custom_name') or nid, 'fw': (st.get('status') or {}).get('fw')})
        rows = firmware_list(services, mods, (getattr(self, 'sender_fw_info', None) or {}).get('latest'),
                             nodes, (self.ms_fw_info or {}).get('latest'))
        return jsonr({'ok': True, 'devices': rows})

    @staticmethod
    def update_check_stale(checked, now, on_page):
        """Ask GitHub again? After 10 min while the Updates page asks, else after 6 h (60 GitHub calls an hour)."""
        return now - (checked or 0) > (600 if on_page else 6 * 3600)

    def api_update_check(self, req):
        info = self.update_info or {}
        stale = self.update_check_stale(info.get('checked'), time.time(), req.query.get('page') == '1')
        if (req.query.get('refresh') == '1' or stale) and not info.get('checking'):
            self.update_info = info = dict(info, checking=True, error=None)   # an old error is not shown while checking again

            def got(rc, out):
                raw = out.decode('utf-8', 'replace')
                text = raw if rc == 0 else ''
                sha = re.search(r'"sha":\s*"([0-9a-f]{40})"', text)
                msg = re.search(r'"message":\s*"((?:[^"\\]|\\.)*)"', text)
                date = re.search(r'"date":\s*"([^"]+)"', text)
                self.update_info = {'checked': time.time(), 'checking': False,
                                    'error': None if sha else self.fetch_error(rc, raw),
                                    'latest': sha.group(1) if sha else (info.get('latest')),
                                    'message': (msg.group(1).split('\\n')[0] if msg else info.get('message')),
                                    'date': date.group(1) if date else info.get('date')}
            starlink_hub.run_async(self.fetch_argv('https://api.github.com/repos/%s/commits/master' % self.UPDATE_REPO),
                                   got, timeout=25, with_errors=True)
        installed = self.installed_version()
        info = self.update_info or {}
        return jsonr({'ok': True, 'installed': installed, 'latest': info.get('latest'), 'message': info.get('message'),
                      'date': info.get('date'), 'error': info.get('error'), 'checking': bool(info.get('checking')),
                      'available': bool(info.get('latest') and installed != info.get('latest')),
                      'running': self.update_running(), 'all': self.update_all_view(), 'waits': self.update_waits(), 'previous': routes_maint.previous_info(self.prev_dir())})

    UPDATE_LOG_NAME = 'update.log'       # in state/: kept over a reboot, so a stuck update can be looked at afterwards

    @property
    def UPDATE_LOG(self):
        return os.path.join(self.state_dir, self.UPDATE_LOG_NAME)

    UPDATE_LOGS_KEPT = 3

    def rotate_update_logs(self):
        """update.log -> update.log.1 -> update.log.2: the log of an update that hung is still there after the next."""
        base = self.UPDATE_LOG
        for i in range(self.UPDATE_LOGS_KEPT - 1, 0, -1):
            older = base if i == 1 else '%s.%d' % (base, i - 1)
            try:
                os.replace(older, '%s.%d' % (base, i))
            except OSError:
                pass

    def run_maint_script(self, script, *args):
        """update.sh / rollback.sh as their own process (its own session: it outlives this server's restart),
        output into UPDATE_LOG. A copy in /tmp runs: the script replaces its own file while it runs."""
        os.makedirs(self.state_dir, exist_ok=True)
        run = os.path.join('/tmp', 'venusosmods-' + os.path.basename(script))
        try:
            with open(script, 'rb') as src, open(run, 'wb') as dst:
                dst.write(src.read())
        except OSError:
            run = script
        self.rotate_update_logs()
        with open(self.UPDATE_LOG, 'w') as log_file:        # the script keeps its own copy of the file
            log_file.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), os.path.basename(script)))
            log_file.flush()
            return subprocess.Popen(['sh', run] + list(args), stdout=log_file, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True)

    @staticmethod
    def fetch_argv(url, timeout=10):
        """Download url to stdout with curl, or wget when curl is missing or fails (the
        installer uses wget too). On failure the output ends with the reason."""
        # errors are kept back and only shown when both fail, so a good answer stays clean
        script = ('f=/tmp/venusosmods-fetch.$$; '
                  'e1=$(curl -fsSL -m %d -o "$f" "$1" 2>&1) && { cat "$f"; rm -f "$f" 2>/dev/null; exit 0; }; '
                  'e2=$(wget -q -T %d -O "$f" "$1" 2>&1) && { cat "$f"; rm -f "$f" 2>/dev/null; exit 0; }; '
                  'rm -f "$f" 2>/dev/null; echo "curl: ${e1:-failed}" >&2; echo "wget: ${e2:-failed}" >&2; exit 1') % (timeout, timeout)
        return ['sh', '-c', script, 'fetch', url]

    @staticmethod
    def fetch_error(rc, text):
        """Short reason for a failed download, for the page."""
        if rc is None:
            return 'could not reach GitHub (timed out: is the Pi online?)'
        lines = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith('<')]
        reason = '; '.join(l for l in lines[-4:] if l.startswith(('curl', 'wget', 'sh:')))
        return 'could not reach GitHub' + (' (%s)' % reason[:200] if reason else '')

    # ------------------------------------------------ ESP32 I/O extension firmware

    def api_sender_fw(self, req):
        """Latest sensor firmware on GitHub (firmware/bin/VERSION), checked at most every 6 h."""
        info = getattr(self, 'sender_fw_info', None) or {}
        stale = time.time() - info.get('checked', 0) > 6 * 3600
        if (req.query.get('refresh') == '1' or stale) and not info.get('checking'):
            self.sender_fw_info = info = dict(info, checking=True)

            def got(rc, out):
                raw = out.decode('utf-8', 'replace')
                text = raw.strip() if rc == 0 else ''
                ok = bool(re.match(r'^\d+(\.\d+)+$', text))
                self.sender_fw_info = {'checked': time.time(), 'checking': False,
                                       'latest': text if ok else info.get('latest'),
                                       'error': None if ok else self.fetch_error(rc, raw)}
            starlink_hub.run_async(self.fetch_argv('https://raw.githubusercontent.com/%s/master/firmware/bin/VERSION'
                                                   % self.UPDATE_REPO), got, timeout=25, with_errors=True)
        info = getattr(self, 'sender_fw_info', None) or {}
        return jsonr({'ok': True, 'latest': info.get('latest'), 'error': info.get('error'),
                      'checking': bool(info.get('checking')), 'running': self.sender_update_running()})

    def sender_update_running(self):
        job = self.fw_job
        if job and job['state'] in ('downloading', 'sent', 'fetched'):
            self.fw_progress()                 # a hanging update ends even when nobody watches its log
        return bool(job and job['state'] in ('downloading', 'sent', 'fetched'))

    def sender_section(self):
        """The [esp32] section of config.ini (first one), as a dict."""
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read(self.driver_config)
        except configparser.Error:
            return None
        for name in parser.sections():
            if ct.kind_of(name, parser[name]) == 'esp32':
                return dict(parser[name], section=name)
        return None

    # -------------------------------- I/O extension firmware update (over the Wi-Fi network)
    #
    # 1. the Pi downloads the app image from GitHub,
    # 2a. via 'upload' (the default): the water driver posts the file to the board's /update, or
    # 2b. via 'wifi': the Pi offers it at http://<pi>:8088/fw/<random>.bin for 10 minutes (no password,
    #     one-time) and the water driver sends the board "fwget <that address>",
    # 3. the board installs it and restarts; its next check-in reports the new version.
    FW_URLS = {'io': 'https://raw.githubusercontent.com/%s/master/firmware/bin/WEBPAGE-UPDATE-ONLY_io_board.bin',
               'devkit': 'https://raw.githubusercontent.com/%s/master/firmware/bin/WEBPAGE-UPDATE-ONLY_devboard.bin'}

    def sender_board(self):
        """'io' only when the sensor says it is the I/O board; anything else gets the dev-board build,
        which is safe on both (it only uses the pins both have)."""
        sec = self.sender_section()
        if not sec:
            return 'devkit'
        try:
            return 'io' if self.sender_device(sec)[1].get('/Hydro/Board') == 'io' else 'devkit'
        except Exception:
            return 'devkit'
    FW_FILE = '/tmp/venusosmods-sensor-fw.bin'
    FW_OFFER_S = 600

    def fw_log(self, text):
        self.fw_job['log'].append('%s  %s' % (time.strftime('%H:%M:%S'), text))

    def own_ip(self):
        """The Pi's address on the local network (the route to the internet)."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('8.8.8.8', 80))           # no packet is sent: only picks the route
            ip = s.getsockname()[0]
            s.close()
            return ip
        except OSError:
            pass
        try:                                     # no route to the internet: the first local address
            out = subprocess.run(['ip', '-o', '-4', 'addr', 'show', 'scope', 'global'],
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3).stdout.decode()
            m = re.search(r'inet (\d+\.\d+\.\d+\.\d+)/', out)
            return m.group(1) if m else None
        except (OSError, subprocess.SubprocessError):
            return None

    def sender_device(self, sec):
        service = sec.get('service') or 'esp32_hydro'
        for d in self.devices()[0]:
            if d['service'] == 'com.victronenergy.tank.%s' % service:
                return 'com.victronenergy.tank.%s' % service, d['values']
        return 'com.victronenergy.tank.%s' % service, {}

    def api_sender_update(self, req):
        if self.sender_update_running():
            return jsonr({'ok': False, 'error': 'an update is already running'}, 409)
        why = self.update_blocked('io')
        if why:
            return jsonr({'ok': False, 'error': why}, 409)
        sec = self.sender_section()
        if not sec:
            return jsonr({'ok': False, 'error': 'no I/O extension set up'}, 400)
        name, values = self.sender_device(sec)
        via = 'wifi' if req.form.get('via') == 'wifi' else 'upload'      # 'bluetooth' from an old page: an upload
        if values.get('/Hydro/LinkStatus') != 'ok' and not values.get('/Hydro/ReadTime'):
            return jsonr({'ok': False, 'error': 'no answer from the I/O extension over Wi-Fi yet, so the Pi can\'t reach it'}, 409)
        self.fw_job = {'state': 'downloading', 'log': [], 'started': time.time(), 'token': None, 'via': via,
                       'from_version': values.get('/FirmwareVersion'), 'name': name, 'size': 0, 'pct': -10, 'link': 'Wi-Fi'}
        self.fw_log('Downloading the latest sensor firmware from GitHub ...')
        script = ('curl -fsSL -m 120 -o "$2" "$1" 2>&1 && exit 0; '
                  'wget -q -T 120 -O "$2" "$1" 2>&1 && exit 0; exit 1')
        starlink_hub.run_async(['sh', '-c', script, 'fetch', self.FW_URLS[self.sender_board()] % self.UPDATE_REPO, self.FW_FILE],
                               self._fw_downloaded, timeout=150, with_errors=True)
        return jsonr({'ok': True, 'message': 'Update started over Wi-Fi.'})

    def _fw_downloaded(self, rc, out):
        job = self.fw_job
        try:
            with open(self.FW_FILE, 'rb') as f:
                data = f.read()
        except OSError:
            data = b''
        if rc != 0 or len(data) < 100000 or data[0] != 0xE9 or data[27] != 0x3C:
            job['state'] = 'failed'
            self.fw_log('Download failed: %s' % (self.fetch_error(rc, out.decode('utf-8', 'replace'))
                                                  if rc != 0 else 'not a sensor firmware file'))
            return
        job['data'], job['size'] = data, len(data)
        if job['via'] == 'upload':
            # the water driver posts the file to the board's /update in one go
            self.fw_log('Got %d kB. Sending it to the I/O extension over the Wi-Fi network (under a minute) ...' % (len(data) // 1024))
            try:
                self.bus.call_blocking(job['name'], '/Hydro/Command', BUS_ITEM, 'SetValue', 'v',
                                       [dbus.String('ota ' + self.FW_FILE, variant_level=1)], timeout=4)
            except dbus.exceptions.DBusException as e:
                job['state'] = 'failed'
                self.fw_log('The water driver did not take the command: %s' % e)
                return
            job['state'], job['sent'] = 'sent', time.time()
            return
        job['token'] = os.urandom(8).hex()
        ip = self.own_ip()
        if not ip:
            job['state'] = 'failed'
            self.fw_log('The Pi has no network address the I/O extension could download from.')
            return
        url = 'http://%s:%d/fw/%s.bin' % (ip, self.http_port, job['token'])
        self.fw_log('Got %d kB. Offering it to the I/O extension at %s' % (len(data) // 1024, url.rsplit('/', 1)[0] + '/...'))
        self.fw_log('Asking the I/O extension to download it ...')
        try:
            self.bus.call_blocking(job['name'], '/Hydro/Command', BUS_ITEM, 'SetValue', 'v',
                                   [dbus.String('fwget ' + url, variant_level=1)], timeout=4)
        except dbus.exceptions.DBusException as e:
            job['state'] = 'failed'
            self.fw_log('The water driver did not take the command: %s' % e)
            return
        job['state'] = 'sent'
        job['sent'] = time.time()

    def serve_sensor_fw(self, path):
        job = self.fw_job
        ok = (job and job.get('token') and path == '/fw/%s.bin' % job['token'] and job['state'] in ('sent', 'fetched')
              and time.time() - job.get('sent', 0) < self.FW_OFFER_S)
        if not ok:
            return Response(404, 'not found', 'text/plain')
        if job['state'] == 'sent':
            job['state'] = 'fetched'
            self.fw_log('The I/O extension is downloading the firmware (%d kB) ...' % (job['size'] // 1024))
        return Response(200, job['data'], 'application/octet-stream')

    def fw_progress(self):
        """Move the job on from what the driver reports (command answer, version, errors)."""
        job = self.fw_job
        if job and job['state'] == 'downloading' and time.time() - job['started'] > 300:
            job['state'] = 'failed'
            self.fw_log('The download from GitHub did not finish.')
            return
        if not job or job['state'] not in ('sent', 'fetched'):
            return
        try:
            values = self.dbus_dump(job['name'], max_age=2)
        except dbus.exceptions.DBusException:
            values = {}
        pct = values.get('/Hydro/OtaProgress')
        seen = (pct, values.get('/Hydro/CommandResult'))
        if seen != job.get('seen'):
            job['seen'], job['moved'] = seen, time.time()          # something happened: not stuck
        if job['via'] == 'upload' and time.time() - job.get('moved', job['sent']) > self.FW_STALL_S:
            job['state'] = 'failed'
            self.fw_log('No progress for %d minutes: given up. The I/O extension keeps its old firmware '
                        '(it drops an unfinished upload by itself after 3 minutes).' % (self.FW_STALL_S // 60))
            self._driver_ota_cancel(job)
            return
        if job['via'] == 'upload' and isinstance(pct, (int, float)) and pct >= job['pct'] + 10:
            job['pct'] = int(pct) // 10 * 10
            self.fw_log('Sent %d %%' % pct)
        answer = values.get('/Hydro/CommandResult') or ''
        if answer and answer != job.get('answer'):
            job['answer'] = answer
            self.fw_log('Sensor: %s' % answer)
            if answer.startswith(('error', 'wrong', 'no answer')):
                job['state'] = 'failed'
                return
        err = values.get('/Hydro/FwError') or ''
        if err and job.get('sent') and (values.get('/Hydro/LinkTime') or 0) > job['sent']:
            job['state'] = 'failed'
            self.fw_log('Sensor: %s. It keeps its old firmware.' % err)
            return
        now_v = values.get('/FirmwareVersion')
        fresh = (values.get('/Hydro/LinkTime') or 0) > job.get('sent', 0)
        up = values.get('/Hydro/Uptime')
        # a new version, or the same one installed again: then the I/O extension has restarted since the command
        restarted = isinstance(up, (int, float)) and up < time.time() - job.get('sent', 0) and not err
        if now_v and fresh and (now_v != job['from_version'] or restarted):
            job['state'] = 'done'
            self.fw_log('Done: the I/O extension now runs firmware %s%s.' % (now_v, '' if now_v != job['from_version'] else ' (installed again)'))
            return
        if time.time() - job.get('sent', 0) > (self.FW_OFFER_S if job['via'] == 'wifi' else 1800):
            job['state'] = 'failed'
            self.fw_log('No new version reported within 10 minutes: the I/O extension keeps its old firmware. '
                        'Check that it is on the Wi-Fi, or update on the I/O extension\'s own page.')

    def api_sender_live(self, req):
        """Live view on/off: the water driver connects and reads the raw signal (15 min)."""
        on = req.form.get('on', '1') == '1'
        sec = self.sender_section()
        if not sec:
            return jsonr({'ok': False, 'error': 'no I/O extension set up'}, 400)
        name = 'com.victronenergy.tank.%s' % (sec.get('service') or 'esp32_hydro')
        try:
            rc = self.bus.call_blocking(name, '/Hydro/Live', BUS_ITEM, 'SetValue', 'v',
                                        [dbus.Int32(1 if on else 0, variant_level=1)], timeout=4)
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'the water driver did not answer (is it running?): %s' % e}, 502)
        if rc not in (0, None):
            return jsonr({'ok': False, 'error': 'no reading from the I/O extension yet, so the Pi does not know where to connect'}, 409)
        if on:
            self.mark_hot(name, 30)            # the live view keeps it read every 0.5 s while it asks
        return jsonr({'ok': True, 'message': 'Live view on for 15 minutes.' if on else 'Live view off.'})

    LIVE_PATHS = ('/Hydro/Live', '/Hydro/Signal', '/Hydro/SignalUnit', '/Hydro/RawHeightMm',
                  '/Hydro/LiveHeightMm', '/Hydro/LiveLitres', '/Hydro/LiveTime', '/Hydro/LinkStatus')

    def api_sender_live_values(self, req):
        """The live view's few values: from the cache, which the live view keeps read every 0.5 s (hot)."""
        sec = self.sender_section()
        if not sec:
            return jsonr({'ok': False, 'error': 'no I/O extension set up'}, 400)
        name = 'com.victronenergy.tank.%s' % (sec.get('service') or 'esp32_hydro')
        self.mark_hot(name, 30)
        try:
            values = self.dbus_dump(name)
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'the water driver did not answer: %s' % e}, 502)
        return jsonr({'ok': True, 'now': time.time(), 'values': dict((p, values.get(p)) for p in self.LIVE_PATHS)})

    # ------------------------------------------------ Wi-Fi networks (Venus OS uses connman)
    CONNMAN_DIRS = ('/var/lib/connman', '/data/var/lib/connman')

    def wifi_services(self):
        """[{name, id, state, strength, security}] of the Wi-Fi networks connman sees, or None."""
        try:
            mgr = self.bus.get_object('net.connman', '/', introspect=False)
            services = mgr.GetServices(dbus_interface='net.connman.Manager', timeout=4)
        except dbus.exceptions.DBusException:
            return None
        out, seen = [], set()
        for path, props in services:
            if str(props.get('Type', '')) != 'wifi':
                continue
            name = str(props.get('Name', '') or '')
            if not name or name in seen:
                continue                             # hidden networks, and the same network twice
            seen.add(name)
            out.append({'name': name, 'id': str(path).rsplit('/', 1)[-1], 'state': str(props.get('State', '')),
                        'strength': int(props.get('Strength', 0) or 0), 'path': str(path),
                        'saved': bool(props.get('Favorite', False)), 'error': str(props.get('Error', '') or ''),
                        'security': [str(x) for x in props.get('Security', [])]})
        return sorted(out, key=lambda n: -n['strength'])

    def connman_passphrase(self, service_id):
        """The stored password of a network the Pi has joined (connman keeps it as root)."""
        if not re.match(r'^[A-Za-z0-9_]+$', service_id or ''):
            return None
        for base in self.CONNMAN_DIRS:
            try:
                with open(os.path.join(base, service_id, 'settings')) as f:
                    for line in f:
                        if line.startswith('Passphrase='):
                            return line.split('=', 1)[1].rstrip('\n')
            except OSError:
                continue
        return None

    def api_wifi_networks(self, req):
        nets = self.wifi_services()
        if nets is None:                             # no connman (a Pi without Wi-Fi): not an error for the page
            return jsonr({'ok': True, 'available': False, 'pi': None, 'networks': []})
        pi = next((n['name'] for n in nets if n['state'] in ('ready', 'online')), None)
        return jsonr({'ok': True, 'available': True, 'pi': pi,
                      'networks': [dict((k, n[k]) for k in ('name', 'strength', 'state')) for n in nets]})

    # Commands for the I/O extension, sent at once over the Wi-Fi network by the water driver (no restart).
    # The answer arrives in /Hydro/CommandResult, which the page asks for with GET.
    SENDER_CMD = re.compile(r'^(tilt level|phone (pair|forget)|wifi (mode (van|ap)|join [^\n\r]{1,100}|forget [^\t\n\r]{1,32}|scan)|reboot|dlog|bt (on|off)|grey threshold \d{3,4}|truma sim (on|off|err ([WE]\d{1,3}|0))|truma|truma set( (heat=(on|off)|room=\d{1,2}|fan=(eco|high)|water=(off|eco|hot|boost)|energy=(gas|electricity|mix)|power=(0|900|1800)|timer=(on|off)|tstart=\d\d:\d\d|tstop=\d\d:\d\d|troom=\d{1,2}|twater=(off|eco|hot|boost))){1,9})$')

    def send_sender_command(self, cmd):
        """(ok, error, status) of handing one command to the water driver."""
        if self.sender_update_running():
            return False, 'a firmware update of the I/O extension is running', 409
        sec = self.sender_section()
        if not sec:
            return False, 'no I/O extension set up', 400
        name = 'com.victronenergy.tank.%s' % (sec.get('service') or 'esp32_hydro')
        try:
            rc = self.bus.call_blocking(name, '/Hydro/Command', BUS_ITEM, 'SetValue', 'v',
                                        [dbus.String(cmd, variant_level=1)], timeout=4)
        except dbus.exceptions.DBusException as e:
            return False, 'the water driver did not answer (is it running?): %s' % e, 502
        if rc not in (0, None):
            return False, 'no reading from the I/O extension yet, so the Pi does not know where to send it', 409
        self.patch_cache(name, '/Hydro/CommandResult', None)   # the driver clears it too; its answer comes in the cache
        return True, None, 200

    def api_sender_cmd(self, req):
        cmd = (req.form.get('c') or '').strip('\r\n ')
        if not self.SENDER_CMD.match(cmd):
            return jsonr({'ok': False, 'error': 'not a command for the I/O extension'}, 400)
        ok, error, status = self.send_sender_command(cmd)
        return jsonr({'ok': True} if ok else {'ok': False, 'error': error}, status)

    def api_sender_cmd_result(self, req):
        sec = self.sender_section()
        if not sec:
            return jsonr({'ok': False, 'error': 'no I/O extension set up'}, 400)
        try:
            # from the cache: the driver is read every 0.5 s while a command is out (patch_cache marks it hot)
            values = self.dbus_dump('com.victronenergy.tank.%s' % (sec.get('service') or 'esp32_hydro'))
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'the water driver did not answer: %s' % e}, 502)
        return jsonr({'ok': True, 'result': values.get('/Hydro/CommandResult') or None})

    def api_sender_use_pi_wifi(self, req):
        """Connect the I/O extension to the Wi-Fi the Pi is on; the password goes from connman to the I/O extension,
        never through the browser."""
        nets = self.wifi_services() or []
        cur = next((n for n in nets if n['state'] in ('ready', 'online')), None)
        if cur is None:
            return jsonr({'ok': False, 'error': 'The Pi is not on Wi-Fi (cable?): choose the network and type its password.'}, 409)
        open_net = not cur['security'] or cur['security'] == ['none']
        pw = '' if open_net else self.connman_passphrase(cur['id'])
        if pw is None:
            return jsonr({'ok': False, 'error': 'The Pi\'s Wi-Fi password could not be read: type it in.', 'ssid': cur['name']}, 409)
        ok, error, status = self.send_sender_command('wifi join %s\t%s' % (cur['name'], pw or ''))
        if not ok:
            return jsonr({'ok': False, 'error': error}, status)
        return jsonr({'ok': True, 'ssid': cur['name'], 'message': 'Sent to the I/O extension: join the Pi\'s Wi-Fi “%s”.' % cur['name']})

    FW_STALL_S = 240

    def _driver_ota_cancel(self, job):
        try:
            self.bus.call_blocking(job['name'], '/Hydro/Command', BUS_ITEM, 'SetValue', 'v',
                                   [dbus.String('ota cancel', variant_level=1)], timeout=4)
        except dbus.exceptions.DBusException:
            pass                               # driver gone: nothing is sending anyway

    def api_sender_update_cancel(self, req):
        """Stop a sensor update that hangs: the page is free again at once."""
        job = self.fw_job
        if not job or not self.sender_update_running():
            return jsonr({'ok': True, 'message': 'No update is running.'})
        job['state'] = 'failed'
        if job['via'] == 'upload':
            self.fw_log('Cancelled on the page. If the file was already sent, the I/O extension may still install it.')
            self._driver_ota_cancel(job)
        else:
            # a download over Wi-Fi can't be stopped from here: it ends by itself within a few minutes
            self.fw_log('Cancelled on the page. If the I/O extension was already downloading, it may still finish and restart.')
        return jsonr({'ok': True, 'message': 'Update cancelled. The I/O extension keeps its old firmware.'})

    def api_sender_update_log(self, req):
        self.fw_progress()
        job = self.fw_job or {'state': None, 'log': []}
        return jsonr({'ok': True, 'state': job['state'], 'text': '\n'.join(job['log']),
                      'running': self.sender_update_running()})

    def update_running(self):
        if getattr(self, 'update_starting', False):
            return True
        proc = getattr(self, 'update_proc', None)
        return proc is not None and proc.poll() is None

    def api_update_run(self, req):
        """Answers at once; saving the running version and starting update.sh follow right after the answer,
        so the page never waits for the copy (a slow SD card) and starts following the log straight away."""
        if self.update_running():
            return jsonr({'ok': False, 'error': 'an update is already running'}, 409)
        why = self.update_blocked('mods')         # it restarts the drivers: not while one sends firmware to a device
        if why:
            return jsonr({'ok': False, 'error': why}, 409)
        script = os.path.join(HERE, 'update.sh')
        if not os.path.isfile(script):
            return jsonr({'ok': False, 'error': 'update.sh not found'}, 400)
        self.update_starting = True
        GLib.timeout_add(50, self._update_start, script)
        return jsonr({'ok': True, 'message': 'Update started. The page restarts when it is done.'})

    def _update_start(self, script):
        try:
            self.keep_previous()                 # one tap back if the new version misbehaves
            self.update_proc = self.run_maint_script(script)
        except OSError as e:
            log.warning('could not start the update: %s', e)
            try:
                with open(self.UPDATE_LOG, 'a') as f:
                    f.write('could not start the update: %s\n' % e)
            except OSError:
                pass
        finally:
            self.update_starting = False
        return False

    def api_update_log(self, req):
        try:
            with open(self.UPDATE_LOG) as f:
                text = f.read()[-6000:]
        except OSError:
            text = ''
        return jsonr({'ok': True, 'text': text, 'running': self.update_running()})

    def venus_version(self):
        try:
            with open('/opt/victronenergy/version') as f:
                return f.readline().strip()
        except OSError:
            return ''

    # ------------------------------------------------------------ micro sensors (microsensor_link.py)
    # Found by their UDP hello, added with a key (token) of their own, driven by microsensor.py.
    MS_SERVICE = 'microsensor'
    MS_JOB_KEEP_S = 600

    def on_microsensor_hello(self, hello):
        old = self.ms_seen.get(hello['id'])
        new = self.ms_seen.add(hello)
        if new:
            log.info('micro sensor %s (%s) heard at %s%s', hello['id'], hello['type'], hello['ip'],
                     '' if hello['id'] in self.ms_configured() else ': new')
        if new or (old and old.get('ip') != hello['ip']) or time.time() - self._ms_seen_saved > 30:
            self._ms_seen_saved = time.time()
            ms.write_json(os.path.join(self.state_dir, 'microsensors_seen.json'),
                          dict((n['id'], n) for n in self.ms_seen.fresh()))

    def ms_configured(self):
        """{id: section values} of the [microsensor_<id>] sections."""
        out = {}
        try:
            parsed = ct.parse_ini(self.read_text(self.driver_config) or '')
        except Exception:                                  # noqa: BLE001 - a broken file shows elsewhere
            return out
        for section, values in parsed.items():
            nid = ms.id_of_section(section)
            if nid:
                out[nid] = dict(values, section=section)
        return out

    def ms_new(self):
        return self.ms_seen.new_ones(self.ms_configured())

    def ms_address(self, nid, values=None):
        values = values if values is not None else self.ms_configured().get(nid, {})
        seen = self.ms_seen.get(nid)
        return (values.get('host') or '').strip() or (seen or {}).get('ip') or \
            (ms.read_json(ms.state_path(self.state_dir, nid), {}) or {}).get('address') or ''

    def ms_job(self, nid, method, path, data=None, token=None, then=None, label=''):
        """One request to a node in the background; the page reads the answer at /api/microsensor_job."""
        addr = self.ms_address(nid)
        job_id = os.urandom(6).hex()
        now = time.time()
        self.ms_jobs = dict((k, v) for k, v in self.ms_jobs.items() if now - v['started'] < self.MS_JOB_KEEP_S)
        job = self.ms_jobs[job_id] = {'done': False, 'ok': False, 'text': '', 'started': now, 'label': label}
        if not addr:
            job.update(done=True, text='The sensor\'s address is unknown: is it on the van Wi-Fi?')
            return job_id

        def finished(rc, out):
            code, text = ms.parse_answer(rc, out)
            job.update(done=True, ok=code == 200, code=code, text=text.strip() if code else text)
            if then:
                try:
                    then(job)
                except Exception:                          # noqa: BLE001
                    log.exception('micro sensor job follow-up failed')
        starlink_hub.run_async(ms.request_argv('http://%s%s' % (addr, path), method=method, data=data, token=token, timeout=8),
                     finished, timeout=10)
        return job_id

    def api_microsensors(self, req):
        conf = self.ms_configured()
        nodes = []
        for nid, v in sorted(conf.items()):
            st = ms.read_json(ms.state_path(self.state_dir, nid), {}) or {}
            status = st.get('status') or {}
            age = int(time.time() - st['ok_time']) if st.get('ok_time') else None
            nodes.append({'id': nid, 'section': v['section'], 'type': v.get('type'), 'name': v.get('custom_name') or nid,
                          'address': self.ms_address(nid, v), 'status': status, 'summary': ms.node_summary(status),
                          'age': age, 'online': age is not None and age < 30, 'updating': self.ms_updating(nid),
                          'error': '' if self.ms_updating(nid) else st.get('error') or '',
                          'fw': status.get('fw'), 'co2_notify': v.get('co2_notify') or 'warning',
                          'update': bool(status.get('fw') and ms.newer((self.ms_fw_info or {}).get('latest'), status.get('fw'))),
                          'intrusion_alarm': v.get('intrusion_alarm') or 'no'})
        info = self.ms_fw_info or {}
        return jsonr({'ok': True, 'nodes': nodes, 'found': self.ms_new(), 'listening': self.ms_listening,
                      'armed': self.security.armed(), 'trigger': bool(self.security.triggers.get('presence')),
                      'service': next((s for s in self.service_states() if s['name'] == self.MS_SERVICE), None),
                      'fw_latest': info.get('latest'), 'fw_error': info.get('error'), 'fw_job': self.ms_fw_view()})

    def api_microsensor_history(self, req):
        """The last 7 days in 15-min points: air [t, co2, temp, rh, n], presence [t, seen, intrusion, n];
        presence also 'events' [[t, 'seen' | 'empty' | 'intrusion'], ...], one per change."""
        nid = (req.query.get('id') or '').strip().lower()
        v = self.ms_configured().get(nid)
        if not v:
            return jsonr({'ok': False, 'error': 'unknown sensor'}, 404)
        r = {'ok': True, 'id': nid, 'type': v.get('type'), 'step': ms.HIST_STEP_S,
             'points': ms.read_json(ms.hist_path(self.state_dir, nid), []) or []}
        if v.get('type') == 'presence':
            r['events'] = ms.read_json(ms.activity_path(self.state_dir, nid), []) or []
        return jsonr(r)

    def api_microsensor_add(self, req):
        nid = (req.form.get('id') or '').strip().lower()
        seen = self.ms_seen.get(nid)
        if not ms.ID_RE.match(nid):
            return jsonr({'ok': False, 'error': 'unknown sensor'}, 400)
        if not seen:
            return jsonr({'ok': False, 'error': 'The sensor is not on the network right now (no hello for 2 minutes).'}, 409)
        if seen['type'] not in ms.TYPES:
            return jsonr({'ok': False, 'error': 'The sensor found no radar or SCD40 on its header: check the soldering.'}, 409)
        if self.MS_SERVICE not in self.init_services():
            return jsonr({'ok': False, 'error': 'the microsensor service is missing: update the Venus OS mods first'}, 409)
        name = (req.form.get('name') or '').strip()[:32] or seen['name']
        if any(c in name for c in '"\\%\n\r'):
            return jsonr({'ok': False, 'error': 'the name can\'t contain quotes, backslashes or %'}, 400)
        old = self.ms_configured().get(nid, {})
        token = old.get('token') or ms.new_token()

        def paired(job):
            if not job['ok']:
                job['text'] = ('The sensor refused: ' + job['text']) if job.get('code') else job['text']
                return
            text = self.read_text(self.driver_config) or ''
            taken = set()
            for v in self.ms_configured().values():
                try:
                    taken.add(int(v.get('device_instance') or 0))
                except ValueError:
                    pass
            inst = next(i for i in range(60, 200, 2) if i not in taken)
            values = {'type': seen['type'], 'token': token, 'custom_name': name,
                      'device_instance': old.get('device_instance') or str(inst)}
            if seen['type'] == 'air':
                values['co2_notify'] = old.get('co2_notify') or 'warning'
            new = ct.set_values(text, ms.section_for(nid), values)
            problem = ct.check_syntax(new)
            if problem:
                job.update(ok=False, text='config.ini would be invalid: ' + problem)
                return
            ct.write_file(self.driver_config, new)
            if self.set_service(self.MS_SERVICE, 'enable'):
                self.restart_service(self.MS_SERVICE)
            self._notify_record('Micro sensor added: %s (%s)' % (name, seen['type']))
            job['text'] = '%s added. Its values show up in Venus OS within a minute.' % name
        job_id = self.ms_job(nid, 'POST', '/api/pair', ms.form({'token': token, 'port': self.http_port}), token=token,
                             then=paired, label='add')
        return jsonr({'ok': True, 'job': job_id})

    def api_microsensor_remove(self, req):
        nid = (req.form.get('id') or '').strip().lower()
        v = self.ms_configured().get(nid)
        if not v:
            return jsonr({'ok': False, 'error': 'not added'}, 404)
        self.ms_job(nid, 'POST', '/api/cmd', ms.form({'c': 'unpair'}), token=v.get('token'), label='unpair')  # best effort
        text = self.read_text(self.driver_config) or ''
        new = ct.remove_section(text, v['section'])
        ct.write_file(self.driver_config, new)
        if any(True for _ in self.ms_configured()):
            self.restart_service(self.MS_SERVICE)
        else:
            self.set_service(self.MS_SERVICE, 'disable')
        try:
            os.remove(ms.state_path(self.state_dir, nid))
        except OSError:
            pass
        self._notify_record('Micro sensor removed: %s' % (v.get('custom_name') or nid))
        return jsonr({'ok': True, 'message': 'Removed. The sensor announces itself again as new.'})

    MS_COMMANDS = ('calibrate', 'frc', 'led', 'reboot', 'factory-reset', 'github-check')

    def api_microsensor_cmd(self, req):
        f = req.form
        nid = (f.get('id') or '').strip().lower()
        v = self.ms_configured().get(nid)
        if not v:
            return jsonr({'ok': False, 'error': 'not added'}, 404)
        what = f.get('what', 'cmd')
        if what == 'config_get':
            return jsonr({'ok': True, 'job': self.ms_job(nid, 'GET', '/api/config', token=v.get('token'), label='config')})
        if what == 'config_set':
            values = dict((k, val) for k, val in f.items() if k not in ('id', 'what'))
            if not values:
                return jsonr({'ok': False, 'error': 'nothing to save'}, 400)
            return jsonr({'ok': True, 'job': self.ms_job(nid, 'POST', '/api/config', ms.form(values), token=v.get('token'),
                                                         label='settings')})
        if what == 'local':                              # our own settings for the node, in config.ini
            values = {}
            if f.get('co2_notify') in ('off', 'warning', 'alarm'):
                values['co2_notify'] = f['co2_notify']
            if f.get('intrusion_alarm') in ('yes', 'no'):
                values['intrusion_alarm'] = f['intrusion_alarm']
            name = (f.get('custom_name') or '').strip()
            if name:
                if len(name) > 32 or any(c in name for c in '"\\%\n\r'):
                    return jsonr({'ok': False, 'error': 'name: up to 32 characters, no quotes, backslashes or %'}, 400)
                values['custom_name'] = name
            if not values:
                return jsonr({'ok': False, 'error': 'nothing to save'}, 400)
            new = ct.set_values(self.read_text(self.driver_config) or '', v['section'], values)
            problem = ct.check_syntax(new)
            if problem:
                return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 400)
            ct.write_file(self.driver_config, new)
            self.restart_service(self.MS_SERVICE)
            return jsonr({'ok': True, 'message': 'Saved.'})
        c = (f.get('c') or '').strip()
        if c.split(' ')[0] not in self.MS_COMMANDS:
            return jsonr({'ok': False, 'error': 'unknown command'}, 400)
        return jsonr({'ok': True, 'job': self.ms_job(nid, 'POST', '/api/cmd', ms.form({'c': c}), token=v.get('token'), label=c)})

    def api_microsensor_job(self, req):
        job = self.ms_jobs.get(req.query.get('job', ''))
        if job is None:
            return jsonr({'ok': False, 'error': 'unknown job'}, 404)
        return jsonr({'ok': True, 'done': job['done'], 'success': job['ok'], 'text': job['text']})

    MS_CO2_ALERT_S = 3600

    def api_microsensor_event(self, req, ip):
        """POST /api/microsensor from a node (or microsensor.py): id, token, event = intrusion | clear | co2, value.
        The node's own key instead of the PIN; wrong keys count like wrong passwords."""
        f = dict(req.query or {})
        f.update(req.form or {})
        if self.throttled(ip):
            return jsonr({'ok': False, 'error': 'too many wrong tries, wait 5 minutes'}, 429)
        nid = str(f.get('id') or '').lower()
        v = self.ms_configured().get(nid) if ms.ID_RE.match(nid) else None
        want = (v or {}).get('token') or ''
        given = str(f.get('token') or '')
        ok = bool(want) and len(given) == len(want)
        for a, b in zip(given.ljust(len(want)), want):
            ok = ok and a == b
        if not ok:
            self.note_failure(ip, 'microsensor:' + given[:64])
            return jsonr({'ok': False, 'error': 'unknown sensor or wrong key'}, 403)
        event = str(f.get('event') or '')
        name = v.get('custom_name') or nid
        if event == 'intrusion' and v.get('type') == 'presence':
            if self.security.trigger('presence'):
                log.warning('micro sensor %s (%s): intrusion', nid, name)
                self.alarm_started()
        elif event == 'co2' and v.get('type') == 'air':
            level = str(f.get('value') or '')
            if level == 'bad' and (v.get('co2_notify') or 'warning') != 'off':
                last = self._ms_co2_alert.get(nid, 0)
                if time.time() - last > self.MS_CO2_ALERT_S:
                    self._ms_co2_alert[nid] = time.time()
                    self.starlink.alert('co2-' + nid, '\U0001FA9F CO\u2082 high in the van (%s: %s ppm): open a window.'
                                        % (name, f.get('co2') or '?'), cooldown=0)
            self._notify_record('%s: CO\u2082 %s' % (name, {'good': 'fresh again', 'warn': 'getting stuffy',
                                                              'bad': 'HIGH, open a window'}.get(level, level)))
        elif event not in ('clear', 'co2', 'intrusion'):
            return jsonr({'ok': False, 'error': 'unknown event'}, 400)
        return jsonr({'ok': True})

    def ms_sync_arm(self):
        """The van alarm's arm state to the presence nodes: the file the driver sends with every poll, and at once."""
        armed = bool(self.security.armed())
        gps = self.notifier.last.get('gps') or {}
        ms.write_json(os.path.join(self.state_dir, ms.ARM_FILE), {'armed': armed, 'time': time.time(), 'alt': gps.get('alt')})
        if armed == self._ms_armed:
            return
        self._ms_armed = armed
        for nid, v in self.ms_configured().items():
            if v.get('type') == 'presence':
                self.ms_job(nid, 'POST', '/api/cmd', ms.form({'c': 'arm' if armed else 'disarm'}), token=v.get('token'),
                            label='arm')

    # ---- firmware: the Pi downloads microsensor.bin from GitHub, offers it at /fw/<key>.bin, sends "fwget"
    def api_microsensor_fw(self, req):
        info = self.ms_fw_info or {}
        stale = time.time() - info.get('checked', 0) > 6 * 3600
        if (req.query.get('refresh') == '1' or stale) and not info.get('checking'):
            self.ms_fw_info = info = dict(info, checking=True)

            def got(rc, out):
                raw = out.decode('utf-8', 'replace')
                text = raw.strip() if rc == 0 else ''
                good = bool(re.match(r'^\d+(\.\d+)+$', text))
                self.ms_fw_info = {'checked': time.time(), 'checking': False, 'latest': text if good else info.get('latest'),
                                   'error': None if good else self.fetch_error(rc, raw)}
            starlink_hub.run_async(self.fetch_argv(ms.FW_VERSION_URL), got, timeout=25, with_errors=True)
        info = self.ms_fw_info or {}
        return jsonr({'ok': True, 'latest': info.get('latest'), 'error': info.get('error'),
                      'checking': bool(info.get('checking')), 'job': self.ms_fw_view()})

    def ms_fw_view(self):
        j = self.ms_fw
        if not j:
            return None
        running = j['state'] in ('downloading', 'offered') and time.time() - j['started'] < 600
        return {'state': j['state'], 'running': running, 'log': j['log'][-14:], 'targets': j['targets']}

    def api_microsensor_update(self, req):
        nid = (req.form.get('id') or 'all').strip().lower()
        conf = self.ms_configured()
        targets = sorted(conf) if nid == 'all' else [nid] if nid in conf else []
        if not targets:
            return jsonr({'ok': False, 'error': 'no sensor to update'}, 400)
        if self.ms_fw and self.ms_fw['state'] in ('downloading', 'offered') and time.time() - self.ms_fw['started'] < 600:
            return jsonr({'ok': False, 'error': 'an update is already running'}, 409)
        why = self.update_blocked('ms')
        if why:
            return jsonr({'ok': False, 'error': why}, 409)
        ip = self.own_ip()
        if not ip:
            return jsonr({'ok': False, 'error': 'the Pi has no network address the sensors could download from'}, 409)
        job = self.ms_fw = {'state': 'downloading', 'log': [], 'started': time.time(), 'targets': targets,
                            'token': os.urandom(8).hex(), 'data': None}
        say = lambda t: job['log'].append('%s  %s' % (time.strftime('%H:%M:%S'), t))
        say('Downloading microsensor.bin from GitHub ...')
        path = '/tmp/venusosmods-microsensor-fw.bin'
        script = 'curl -fsSL -m 120 -o "$2" "$1" 2>&1 && exit 0; wget -q -T 120 -O "$2" "$1" 2>&1 && exit 0; exit 1'

        def downloaded(rc, out):
            try:
                with open(path, 'rb') as fh:
                    data = fh.read()
            except OSError:
                data = b''
            problem = self.fetch_error(rc, out.decode('utf-8', 'replace')) if rc != 0 else ms.check_image(data)
            if problem:
                job['state'] = 'failed'
                say('Download failed: %s' % problem)
                return
            job['data'], job['state'], job['offered'] = data, 'offered', time.time()
            url = 'http://%s:%d/fw/%s.bin' % (ip, self.http_port, job['token'])
            say('Got %d kB. Asking %d sensor(s) to download it ...' % (len(data) // 1024, len(targets)))
            job['url'], job['follow'] = url, {}
            for t in targets:
                self._ms_fw_send(job, t, conf[t], 1)
        starlink_hub.run_async(['sh', '-c', script, 'fetch', ms.FW_IMAGE_URL, path], downloaded, timeout=150, with_errors=True)
        return jsonr({'ok': True, 'message': 'Update started for %d sensor(s).' % len(targets)})

    MS_FW_SEND_TRIES = 3
    MS_FW_POLL_S = 3

    def _ms_fw_name(self, t, v):
        return v.get('custom_name') or t

    def _ms_fw_send(self, job, t, v, attempt):
        """Ask one sensor to download the file; a timeout (weak Wi-Fi, a busy sensor) is asked again."""
        name = self._ms_fw_name(t, v)
        say = lambda text: job['log'].append('%s  %s: %s' % (time.strftime('%H:%M:%S'), name, text))
        job['offered'] = time.time()                   # the file stays offered while sensors still need it

        def answered(j):
            if self.ms_fw is not job:
                return
            if j['ok']:
                say('downloading ...')
                st = (ms.read_json(ms.state_path(self.state_dir, t), {}) or {}).get('status') or {}
                tr = job['follow'].get(t)
                if tr is None:
                    tr = job['follow'][t] = ms.update_track(st.get('fw'), time.time())
                GLib.timeout_add_seconds(self.MS_FW_POLL_S, self._ms_fw_poll, job, t, v)
            elif attempt < self.MS_FW_SEND_TRIES and not j.get('code'):
                say('no answer (%s), asking again' % j['text'])
                GLib.timeout_add_seconds(3, lambda: (self._ms_fw_send(job, t, v, attempt + 1), False)[1])
            else:
                say('did not take it: ' + j['text'])
                job['follow'].setdefault(t, {})['result'] = 'failed'
                self._ms_fw_finish(job)
        self.ms_job(t, 'POST', '/api/cmd', ms.form({'c': 'fwget ' + job['url']}), token=v.get('token'), then=answered,
                    label='update')

    def _ms_fw_poll(self, job, t, v):
        """Follow one sensor until it runs the new firmware (or gives up)."""
        if self.ms_fw is not job:
            return False
        addr = self.ms_address(t)
        name = self._ms_fw_name(t, v)
        tr = job['follow'][t]

        def answer(rc, out):
            if self.ms_fw is not job:
                return
            code, text = ms.parse_answer(rc, out)
            try:
                status = json.loads(text) if code == 200 else None
            except ValueError:
                status = None
            lines, outcome = ms.update_step(tr, code if status is not None else 0, status, time.time())
            for line in lines:
                job['log'].append('%s  %s: %s' % (time.strftime('%H:%M:%S'), name, line))
            if outcome == 'retry':
                GLib.timeout_add_seconds(3, lambda: (self._ms_fw_send(job, t, v, 1), False)[1])
            elif outcome in ('done', 'failed'):
                tr['result'] = outcome
                self._ms_fw_finish(job)
            else:
                GLib.timeout_add_seconds(self.MS_FW_POLL_S, self._ms_fw_poll, job, t, v)
        if not addr:
            answer(None, b'')
            return False
        starlink_hub.run_async(ms.request_argv('http://%s/api/status' % addr, token=v.get('token'), timeout=4), answer, timeout=6)
        return False

    def _ms_fw_finish(self, job):
        res = [(job['follow'].get(t) or {}).get('result') for t in job['targets']]
        if all(res):
            job['state'] = 'done' if all(r == 'done' for r in res) else 'failed'
            job['data'] = None                     # the file is no longer offered
            job['log'].append('%s  %s' % (time.strftime('%H:%M:%S'), 'All done.' if job['state'] == 'done' else 'Finished, not all sensors were updated.'))

    def ms_updating(self, nid):
        """True while this sensor is being updated (its card then says so instead of showing timeouts)."""
        j = self.ms_fw
        return bool(j and j['state'] in ('downloading', 'offered') and nid in j['targets']
                    and not (j.get('follow', {}).get(nid) or {}).get('result') and time.time() - j['started'] < 600)

    def serve_microsensor_fw(self, path):
        j = self.ms_fw
        if not (j and j.get('data') and path == '/fw/%s.bin' % j['token'] and time.time() - j.get('offered', 0) < 600):
            return None
        return Response(200, j['data'], 'application/octet-stream')

    def api_state(self, req):
        ours, batteries = self.devices()
        sb = self.serialbattery_path()
        return jsonr({
            'time': int(time.time()), 'host': socket.gethostname(), 'venus': self.venus_version(),
            'version': VERSION, 'password_set': bool(self.password) or not self.login, 'pin_login': bool(self.pin),
            'login': self.login, 'authed': self.authed(req),
            'services': self.service_states(), 'devices': ours, 'batteries': batteries,
            'serialbattery': bool(sb), 'starlink': self.starlink.summary(),
            'sender_update': self.sender_update_running(),
            'bluetooth': self.bluetooth_state(),
            'power': self.pi_power(),
            'microsensors_new': self.ms_new(),
            'device_list': self.device_list(),
            'dashboard_style': self.dashboard_style(), 'truma_want': self.truma_want(), 'truma_ui': truma_job.UI,
            'addresses': self.pi_addresses() if self.authed(req) else None,
            'backup': self.backup_report(),
        })

    _addresses = (0, None)

    def pi_addresses(self):
        """Where the page can be reached: the van network and Tailscale (parse_addresses), read every 60 s."""
        if time.time() - self._addresses[0] > 60:
            out = ''
            try:
                out = subprocess.run(['ip', '-o', '-4', 'addr', 'show'], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, timeout=3).stdout.decode(errors='replace')
            except (OSError, subprocess.SubprocessError):
                pass
            self._addresses = (time.time(), parse_addresses(out, self.http_port, self.own_ip(), self.tailscale_host))
        return self._addresses[1]

    def device_list(self):
        try:
            nodes = [dict(n, online=n['age'] is not None and n['age'] < 30) for n in self.ms_nodes_brief()]
            return device_list(self.dashboard_services(), nodes,
                               None if not self.phone else time.time() - self.phone['time'])
        except Exception:                                   # noqa: BLE001 - the list is a nicety
            log.debug('device list', exc_info=True)
            return []

    def ms_nodes_brief(self):
        """[{'id', 'name', 'age', 'fw'}] of the configured micro sensors, from their state files."""
        out = []
        for nid, v in sorted(self.ms_configured().items()):
            st = ms.read_json(ms.state_path(self.state_dir, nid), {}) or {}
            net = (st.get('status') or {}).get('net') or {}
            out.append({'id': nid, 'name': v.get('custom_name') or nid, 'fw': (st.get('status') or {}).get('fw'),
                        'rssi': net.get('rssi') if net.get('up', True) else None,
                        'age': int(time.time() - st['ok_time']) if st.get('ok_time') else None})
        return out

    # ------------------------------------------------------ driver config

    def read_text(self, path):
        try:
            with open(path) as f:
                return f.read()
        except OSError:
            return ''

    def api_driver_config(self, req):
        text = self.read_text(self.driver_config)
        sections = ct.read_driver_config(text)
        for s in sections:                       # never send secrets to the browser
            for f in s['fields']:
                if f['type'] == 'secret':
                    s['values'][f['key']] = ''
                    s.setdefault('secret_set', {})[f['key']] = bool(
                        ct.parse_ini(text).get(s['section'], {}).get(f['key']))
        have = set(x['kind'] for x in sections)
        optional = [{'section': k, 'kind': k, 'title': ct.SCHEMA[k]['title'], 'values': {}, 'fields': ct.SCHEMA[k]['fields'],
                     'presets': [], 'secret_set': {}} for k in self.OPTIONAL_SECTIONS if k not in have]
        return jsonr({'ok': True, 'path': self.driver_config, 'exists': bool(text), 'sections': sections,
                      'optional': optional, 'services': self.init_services()})

    OPTIONAL_SECTIONS = ('starlink', 'telegram', 'backup_wifi')           # work without a section; saving one creates it

    def restart_service(self, name):
        self._states = None
        link = self.link(name)
        if not os.path.lexists(link):
            return False
        before = self._service_states()
        pid = next((x.get('pid') for x in before if x['name'] == name), None)
        subprocess.run(['svc', '-t', link], timeout=5)
        if pid:
            # a busy driver may ignore the stop signal: if the same process still runs 10 s later, kill it
            def check():
                self._states = None
                now = next((x for x in self._service_states() if x['name'] == name), {})
                if now.get('pid') == pid:
                    log.warning('%s did not restart within 10 s: killing pid %s', name, pid)
                    try:
                        os.kill(int(pid), 9)
                    except (OSError, ValueError):
                        pass
                return False
            GLib.timeout_add_seconds(10, check)
        return True

    def api_driver_config_save(self, req):
        form = req.form
        text = self.read_text(self.driver_config)
        parsed = ct.parse_ini(text)
        section = next((s for s in parsed if s.lower() == form.get('section', '').lower()), None)
        if section is None and form.get('section') in self.OPTIONAL_SECTIONS:
            section = form['section']
            parsed[section] = {}
        if section is None:
            return jsonr({'ok': False, 'error': 'unknown section'}, 400)
        kind = ct.kind_of(section, parsed[section])
        if kind is None:
            return jsonr({'ok': False, 'error': 'not a driver section'}, 400)
        secrets = set(f['key'] for f in ct.SCHEMA[kind]['fields'] if f['type'] == 'secret')
        values = dict((k[2:], v) for k, v in form.items() if k.startswith('f.'))
        for key in secrets:
            if values.get(key, '') == '':
                values.pop(key, None)             # blank secret = unchanged
        clean, errors = ct.validate_section(kind, values)
        if errors:
            return jsonr({'ok': False, 'errors': errors, 'error': 'Please correct the marked fields'}, 400)
        changes = dict((k, v if v != '' else None) for k, v in clean.items())
        old_pin = parsed[section].get('pin', '')
        if kind == 'web' and 'pin' in changes and old_pin and changes['pin'] != old_pin:
            changes['pin_old'] = old_pin             # the drivers move the I/O extension over to the new PIN with it
        new = ct.set_values(text, section, changes)
        problem = ct.check_syntax(new)
        if problem:
            return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 400)
        ct.write_file(self.driver_config, new)
        # read it back: what the page says it saved is what is in the file now
        written = ct.parse_ini(self.read_text(self.driver_config)).get(section, {})
        saved = dict((k, '(hidden)' if k in secrets else written.get(k.lower())) for k in clean)
        missing = [k for k, v in clean.items() if v != '' and written.get(k.lower()) is None]
        if missing:
            return jsonr({'ok': False, 'error': 'the file does not contain %s after saving: not saved' % ', '.join(missing)}, 500)
        result = {'ok': True, 'message': 'Saved', 'restarted': False, 'saved': saved}
        if kind == 'security':
            self.reload_security()
        if kind in ('web', 'starlink', 'telegram'):
            # these are read once at start-up, so a save is only real after the page restarts
            GLib.timeout_add(800, self._restart_self)
            result.update(restarted=True, page_restart=True, message='Saved. This page restarts in a moment.')
        elif form.get('restart') == '1':
            if self.restart_service(section):
                result.update(restarted=True, message='Saved and restarted')
            else:
                result['message'] = 'Saved (the service is not enabled, nothing to restart)'
        return jsonr(result)

    def api_pin_setup(self, req):
        """The first PIN, chosen on the page: only while no PIN and no password is set (the first person on the van
        network sets it, like a new router). Turns the login on. Later changes go through the settings (PIN needed)."""
        if req.headers.get(CSRF_HEADER) != CSRF_VALUE:
            return jsonr({'ok': False, 'error': 'missing request header'}, 403)
        if self.password:
            return jsonr({'ok': False, 'error': 'a PIN is already set: change it in the settings'}, 409)
        pin = (req.form.get('pin') or '').strip()
        if not (pin.isdigit() and len(pin) == 6):
            return jsonr({'ok': False, 'error': 'the PIN needs 6 digits'}, 400)
        text = self.read_text(self.driver_config)
        new = ct.set_values(text, 'web', {'pin': pin, 'login': 'yes'})
        problem = ct.check_syntax(new)
        if problem:
            return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 400)
        ct.write_file(self.driver_config, new)
        if ct.parse_ini(self.read_text(self.driver_config)).get('web', {}).get('pin') != pin:
            return jsonr({'ok': False, 'error': 'the PIN is not in config.ini after saving: not saved'}, 500)
        self.pin = self.password = pin           # at once: no restart needed; the drivers read the file themselves
        self.login = True
        log.info('first PIN set on the page')
        return jsonr({'ok': True, 'message': 'PIN set'})

    def _restart_self(self):
        self.restart_service('web_ui')
        return False

    # -------------------------------------------------- dbus-serialbattery

    def serialbattery_path(self):
        if self.serialbattery_dir:
            return self.serialbattery_dir if os.path.isfile(
                os.path.join(self.serialbattery_dir, 'config.default.ini')) else None
        return ct.find_serialbattery()

    def api_serialbattery(self, req):
        path = self.serialbattery_path()
        if not path:
            return jsonr({'ok': True, 'installed': False})
        default = self.read_text(os.path.join(path, 'config.default.ini'))
        user = self.read_text(os.path.join(path, 'config.ini'))
        view = ct.serialbattery_view(default, user)
        for g in view['groups']:
            for e in g['entries']:
                if e.get('secret'):               # keep passwords out of the page
                    e['has_value'] = bool(e.get('value'))
                    e['value'] = None if not e.get('value') else ''
        return jsonr({'ok': True, 'installed': True, 'dir': path, 'view': view})

    def api_serialbattery_save(self, req):
        path = self.serialbattery_path()
        if not path:
            return jsonr({'ok': False, 'error': 'dbus-serialbattery is not installed'}, 400)
        default = self.read_text(os.path.join(path, 'config.default.ini'))
        user_path = os.path.join(path, 'config.ini')
        user = self.read_text(user_path)
        changes = {}
        for k, v in req.form.items():
            if k.startswith('s.'):
                changes[k[2:]] = v
            elif k.startswith('r.') and v == '1':
                changes[k[2:]] = None
        entries = dict((e['key'], e) for g in ct.parse_default_ini(default) for e in g['entries'])
        for key in list(changes):                 # blank password field = unchanged
            if entries.get(key, {}).get('secret') and changes[key] == '':
                del changes[key]
        if not changes:
            return jsonr({'ok': True, 'message': 'Nothing to change', 'changed': []})
        new, errors = ct.apply_serialbattery(default, user, changes)
        if errors:
            return jsonr({'ok': False, 'errors': errors, 'error': 'Please correct the marked settings'}, 400)
        problem = ct.check_syntax(new)
        if problem:
            return jsonr({'ok': False, 'error': 'file would be invalid: ' + problem}, 400)
        ct.write_file(user_path, new)
        reboot = [k for k in changes if k in ct.REBOOT_KEYS]
        result = {'ok': True, 'message': 'Saved', 'changed': sorted(changes), 'reboot_needed': bool(reboot),
                  'restarted': False}
        if req.form.get('restart') == '1' and not reboot:
            result['restarted'] = self.run_restart_script(path)
            result['message'] = 'Saved and restarted' if result['restarted'] else \
                'Saved (restart.sh not found: restart the driver or reboot)'
        elif reboot:
            result['message'] = 'Saved. Bluetooth/CAN settings need a reboot of the Pi.'
        return jsonr(result)

    def run_restart_script(self, path):
        script = os.path.join(path, 'restart.sh')
        if not os.path.isfile(script):
            return False
        subprocess.Popen(['sh', script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True

    # ----------------------------------------------------------- raw files

    def raw_path(self, which):
        if which == 'driver':
            return self.driver_config
        if which == 'serialbattery':
            path = self.serialbattery_path()
            return os.path.join(path, 'config.ini') if path else None
        return None

    def api_raw(self, req):
        which = req.query.get('file', '')
        path = self.raw_path(which)
        if not path:
            return jsonr({'ok': False, 'error': 'unknown file'}, 400)
        return jsonr({'ok': True, 'path': path, 'text': self.read_text(path)})

    def api_raw_save(self, req):
        which = req.form.get('file', '')
        path = self.raw_path(which)
        if not path:
            return jsonr({'ok': False, 'error': 'unknown file'}, 400)
        text = req.form.get('text', '').replace('\r\n', '\n')
        if text and not text.endswith('\n'):
            text += '\n'
        problem = ct.check_syntax(text)
        errors = {}
        if not problem and which == 'driver':
            for section, values in ct.parse_ini(text).items():
                kind = ct.kind_of(section, values)
                if kind:
                    _, errs = ct.validate_section(kind, values)
                    errors.update(('%s.%s' % (section, k), v) for k, v in errs.items())
        elif not problem and which == 'serialbattery':
            default = self.read_text(os.path.join(self.serialbattery_path(), 'config.default.ini'))
            entries = dict((e['key'].lower(), e) for g in ct.parse_default_ini(default) for e in g['entries'])
            for key, value in ct.parse_ini(text).get('DEFAULT', {}).items():
                if key in entries:
                    _, err = ct.normalize_value(entries[key], value)
                    if err:
                        errors[key] = '%s %s' % (entries[key]['label'], err)
        if problem or errors:
            return jsonr({'ok': False, 'error': problem or 'Some values are not valid',
                          'errors': errors}, 400)
        ct.write_file(path, text)
        return jsonr({'ok': True, 'message': 'Saved'})

    # --------------------------------------------------------------- logs

    def log_file(self, name):
        if name == 'dbus-serialbattery':
            found = sorted(glob.glob(os.path.join(self.log_dir, 'dbus-serialbattery*', 'current')))
            return found[0] if found else None
        if name in self.init_services():
            return os.path.join(self.log_dir, name, 'current')
        return None

    def settings_set(self, path, value):
        self.bus.call_blocking('com.victronenergy.settings', path, BUS_ITEM, 'SetValue', 'v',
                               [dbus.String(value, variant_level=1)], timeout=5)

    def api_pair_reset(self, req):
        section = req.form.get('section', '')
        parsed = ct.parse_ini(self.read_text(self.driver_config))
        match = next((s for s in parsed if s.lower() == section.lower()), None)
        if match is None or ct.kind_of(match, parsed[match]) != 'mopeka':
            return jsonr({'ok': False, 'error': 'not a gas sensor section'}, 400)
        uid = parsed[match].get('service', match)
        try:
            self.settings_set('/Settings/Devices/%s/Mac' % uid, '')
        except dbus.exceptions.DBusException as e:
            return jsonr({'ok': False, 'error': 'could not clear the pairing: %s' % e}, 500)
        self.restart_service(match)
        return jsonr({'ok': True, 'message': 'Pairing cleared: press the sync button on the new sensor'})



# ------------------------------------------------------- HTTP on GLib

AGE_FIELD = re.compile(r'"ago":\s*-?[0-9.]+,?\s*')


def push_value(path, value):
    """What counts as a change for open pages: the heater's JSON without its "ago" counter (seconds since the last
    LIN frame), which changes on every read and would wake every page every 2 s."""
    if path == '/Hydro/Truma' and isinstance(value, str):
        return AGE_FIELD.sub('', value)
    return value


class Stream(Response):
    """Answer of /api/events: the connection stays open and gets a line whenever something changes."""

    def __init__(self):
        super(Stream, self).__init__(200, b'', 'text/event-stream')


class Client(object):
    """One HTTP connection: read the request, answer, close."""

    def __init__(self, conn, peer, app):
        self.conn, self.peer, self.app = conn, peer, app
        conn.setblocking(False)
        self.buf = b''
        self.out = b''
        self.closed = False
        self.in_id = GLib.io_add_watch(conn.fileno(), GLib.PRIORITY_DEFAULT,
                                       GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.on_read)
        self.out_id = None
        self.stream = False
        self.timeout_id = GLib.timeout_add_seconds(20, self.on_timeout)

    def on_timeout(self):
        self.timeout_id = None          # returning False ends this source
        self.close()
        return False

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.app.streams.discard(self)
        for attr in ('in_id', 'out_id', 'timeout_id'):
            source = getattr(self, attr)
            if source is not None:
                GLib.source_remove(source)
                setattr(self, attr, None)
        try:
            self.conn.close()
        except OSError:
            pass

    def on_read(self, fd, condition):
        if self.closed:
            return False
        try:
            data = self.conn.recv(65536)
        except (BlockingIOError, InterruptedError):
            return True
        except OSError:
            self.in_id = None
            self.close()
            return False
        if not data:
            self.in_id = None
            self.close()
            return False
        self.buf += data
        request = self.parse()
        if request is None:
            return True                           # need more data
        self.in_id = None                         # this watch ends by returning False
        if isinstance(request, Response):
            self.respond(request)
            return False
        t0 = time.time()
        answer = self.app.handle(request)
        if isinstance(answer, Stream):
            self.start_stream()
            return False
        if isinstance(answer, Later):
            def done(resp, request=request):
                if not self.closed:
                    self.respond(maybe_gzip(request, resp))
            answer.start(done)
            return False
        answer = maybe_gzip(request, answer)
        ms = (time.time() - t0) * 1000
        if ms > 300:                               # the server answers one at a time: a slow one holds up all pages
            log.warning('slow request: %s %s took %d ms', request.method, request.path, ms)
        self.respond(answer)
        return False

    # ---- /api/events: one open connection per page, told about changes (no 20 s limit; a ping every 15 s)
    STREAM_MAX_OUT = 65536             # a page that stopped reading: dropped instead of piling up

    def start_stream(self):
        self.stream = True
        self.stream_at = time.monotonic()
        if self.timeout_id is not None:
            GLib.source_remove(self.timeout_id)
            self.timeout_id = None
        self.app.streams.add(self)
        self.in_id = GLib.io_add_watch(self.conn.fileno(), GLib.PRIORITY_DEFAULT,
                                       GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self.on_stream_read)
        self.push('HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-store\r\n'
                  'X-Accel-Buffering: no\r\nConnection: close\r\n\r\nretry: 3000\n\n')

    def on_stream_read(self, fd, condition):
        try:
            data = self.conn.recv(4096)
        except (BlockingIOError, InterruptedError):
            return True
        except OSError:
            data = b''
        if data:
            return True                       # nothing is expected from the page: ignored
        self.in_id = None
        self.close()
        return False

    def push(self, text):
        if self.closed:
            return
        self.out += text.encode('utf-8') if isinstance(text, str) else text
        if len(self.out) > self.STREAM_MAX_OUT:
            self.close()
            return
        if self.out_id is None:
            self.out_id = GLib.io_add_watch(self.conn.fileno(), GLib.PRIORITY_DEFAULT,
                                            GLib.IO_OUT | GLib.IO_ERR | GLib.IO_HUP, self.on_writable)

    def parse(self):
        end = self.buf.find(b'\r\n\r\n')
        if end < 0:
            if len(self.buf) > 16384:
                return Response(413, b'', 'text/plain')
            return None
        head = self.buf[:end].decode('latin-1').split('\r\n')
        try:
            method, target, _ = head[0].split(' ', 2)
        except ValueError:
            return Response(400, b'bad request', 'text/plain')
        headers = {}
        for line in head[1:]:
            k, _, v = line.partition(':')
            headers[k.strip().lower()] = v.strip()
        try:
            length = int(headers.get('content-length', '0') or 0)
        except ValueError:
            return Response(400, b'bad request', 'text/plain')
        if length > MAX_BODY:
            return Response(413, b'', 'text/plain')
        body = self.buf[end + 4:]
        if len(body) < length:
            return None
        path, _, qs = target.partition('?')
        return Request(method.upper(), path, parse_form(qs), headers, body[:length], self.peer)

    def respond(self, resp):
        self.out = build_response(resp)
        try:
            sent = self.conn.send(self.out)
            self.out = self.out[sent:]
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            self.close()
            return
        if not self.out:
            self.close()
            return
        self.out_id = GLib.io_add_watch(self.conn.fileno(), GLib.PRIORITY_DEFAULT,
                                        GLib.IO_OUT | GLib.IO_ERR | GLib.IO_HUP, self.on_writable)

    def on_writable(self, fd, condition):
        if self.closed:
            return False
        try:
            sent = self.conn.send(self.out)
            self.out = self.out[sent:]
            if sent and self.timeout_id is not None and not self.stream:     # 20 s without progress, not 20 s in all: a slow hotspot
                GLib.source_remove(self.timeout_id)      # may need longer for a page, but it keeps moving
                self.timeout_id = GLib.timeout_add_seconds(20, self.on_timeout)
        except (BlockingIOError, InterruptedError):
            return True
        except OSError:
            self.out_id = None
            self.close()
            return False
        if self.out:
            return True
        self.out_id = None
        if not self.stream:
            self.close()
        return False


class Server(object):
    def __init__(self, app, host, port):
        self.app = app
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen(8)
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]
        GLib.io_add_watch(self.sock.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, self.on_accept)

    def on_accept(self, fd, condition):
        try:
            conn, peer = self.sock.accept()
        except (BlockingIOError, InterruptedError):
            return True
        except OSError as e:
            if e.errno in (23, 24):                  # ENFILE, EMFILE
                log.warning('too many open files')
            return True
        Client(conn, peer, self.app)
        return True


def is_tailscale_ip(ip):
    """An address in Tailscale's range (100.64.0.0/10)."""
    try:
        a, b = [int(x) for x in ip.split('.')[:2]]
    except ValueError:
        return False
    return a == 100 and 64 <= b <= 127


def parse_addresses(ip_output, port, prefer=None, tailscale_host=''):
    """`ip -o -4 addr show` -> the page's addresses: {'local': url or None, 'tailscale': url or None}.
    local: the van network (prefer: the address with the route out, else the first private one); tailscale: the
    tailscale0 interface or any 100.64/10 address, or [web] tailscale_host (a MagicDNS name) when set."""
    local, ts = [], []
    for line in (ip_output or '').splitlines():
        m = re.search(r'^\d+:\s+(\S+)\s+inet (\d+\.\d+\.\d+\.\d+)/', line.strip())
        if not m or m.group(2).startswith('127.'):
            continue
        dev, ip = m.groups()
        (ts if dev.startswith('tailscale') or is_tailscale_ip(ip) else local).append(ip)
    if prefer in local:
        local.remove(prefer)
        local.insert(0, prefer)
    url = lambda host: 'http://%s:%d' % (host, port)
    host = (tailscale_host or '').strip()
    return {'local': url(local[0]) if local else None,
            'tailscale': url(host) if host else (url(ts[0]) if ts else None)}


def login_options(get):
    """The login of the page from [web]: the PIN (2.8.0+), the password of older installs, and whether a login is
    needed at all (login = no: off). Off by default (on in 2.33.0 - 2.34.0 only); with login = yes and no PIN the page asks
    for one the first time (/api/pin_setup). get(key, default) reads [web]."""
    return {'pin': (get('pin') or '').strip(), 'password': get('password') or '',
            'login': (get('login', 'no') or 'no').strip().lower() in ct.TRUE}


def open_firewall(port, proto='tcp'):
    """Allow the port from local-network addresses only (idempotent)."""
    for source in LAN_RANGES:
        rule = ['INPUT', '-p', proto, '--dport', str(port), '-s', source, '-j', 'ACCEPT']
        try:
            if subprocess.run(['iptables', '-C'] + rule, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5).returncode != 0:
                subprocess.run(['iptables', '-I'] + rule, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=5, check=True)
                log.info('firewall: opened port %d for %s', port, source)
        except (OSError, subprocess.SubprocessError) as e:
            log.warning('could not open the firewall for port %d (%s); use an SSH tunnel instead', port, e)
            return


HANG_EXIT_S = 30        # the main loop stuck this long: where it is stuck goes into the log, and the page restarts
HANG_START_S = 90       # the start (before the loop runs) may take longer on a busy Pi right after an update


def start_hang_watchdog(glib, fh=None):
    """A stuck page ("the server stopped responding" until a reboot) cures itself and says why.
    faulthandler's own watchdog (C, no Python thread) writes every stack into the log and ends the process when this
    timer has not run for HANG_EXIT_S; supervise then starts the page again. `svc -1 /service/web_ui` writes the
    stack at any moment (SIGUSR1). fh: the module, for the tests. False when this Python has no faulthandler."""
    if fh is None:
        try:
            import faulthandler as fh
        except ImportError:
            return False
    try:
        fh.register(signal.SIGUSR1, all_threads=True)
    except (AttributeError, ValueError, RuntimeError, OSError):
        pass

    def rearm():
        fh.dump_traceback_later(HANG_EXIT_S, exit=True)     # replaces the one before: only a loop that stands still fires
        return True
    fh.dump_traceback_later(HANG_START_S, exit=True)
    glib.timeout_add_seconds(2, rearm)
    return True


def main():
    started = time.time()
    ap = argparse.ArgumentParser(description='Venus OS mods settings page')
    ap.add_argument('--config', default=os.path.join(HERE, 'config.ini'))
    ap.add_argument('--section', default='web')
    ap.add_argument('--starlink-section', default='starlink')
    ap.add_argument('--telegram-section', default='telegram')
    ap.add_argument('--state-dir', default=None)
    ap.add_argument('--init-dir', default='/data/etc/init.d')
    ap.add_argument('--service-dir', default='/service')
    ap.add_argument('--log-dir', default='/var/log')
    ap.add_argument('--rc-local', default='/data/rc.local')
    ap.add_argument('--serialbattery-dir', default=None)
    ap.add_argument('--port', type=int, default=None)
    ap.add_argument('--bind', default=None)
    ap.add_argument('--no-firewall', action='store_true')
    ap.add_argument('--rawlog-dir', default=None)
    ap.add_argument('--sample-s', type=int, default=10, help='seconds between battery samples')
    ap.add_argument('--debug', action='store_true')
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO,
                        format='%(levelname)s %(name)s: %(message)s')

    parser = configparser.ConfigParser(interpolation=None)    # a % in the password is fine here
    parser.read(args.config)
    cfg = parser[args.section] if parser.has_section(args.section) else {}
    get = lambda k, d='': cfg.get(k, d) if cfg else d
    login = login_options(get)
    port = args.port or int(get('port', '8088') or 8088)
    host = args.bind or get('bind', '0.0.0.0') or '0.0.0.0'
    if not login['login']:
        log.warning('[%s] login = no: the page and the dashboard need no PIN (anyone on the van network can change '
                    'settings)', args.section)
    elif not login['pin'] and not login['password']:
        log.warning('No PIN in [%s] of %s: the page is read-only', args.section, args.config)

    starlink_cfg = dict(parser[args.starlink_section]) if parser.has_section(args.starlink_section) else {}
    telegram_cfg = dict(parser[args.telegram_section]) if parser.has_section(args.telegram_section) else {}
    security_cfg = dict(parser['security']) if parser.has_section('security') else {}
    if 'fence_m' not in security_cfg and telegram_cfg.get('fence_m'):
        security_cfg['fence_m'] = telegram_cfg['fence_m']       # the distance of the geofence before 2.16.0

    DBusGMainLoop(set_as_default=True)
    if not start_hang_watchdog(GLib):                         # also covers a start that never finishes
        log.warning('no faulthandler: a stuck page is not restarted by itself')
    import venus_service
    venus_service.use_venus_timezone(dbus.SystemBus())       # log times in the Venus OS time zone
    GLib.timeout_add_seconds(600, lambda: (venus_service.use_venus_timezone(dbus.SystemBus()), True)[1])
    app = App({'driver_config': args.config, 'init_dir': args.init_dir, 'service_dir': args.service_dir,
               'log_dir': args.log_dir, 'rc_local': args.rc_local, **login,
               'serialbattery_dir': args.serialbattery_dir, 'sample_s': max(1, args.sample_s),
               'starlink': starlink_cfg, 'telegram': telegram_cfg, 'security': security_cfg, 'rawlog_dir': args.rawlog_dir,
               'state_dir': args.state_dir, 'port': port, 'tailscale_host': get('tailscale_host', ''), 'weather': get('weather', 'yes').lower() in ct.TRUE})
    server = Server(app, host, port)
    log.info('Settings page on http://%s:%d/', host, server.port)
    if not args.no_firewall and get('open_firewall', 'yes').lower() in ct.TRUE:
        open_firewall(server.port)
        open_firewall(ms.HELLO_PORT, 'udp')                     # the micro sensors' hellos
    err = ms.Listener(app.on_microsensor_hello).start(GLib)
    app.ms_listening = err or True
    if err:
        log.warning('micro sensors can\'t be found: %s', err)

    app.sample_batteries()
    hub = app.starlink
    if hub.enabled:
        hub.poll_status()
        GLib.timeout_add_seconds(hub.interval, hub.poll_status)
        GLib.timeout_add_seconds(hub.history_interval, hub.poll_history)
        GLib.timeout_add_seconds(hub.icmp_interval, hub.poll_icmp)
        GLib.timeout_add_seconds(60, hub.maybe_speedtest)
        GLib.timeout_add_seconds(60, hub.flush)
        GLib.timeout_add_seconds(5, lambda: (hub.poll_icmp(), hub.poll_wan(), False)[2])
        GLib.timeout_add_seconds(300, hub.poll_wan)
        GLib.timeout_add_seconds(300, lambda: (hub.store.save(), True)[1])
    GLib.timeout_add_seconds(300, app.phone_watchdog)           # the dashboard phone must never run flat
    # Wi-Fi power saving off: with it on, a phone/MiFi hotspot gives 60-300 ms pings and lost packets (slow pages).
    # Connman turns it on again after a reconnect: checked every minute.
    wifi = wifi_power.PowerSaveOff(starlink_hub.run_async)
    GLib.timeout_add_seconds(10, lambda: (wifi.check(), False)[1])
    GLib.timeout_add_seconds(60, wifi.check)
    GLib.timeout_add_seconds(60, hub.flush)                     # Telegram messages that could not be sent are retried
    app.poll_dumps()
    GLib.timeout_add_seconds(5, app.poll_dumps)
    GLib.timeout_add(500, app.poll_fast)                        # just-changed devices and the tanks, without waiting
    GLib.timeout_add_seconds(15, app.push_ping)                 # keeps the pages' change streams open
    GLib.timeout_add_seconds(60, app.record_usage)              # the energy outlook and the statistics
    GLib.timeout_add_seconds(60, app.health_tick)               # what needs attention (Home, Settings, Telegram)
    GLib.timeout_add_seconds(routes_rules.RULES_TICK_S, app.rules_tick)    # the "when ... then" rules
    app.update_all_resume()                                             # "Update all" goes on after the mods' own restart
    GLib.timeout_add_seconds(backup_wifi.TICK_S, app.backup_tick)       # the phone hotspot while the van Wi-Fi is gone
    GLib.timeout_add_seconds(5, lambda: (app.backup_tick(), False)[1])
    GLib.timeout_add_seconds(15, app.notify_check)
    app.security_sync()
    GLib.timeout_add_seconds(app.SECURITY_TICK_S, app.security_tick)
    GLib.timeout_add_seconds(app.PHONE_SCAN_S, app.security_scan)
    GLib.timeout_add_seconds(3, lambda: (app.security_scan(), False)[1])
    GLib.timeout_add_seconds(30, app.poll_weather)
    GLib.timeout_add_seconds(app.recorder.interval, app.sample_batteries)
    GLib.timeout_add_seconds(5, app.publish_starlink)
    GLib.timeout_add_seconds(600, app.record_mopeka)
    GLib.timeout_add_seconds(600, app.record_tanks)
    GLib.timeout_add_seconds(CLIMATE_STEP_S, app.record_climate)
    GLib.timeout_add_seconds(routes_truma.TICK_S, app.truma_sched_tick)
    GLib.timeout_add_seconds(30, lambda: (app.record_mopeka(), False)[1])
    loop = GLib.MainLoop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, loop.quit)
    # first loop turn: in the log how long the start took (a slow or stuck start after an update shows here)
    GLib.idle_add(lambda: log.info('Page answering on port %d (start took %.1f s)', server.port, time.time() - started) and False)
    loop.run()
    log.info('Stopping (signal): saving')
    hub.store.save(force=True)                    # the books survive a restart of the page
    app.save_usage()
    log.info('Stopped')


if __name__ == '__main__':
    main()
