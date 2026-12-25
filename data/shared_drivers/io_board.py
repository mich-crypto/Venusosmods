#!/usr/bin/env python3
"""
Venus OS driver for the I/O board's own devices (hardware/io-board, firmware 5.0).

The board also carries the fresh / grey water tanks, the water temperature and the Truma heater:
those stay with esp32_hydro_tank.py and truma_heater.py (unchanged, firmware 5.0 is
protocol-compatible). This driver publishes the rest:

  com.victronenergy.switch.io_board          switch pane: 12 V system (EBL), Output 1, Output 2, USB socket
      /SwitchableOutput/<ebl|out1|out2|usb>/State   -> board command "ebl on", "out 1 off", "usb on", ...
      /IoBoard/Out1Load, Out2Load (1 = current flows through the output, over about 30 mA: the board has no amp meter)
      /IoBoard/BatteryVoltage, BatteryLow, Mains (the EBL's 230 V signal, no service of its own: the MultiPlus tells Venus OS),  Pitch, Roll, Moving, RaiseMm, UsbCharger, Firmware, LastResult
  com.victronenergy.digitalinput.io_board_in1..3    inputs 1-3: alarm, warning or status (config)
  com.victronenergy.digitalinput.io_board_move      movement alarm (optional)
  com.victronenergy.digitalinput.io_board_dew       condensation warning (optional)
  com.victronenergy.temperature.io_board_climate    room temperature, /Humidity, /DewPoint

Connection (Wi-Fi network only; the Bluetooth link was dropped in 2.37):
  GET /api/io?pi=1 every `interval` s, commands as POST /api/cmd?pi=1 (esp32_wifi_link).
  The address: the one the water driver found (state/<water_service>.ip), else sensor_host, else watertank.local.
Changes need the board's PIN (firmware 5.1): the [web] pin of config.ini, sent as X-Pin.
"""

import json
import logging
import os
import time

from gi.repository import GLib

import esp32_hydro_protocol as proto
import esp32_wifi_link as wifilink
import venus_service
from venus_service import (BleDriver, DigitalInputDevice, SwitchDevice, TemperatureDevice, TEMPERATURE_TYPES, read_unused,
                           shared_pins, unused_changed)

log = logging.getLogger('io_board')
HERE = os.path.dirname(os.path.abspath(__file__))

INPUT_MODES = ('alarm', 'warning', 'status', 'off')
def usb_text(u):
    """The USB-C charger in a few words (firmware 5.8+ reports its state; older ones only on/off)."""
    st = u.get('state')
    if not st:
        return ''
    if st == 'charging':
        v = u.get('v')
        return 'charging' + (' %.1f V' % v if isinstance(v, (int, float)) else '')
    if st == 'blocked':
        return 'off: ' + (u.get('block') or 'blocked')
    return {'idle': 'on, nothing charging', 'off': 'off'}.get(st, st)


CHANNELS = (('ebl', '12 V system'), ('out1', 'Output 1'), ('out2', 'Output 2'), ('usb', 'USB socket'))
STATE_OFF, STATE_ON = 2, 3          # digitalinput /State: "Off" / "On"


from security import read_armed, write_phone  # noqa: E402  the iPhone over Bluetooth, for the alarm (web_ui.py)


# ------------------------------------------------------------------ pure helpers (tested)

def parse(reply):
    """'io {...}' (command answer) or '{...}' (/api/io) -> dict, None for anything else."""
    if not reply:
        return None
    text = reply.strip()
    if text.startswith('io '):
        text = text[3:]
    if not text.startswith('{'):
        return None
    try:
        d = json.loads(text)
    except ValueError:
        return None
    return d if isinstance(d, dict) and d.get('io') else None


def input_level(mode, active):
    """Venus OS /Alarm for an input: alarm -> 2, warning -> 1 while active; status / off -> 0."""
    if not active:
        return 0
    return {'alarm': 2, 'warning': 1}.get(mode, 0)


def switch_command(channel, on):
    """The board command for a switch pane change."""
    word = 'on' if on else 'off'
    if channel == 'ebl':
        return 'ebl ' + word
    if channel in ('out1', 'out2'):
        return 'out %s %s' % (channel[-1], word)
    if channel == 'usb':
        return 'usb ' + word
    raise ValueError('unknown channel %r' % channel)


def channel_states(d):
    """{channel: 0/1 or None} from an io answer."""
    outs = dict((o.get('n'), o) for o in d.get('out') or [] if isinstance(o, dict))
    def onoff(v):
        return None if v is None else int(bool(v))
    return {
        'ebl': onoff((d.get('ebl') or {}).get('on')),
        'out1': onoff((outs.get(1) or {}).get('on')),
        'out2': onoff((outs.get(2) or {}).get('on')),
        'usb': onoff((d.get('usb') or {}).get('on')),
    }


def output_loads(d):
    """{'out1': 1/0/None, 'out2': ...}: whether current flows through the output (the board's comparator,
    over about 30 mA; rev 0.5 measures no amps)."""
    outs = dict((o.get('n'), o) for o in d.get('out') or [] if isinstance(o, dict))
    return dict(('out%d' % n, None if (outs.get(n) or {}).get('load') is None else int(bool(outs[n]['load']))) for n in (1, 2))


DEFAULT_NAMES = {'out1': 'Output 1', 'out2': 'Output 2', 'in1': 'Input 1', 'in2': 'Input 2', 'in3': 'Input 3'}
# names that only mean "not named yet" (before 5.27 input 1 was called Gas alarm)
PLAIN_NAMES = set(DEFAULT_NAMES.values()) | {'Gas alarm', ''}


def board_names(d):
    """{'out1': 'Awning light', 'in1': 'Gas alarm', ...}: the names given on the I/O extension (its page or the
    "out <n> name" / "in <n> name" commands). Venus OS mods shows them (2.37.2)."""
    names = {}
    for key, items in (('out', d.get('out')), ('in', d.get('in'))):
        for i in items or []:
            if isinstance(i, dict) and isinstance(i.get('n'), int) and (i.get('name') or '').strip():
                names['%s%d' % (key, i['n'])] = i['name'].strip()
    return names


def dew_risk(temp_c, dew_c, margin, was=False):
    """Condensation warning: room temperature within `margin` C of the dew point (0.5 C hysteresis)."""
    if temp_c is None or dew_c is None:
        return False
    gap = temp_c - dew_c
    return gap < margin + (0.5 if was else 0)


def saved_host(water_service):
    """The address the water driver learned (state/<service>.ip), or ''."""
    try:
        with open(os.path.join(HERE, 'state', '%s.ip' % water_service)) as f:
            return f.read().strip()
    except OSError:
        return ''


# ------------------------------------------------------------------ the driver

class IoBoardDriver(BleDriver):
    DEFAULT_SECTION = 'io_board'
    USES_SCANNER = False
    SO = '/SwitchableOutput/%s/%s'

    def __init__(self, section, config):
        super(IoBoardDriver, self).__init__(section, config)
        c = config
        self.uid = c.get('service', 'io_board') or 'io_board'
        self.transport = 'wifi'
        if (c.get('connection', 'wifi') or 'wifi').strip().lower() != 'wifi':
            log.info('connection = %s: the board is read over Wi-Fi only now', c.get('connection'))
        self.host = (saved_host(c.get('water_service', 'esp32_hydro')) or c.get('sensor_host', '').strip()
                     or 'watertank.local')
        self.interval = max(1, c.getint('interval', 2))
        self.timeout = c.getint('timeout', 60)
        self.name = c.get('custom_name', 'I/O board') or 'I/O board'
        self.out_names = dict((ch, (c.get(ch + '_name', '') or '').strip() or name) for ch, name in CHANNELS)
        # parts set to "not used" on the board (firmware 5.26): not in Venus OS at all (venus_service.unused_of)
        self.unused = read_unused(self.uid)
        self.channels = tuple((ch, name) for ch, name in CHANNELS if ch not in self.unused)
        # names of the outputs and inputs, kept the same on the board and in Venus OS (_apply_names)
        self.cfg_names = dict((k, (c.get(k + '_name', '') or '').strip()) for k in DEFAULT_NAMES)
        self._synced = self._load_synced()
        self._sent_names = {}
        inst = c.getint('device_instance', 40)
        conn = 'I/O board (Wi-Fi)'
        self.state = None
        self.last_result = ''
        self._queue = []             # commands waiting to go out
        self._busy = False
        self._client = None
        self._collector = None
        self._sent = []              # (cmd, channel) of the running exchange
        self._live_until = None      # reading faster until then (live)
        self._again = False          # the board said something changed while an exchange was running

        self.switch = SwitchDevice(
            self.bus, self.uid, product_name='I/O board', connection=conn, default_instance=inst,
            custom_name=self.name, timeout_s=self.timeout, setup=self._add_controls,
            extra_paths=('/IoBoard/BatteryVoltage', '/IoBoard/BatteryLow', '/IoBoard/Mains', '/IoBoard/Pitch',
                         '/IoBoard/Roll', '/IoBoard/Moving', '/IoBoard/RaiseMm', '/IoBoard/Wheels', '/IoBoard/UsbCharger',
                         '/IoBoard/Firmware', '/IoBoard/LastResult', '/IoBoard/Out1Load', '/IoBoard/Out2Load',
                         '/IoBoard/Unused'))     # the parts set to "not used" on the board, as a JSON list (5.26+)
        self.devices = [self.switch]

        self.inputs = []
        for n in (1, 2, 3):
            mode = (c.get('in%d_mode' % n, 'alarm' if n == 1 else 'off') or 'off').strip().lower()
            if mode not in INPUT_MODES or 'in%d' % n in self.unused:
                mode = 'off'
            if mode == 'off':
                self.inputs.append((n, mode, None))
                continue
            dev = DigitalInputDevice(
                self.bus, '%s_in%d' % (self.uid, n), product_name='I/O board input %d' % n, connection=conn,
                default_instance=inst + n, custom_name=c.get('in%d_name' % n, '') or 'Input %d' % n,
                timeout_s=self.timeout)
            self.inputs.append((n, mode, dev))
            self.devices.append(dev)

        self.move = (None if 'tilt' in self.unused else
                     self._optional_input(c, 'movement_alarm', False, 'move', 'Van moving', inst + 5, conn))
        self.dew = (None if 'climate' in self.unused else
                    self._optional_input(c, 'dew_warning', True, 'dew', 'Condensation', inst + 6, conn))
        self.dew_margin = c.getfloat('dew_margin', 2.0)
        self._dew_on = False

        self.climate = None
        if c.getboolean('climate_service', True) and 'climate' not in self.unused:
            self.climate = TemperatureDevice(
                self.bus, self.uid + '_climate', product_name='I/O board climate (SHT40)', connection=conn,
                temperature_type=TEMPERATURE_TYPES.get(c.get('climate_type', 'room'), TEMPERATURE_TYPES['room']),
                default_instance=inst + 7, custom_name=c.get('climate_name', '') or 'Living area',
                timeout_s=self.timeout, extra_paths=('/Humidity', '/DewPoint'))
            self.devices.append(self.climate)

    def _optional_input(self, c, key, default, suffix, name, inst, conn):
        if not c.getboolean(key, default):
            return None
        dev = DigitalInputDevice(self.bus, '%s_%s' % (self.uid, suffix), product_name='I/O board ' + name.lower(),
                                 connection=conn, default_instance=inst, custom_name=name, timeout_s=self.timeout)
        self.devices.append(dev)
        return dev

    # ------------------------------------------------------------ switch pane
    def _add_controls(self, svc):
        svc.add_path('/IoBoard/Live', 0, writeable=True, onchangecallback=self.live)
        for ch, name in self.channels:
            so = lambda p, ch=ch: self.SO % (ch, p)
            svc.add_path(so('Name'), name)
            svc.add_path(so('Status'), 0x20)               # "not available" until the board answers
            svc.add_path(so('State'), 0, writeable=True,
                         onchangecallback=lambda p, v, ch=ch: self.request(switch_command(ch, bool(int(v))), ch))
            svc.add_path(so('Settings/Type'), 1)           # toggle
            svc.add_path(so('Settings/ValidTypes'), 1 << 1)
            svc.add_path(so('Settings/CustomName'), self.out_names.get(ch, name))
            svc.add_path(so('Settings/Group'), self.name)
            svc.add_path(so('Settings/ShowUIControl'), 1)
            svc.add_path(so('Settings/Adjustable'), 0)

    def request(self, cmd, channel=None):
        """A command for the board (from the switch pane); goes out at once, or right after the running
        exchange. Until it has gone out, answers don't overwrite that channel's State (no flip-back)."""
        if not cmd:
            return False
        log.info('command: %s', cmd)
        self._queue = [q for q in self._queue if channel is None or q[1] != channel] + [(cmd, channel, time.monotonic())]
        GLib.idle_add(self._tick_once)
        return True

    def _tick_once(self):
        self._tick()
        return False

    COMMAND_MAX_AGE_S = 15

    def fresh(self, queue):
        """A command that could not reach the board for COMMAND_MAX_AGE_S is dropped: switching the 12 V system
        or a light minutes after the tap, when the board is back, would surprise everyone. The page then shows
        the real state again ("did not change")."""
        now, keep = time.monotonic(), []
        for q in queue:
            if now - q[2] > self.COMMAND_MAX_AGE_S:
                log.warning('command dropped, the board did not answer for %d s: %s', self.COMMAND_MAX_AGE_S, q[0])
                self.last_result = '%s: not sent, the board did not answer' % q[0]
            else:
                keep.append(q)
        return keep

    def held(self):
        """Channels with a command that hasn't reached the board yet."""
        return set(q[1] for q in self._queue if q[1])

    LIVE_S, LIVE_MS = 12, 700

    def live(self, path=None, value=None):
        """A page with the van level is open (it writes /IoBoard/Live now and then): read the board faster meanwhile."""
        running = self._live_until is not None
        self._live_until = time.monotonic() + self.LIVE_S
        if not running:
            GLib.timeout_add(self.LIVE_MS, self._live_tick)
        return True

    def _live_tick(self):
        if time.monotonic() > self._live_until:
            self._live_until = None
            return False
        self._tick()
        return True

    def on_notice(self):
        """The board says something changed (firmware 5.19+): read it now."""
        if self._busy:
            self._again = True
        else:
            GLib.idle_add(self._tick_once)

    # ------------------------------------------------------------ talking to the board
    def start(self):
        self._client = wifilink.WifiClient(self.host, self._on_notify, pins=shared_pins)
        self._listener = wifilink.NoticeListener(wifilink.NOTICE_PORT_IO, 'io', lambda: self.host, self.on_notice)
        self._listener.start(GLib)
        GLib.timeout_add_seconds(self.interval, self._tick)
        GLib.timeout_add(500, lambda: (self._tick(), False)[1])

    def _tick(self):
        if self._busy:
            return True
        client = self._client
        if client is None:
            return True
        sent, self._queue = self.fresh(self._queue), []
        self._again = False
        frames = [('C' + q[0]).encode('utf-8') for q in sent] + [b'Cio']
        self._busy = True
        self._sent = sent
        self._collector = proto.ReplyCollector()
        client.exchange(frames, self._on_done)
        return True

    def _on_notify(self, data):
        if self._collector is None:
            return
        replies = self._collector.feed(bytes(data))
        if len(replies) >= len(self._sent) + 1:
            self._client.finish()

    def _on_done(self, ok, error):
        self._busy = False
        replies = self._collector.replies if self._collector else []
        self._collector = None
        if not ok:
            log.debug('exchange failed: %s', error)
            newer = set(q[1] for q in self._queue if q[1])
            self._queue = [q for q in self._sent if q[1] is None or q[1] not in newer] + self._queue   # again next time
            self._follow_host()
            return
        for q, reply in zip(self._sent, replies):
            self.last_result = '%s: %s' % (q[0], reply.strip()[:80])
            (log.warning if reply.startswith('denied') else log.info)(self.last_result)
        held = self.held()
        for reply in replies:
            d = parse(reply)
            if d is not None:
                self.apply(d, held)
        if self._queue or self._again:
            GLib.idle_add(self._tick_once)              # a command or a change came in meanwhile: at once

    def _follow_host(self):
        """The water driver learns the board's new address (e.g. on the phone
        hotspot) and saves it; use it too."""
        if self._client is None:
            return
        host = saved_host(self.cfg.get('water_service', 'esp32_hydro'))
        if host and host != self._client.host:
            log.info('board address is now %s', host)
            self.host = self._client.host = host

    # ------------------------------------------------------------ publishing
    def _names_file(self):
        return os.path.join(venus_service.UNUSED_DIR, '%s.names.json' % self.uid)

    def _load_synced(self):
        try:
            with open(self._names_file()) as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_synced(self):
        try:
            path = self._names_file()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + '.tmp', 'w') as f:
                json.dump(self._synced, f)
            os.rename(path + '.tmp', path)
        except OSError as e:
            log.warning('names not saved: %s', e)

    def _apply_names(self, d):
        """One name per output and input, the same on the board and in Venus OS (2.37.3):
        - changed in Venus OS mods (config.ini out1_name, in1_name, ...) or in the Venus OS GUI: sent to the board;
        - changed on the board (its page, "out <n> name"): shown in Venus OS, the pages and the dashboard;
        - a board that still has its default name gets the name from Venus OS mods."""
        changed = False
        for key, board in board_names(d).items():
            cfg = self.cfg_names.get(key, '')
            ck = 'cfg:' + key                                     # the config.ini name as last seen
            edited = ck in self._synced and cfg and cfg != self._synced[ck]
            shown = self._shown_name(key)
            if shown and key in self._synced and shown != self._synced[key] and board == self._synced[key]:
                cfg, edited = shown, True                         # renamed in the Venus OS GUI
            if cfg and cfg not in PLAIN_NAMES and cfg != board and (edited or board in PLAIN_NAMES):
                if self._sent_names.get(key) != cfg:              # once per start: the board answers with it next time
                    self._sent_names[key] = cfg
                    cmd = ('out %s name %s' if key.startswith('out') else 'in %s name %s') % (key[-1], cfg)
                    log.info('%s: sending the name "%s" to the board', key, cfg)
                    self.request(cmd)
                name = cfg
            else:
                name = board
            for k, v in ((key, name), (ck, self.cfg_names.get(key, ''))):
                if self._synced.get(k) != v:
                    self._synced[k] = v
                    changed = True
            self._show_name(key, name)
        if changed:
            self._save_synced()

    def _shown_name(self, key):
        if key in ('out1', 'out2') and key not in self.unused:
            return self.switch.service[self.SO % (key, 'Settings/CustomName')]
        if key.startswith('in'):
            dev = next((dv for n, _m, dv in self.inputs if 'in%d' % n == key), None)
            return dev['/CustomName'] if dev is not None else None
        return None

    def _show_name(self, key, name):
        if key in ('out1', 'out2') and key not in self.unused:
            path = self.SO % (key, 'Settings/CustomName')
            if self.switch.service[path] != name:
                log.info('%s is called %s', key, name)
                self.switch.service[path] = name
        elif key.startswith('in'):
            dev = next((dv for n, _m, dv in self.inputs if 'in%d' % n == key), None)
            if dev is not None and dev['/CustomName'] != name:
                log.info('%s is called %s', key, name)
                dev.settings['customname'] = name    # kept in localsettings
                dev['/CustomName'] = name

    def apply(self, d, held=()):
        """Publish one io answer. held: channels with a newer command on its way (their State stays)."""
        self.state = d
        if unused_changed(self.uid, self.unused, d):
            self.restart()               # the services follow the new set of parts in use
            return
        s = self.switch.service
        self._apply_names(d)
        for ch, value in channel_states(d).items():
            if ch in held or ch in self.unused:
                continue
            s[self.SO % (ch, 'State')] = value if value is not None else 0
            s[self.SO % (ch, 'Status')] = 0x20 if value is None else (0x09 if value else 0x00)
        pw, tl, usb = d.get('power') or {}, d.get('tilt') or {}, d.get('usb') or {}
        ebl = d.get('ebl') or {}
        un = self.unused
        if 'tilt' in un:
            tl = {}                               # not used: no level, no movement
        if 'ebl' in un:
            ebl = dict(ebl, mains=None)
        if 'usb' in un:
            usb = {}
        s['/IoBoard/Unused'] = json.dumps(sorted(un))
        s['/IoBoard/BatteryVoltage'] = pw.get('v')
        s['/IoBoard/BatteryLow'] = 0          # no low-voltage warning: the JK BMS protects the battery
        s['/IoBoard/Mains'] = None if ebl.get('mains') is None else int(bool(ebl.get('mains')))
        s['/IoBoard/Pitch'] = tl.get('pitch')
        s['/IoBoard/Roll'] = tl.get('roll')
        s['/IoBoard/Moving'] = None if 'tilt' in un else int(bool(tl.get('moving')))
        s['/IoBoard/RaiseMm'] = tl.get('raise')
        wh = tl.get('wheels')                 # mm to raise: front left, front right, rear left, rear right
        s['/IoBoard/Wheels'] = json.dumps(wh) if isinstance(wh, list) and len(wh) == 4 and None not in wh else None
        s['/IoBoard/UsbCharger'] = None if 'usb' in un else usb_text(usb)
        loads = output_loads(d)
        for k in ('out1', 'out2'):
            if k in un:
                loads[k] = None
        s['/IoBoard/Out1Load'], s['/IoBoard/Out2Load'] = loads['out1'], loads['out2']
        s['/IoBoard/Firmware'] = d.get('fw')
        s['/IoBoard/LastResult'] = self.last_result or ebl.get('result') or ''
        self.switch.publish()
        write_phone(d.get('phone'))                  # firmware 5.4+: the owner's iPhone over Bluetooth

        ins = dict((i.get('n'), i) for i in d.get('in') or [] if isinstance(i, dict))
        for n, mode, dev in self.inputs:
            if dev is None:
                continue
            i = ins.get(n) or {}
            active = bool(i.get('active'))
            dev.publish(input_level(mode, active))
            if mode == 'status':
                dev['/State'] = STATE_ON if active else STATE_OFF
        if self.move is not None:
            # the tilt sensor also feels people inside: "Van moving" only while the van alarm is armed
            self.move.publish(2 if tl.get('moving') and read_armed() else 0)
        cl = d.get('climate') or {}
        if self.climate is not None and cl.get('ok'):
            self.climate.publish(cl.get('c'), extra={'/Humidity': cl.get('rh'), '/DewPoint': cl.get('dew')})
        if self.dew is not None:
            on = dew_risk(cl.get('c'), cl.get('dew'), self.dew_margin, self._dew_on) if cl.get('ok') else False
            if on != self._dew_on:
                log.info('condensation warning %s', 'on' if on else 'off')
            self._dew_on = on
            self.dew.publish(1 if on else 0)


if __name__ == '__main__':
    IoBoardDriver.main()
