"""
Passive BLE advertisement listener that talks to BlueZ directly over D-Bus.

Why not bleak?
  bleak needs its own asyncio loop, while Venus OS drivers (vedbus) need the
  GLib main loop. Running both means threads and hand-off queues. BlueZ already
  exposes every advertisement on the system D-Bus, so we can subscribe to it
  with dbus-python from inside the *same* GLib loop that vedbus uses:
  no asyncio, no threads, no pip packages, nothing that breaks on a firmware
  update.

Coexistence:
  BlueZ reference-counts discovery sessions per D-Bus client, so this scanner
  does not interfere with Venus OS's own dbus-ble-sensors or VictronConnect.
"""

import logging
import os
import time

import dbus
from gi.repository import GLib

log = logging.getLogger(__name__)

BLUEZ = 'org.bluez'
ADAPTER_IFACE = 'org.bluez.Adapter1'
DEVICE_IFACE = 'org.bluez.Device1'
PROPS_IFACE = 'org.freedesktop.DBus.Properties'
OM_IFACE = 'org.freedesktop.DBus.ObjectManager'


# Cross-process pause: a driver that is about to open a GATT connection writes
# an expiry time here, and every scanner (in all our driver processes) stops
# its discovery until the file is gone or expired. The Raspberry Pi's
# built-in controller rejects connections ("Busy",
# le-connection-abort-by-local) while any process keeps it scanning.
PAUSE_FILE = '/tmp/venusosmods-ble-pause'
# Last adapter power-cycle by any of our drivers: the adapter is shared (gas sensor, fridge,
# Venus OS's own Bluetooth, phones), so it is reset at most once per RESET_EVERY_S for all of them.
RESET_FILE = '/tmp/venusosmods-ble-reset'
OFF_FILE = '/tmp/venusosmods-ble-off'   # there while the mods have the adapter switched off: then any driver switches it on again
RESET_EVERY_S = 30 * 60
DEAD_S = 180          # no advertisement from ANY device this long: the scan is dead


def request_global_pause(seconds):
    try:
        with open(PAUSE_FILE, 'w') as f:
            f.write('%.1f' % (time.time() + seconds))
    except OSError as e:
        log.warning('Could not write %s: %s', PAUSE_FILE, e)


def clear_global_pause():
    try:
        os.remove(PAUSE_FILE)
    except OSError:
        pass


def global_pause_active():
    try:
        with open(PAUSE_FILE) as f:
            return float(f.read().strip() or 0) > time.time()
    except (OSError, ValueError):
        return False


def _mac_from_path(path):
    # /org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF -> AA:BB:CC:DD:EE:FF
    tail = str(path).rsplit('/', 1)[-1]
    if not tail.startswith('dev_'):
        return None
    return tail[4:].replace('_', ':').upper()


def _convert_mfr_data(value):
    # dbus.Dictionary({UInt16: Array(Byte)}) -> {int: bytes}
    return {int(k): bytes(bytearray(v)) for k, v in value.items()}


class BlueZScanner(object):
    """
    callback(mac, manufacturer_data, rssi) is invoked from the GLib main loop
    for every advertisement that carries manufacturer data.
      mac               'AA:BB:CC:DD:EE:FF'
      manufacturer_data {company_id(int): payload(bytes)}  (company id stripped)
      rssi              int or None
    """

    WATCHDOG_S = 30

    def __init__(self, bus, callback, adapter='hci0', mac_filter=None):
        self._bus = bus
        self._callback = callback
        self._adapter_name = adapter
        self._mac_filter = set(m.upper() for m in mac_filter) if mac_filter else None
        self._adapter_path = None
        self._rssi = {}
        self._paused = False         # paused by our own GATT client
        self._ext_paused = False     # paused because another process connects
        self._idle = False           # the driver needs no scan now (idle()): Bluetooth's air time goes to others
        self._stuck = 0              # checks in a row where BlueZ said "in progress" but was not scanning
        self.last_any = None         # monotonic time of the last advertisement from any device

    def start(self):
        self._bus.add_signal_receiver(
            self._on_properties_changed,
            dbus_interface=PROPS_IFACE, signal_name='PropertiesChanged',
            bus_name=BLUEZ, arg0=DEVICE_IFACE, path_keyword='path')
        self._bus.add_signal_receiver(
            self._on_interfaces_added,
            dbus_interface=OM_IFACE, signal_name='InterfacesAdded',
            bus_name=BLUEZ)
        self._ensure_discovery(force=True)
        # Re-arm discovery if bluetoothd restarts or the adapter is power-cycled
        GLib.timeout_add_seconds(self.WATCHDOG_S, self._watchdog)
        GLib.timeout_add(1000, self._check_global_pause)

    # ---------------------------------------------------------------- discovery

    def _find_adapter(self):
        om = dbus.Interface(self._bus.get_object(BLUEZ, '/'), OM_IFACE)
        for path, ifaces in om.GetManagedObjects().items():
            if ADAPTER_IFACE in ifaces and str(path).endswith('/' + self._adapter_name):
                return str(path)
        return None

    def _ensure_discovery(self, force=False):
        if self._idle:
            return
        try:
            if self._adapter_path is None:
                self._adapter_path = self._find_adapter()
                if self._adapter_path is None:
                    log.warning('Bluetooth adapter %s not found (is Bluetooth enabled '
                                'in Settings > General?)', self._adapter_name)
                    return
            obj = self._bus.get_object(BLUEZ, self._adapter_path)
            props = dbus.Interface(obj, PROPS_IFACE)
            if not props.Get(ADAPTER_IFACE, 'Powered'):
                if os.path.exists(OFF_FILE):
                    # the mods switched it off (power cycle) and it did not come back, or the driver
                    # restarted in between: switch it on again. Switched off in Venus OS: left off.
                    log.warning('Bluetooth adapter %s still off after a power cycle: switching it on', self._adapter_name)
                    self._power_tries = 0
                    self._power_on()
                    return
                log.warning('Bluetooth adapter %s is not powered (Venus OS: Settings > Bluetooth > Enabled)',
                            self._adapter_name)
                return
            # Advertisement signals are broadcast to every D-Bus client, so as
            # long as anyone keeps the adapter scanning we receive them. Only
            # (re)start our own session when scanning has stopped, to avoid
            # resetting the scan filter of other clients every watchdog tick.
            if not force and props.Get(ADAPTER_IFACE, 'Discovering'):
                return
            adapter = dbus.Interface(obj, ADAPTER_IFACE)
            # DuplicateData=True: report every advertisement, not only changes
            adapter.SetDiscoveryFilter({
                'Transport': dbus.String('le'),
                'DuplicateData': dbus.Boolean(True),
            })
            adapter.StartDiscovery()
            log.info('BLE discovery started on %s', self._adapter_path)
        except dbus.exceptions.DBusException as e:
            name = e.get_dbus_name() or ''
            if name.endswith('InProgress'):
                self._in_progress()
                return
            log.warning('Could not start BLE discovery: %s', e)
            self._adapter_path = None

    def _in_progress(self):
        """
        StartDiscovery said "in progress". Normally that is our own session. But BlueZ can also get
        stuck (a scan it believes is pending while the adapter does nothing, after many stop/start
        cycles): then no advertisement ever arrives. Try stop+start, then power-cycle the adapter.
        """
        try:
            obj = self._bus.get_object(BLUEZ, self._adapter_path)
            props = dbus.Interface(obj, PROPS_IFACE)
            if props.Get(ADAPTER_IFACE, 'Discovering'):
                self._stuck = 0
                return
            self._stuck += 1
            log.warning('BlueZ reports a scan in progress but the adapter is not scanning (%d)', self._stuck)
            adapter = dbus.Interface(obj, ADAPTER_IFACE)
            if self._stuck == 1:
                try:
                    adapter.StopDiscovery()
                except dbus.exceptions.DBusException:
                    pass
                adapter.StartDiscovery()
                self._stuck = 0
                log.info('BLE discovery restarted on %s', self._adapter_path)
            else:
                why = self.power_cycle_if_dead()       # only if nothing at all is heard and nothing is connected
                if why:
                    log.info('Bluetooth adapter %s left on: %s', self._adapter_name, why)
        except dbus.exceptions.DBusException as e:
            log.warning('Could not unstick BLE discovery: %s', e)

    def idle(self, on):
        """on: this driver needs no scan for now (its device answers over Wi-Fi, or no reading is due), so this
        process stops its discovery session. Each running scan costs the Pi's one radio air time, which
        VictronConnect's connection to the Pi (and every other Bluetooth user) needs. off: scan again."""
        on = bool(on)
        if on == self._idle:
            return
        self._idle = on
        if on:
            self._stop_discovery()
            log.info('BLE discovery stopped: not needed now')
        elif not (self._paused or self._ext_paused):
            self._ensure_discovery(force=True)

    @property
    def is_idle(self):
        return self._idle

    def heard_any_within(self, seconds):
        """True when some device (not only ours) was heard lately: the scan itself works."""
        return self.last_any is not None and time.monotonic() - self.last_any < seconds

    def restart(self):
        """Stop and start this process's own discovery session. BlueZ keeps one session per
        client, so the other drivers and Venus OS keep scanning meanwhile."""
        if self._paused or self._ext_paused or self._idle:
            return
        try:
            if self._adapter_path is None:
                self._adapter_path = self._find_adapter()
                if self._adapter_path is None:
                    return
            obj = self._bus.get_object(BLUEZ, self._adapter_path)
            try:
                dbus.Interface(obj, ADAPTER_IFACE).StopDiscovery()
            except dbus.exceptions.DBusException:
                pass
            GLib.timeout_add(700, self._rearm)
        except dbus.exceptions.DBusException as e:
            log.warning('Could not restart BLE discovery: %s', e)

    def _connected_devices(self, om_objects):
        out = []
        for path, ifaces in om_objects.items():
            dev = ifaces.get(DEVICE_IFACE)
            if dev and str(path).startswith(self._adapter_path + '/') and dev.get('Connected'):
                out.append(str(dev.get('Address') or path))
        return out

    def power_cycle_if_dead(self):
        """Last resort, as the adapter is shared: only when no device at all has been heard for
        DEAD_S, nothing is connected, and no driver has reset it in the last RESET_EVERY_S.
        Returns the reason when it did nothing."""
        if self._paused or self._ext_paused:
            return 'a connection is being made'
        if self._idle:
            return 'this driver is not scanning now'
        since = None if self.last_any is None else time.monotonic() - self.last_any
        if since is not None and since < DEAD_S:
            return 'other devices are heard (%d s ago)' % since
        try:
            with open(RESET_FILE) as f:
                if time.time() - float(f.read().strip() or 0) < RESET_EVERY_S:
                    return 'reset less than %d min ago' % (RESET_EVERY_S // 60)
        except (OSError, ValueError):
            pass
        try:
            if self._adapter_path is None:
                self._adapter_path = self._find_adapter()
                if self._adapter_path is None:
                    return 'no adapter'
            om = dbus.Interface(self._bus.get_object(BLUEZ, '/'), OM_IFACE).GetManagedObjects()
            busy = self._connected_devices(om)
            if busy:
                return 'connected to %s' % ', '.join(busy)
            try:
                with open(RESET_FILE, 'w') as f:
                    f.write('%.0f' % time.time())
            except OSError:
                pass
            log.warning('Nothing heard over Bluetooth from any device: power-cycling adapter %s', self._adapter_name)
            try:
                with open(OFF_FILE, 'w') as f:
                    f.write('%.0f' % time.time())
            except OSError:
                pass
            obj = self._bus.get_object(BLUEZ, self._adapter_path)
            dbus.Interface(obj, PROPS_IFACE).Set(ADAPTER_IFACE, 'Powered', dbus.Boolean(False))
            GLib.timeout_add_seconds(2, self._power_on)
            return None
        except dbus.exceptions.DBusException as e:
            return 'D-Bus: %s' % e

    def _power_on(self):
        # BlueZ can answer "Busy" right after switching off: try again for up to half a minute
        try:
            obj = self._bus.get_object(BLUEZ, self._adapter_path)
            dbus.Interface(obj, PROPS_IFACE).Set(ADAPTER_IFACE, 'Powered', dbus.Boolean(True))
            try:
                os.remove(OFF_FILE)
            except OSError:
                pass
            self._stuck = 0
            self._power_tries = 0
            GLib.timeout_add_seconds(2, self._rearm)
        except dbus.exceptions.DBusException as e:
            self._power_tries = getattr(self, '_power_tries', 0) + 1
            if self._power_tries < 10:
                log.info('Adapter not back on yet (%s), trying again in 3 s', e)
                GLib.timeout_add_seconds(3, self._power_on)
            else:
                self._power_tries = 0
                log.warning('Could not power the adapter back on: %s', e)
        return False

    def _rearm(self):
        self._ensure_discovery(force=True)
        return False

    def _watchdog(self):
        if not (self._paused or self._ext_paused):
            self._ensure_discovery()
        return True

    def _stop_discovery(self):
        if self._adapter_path is None:
            return
        try:
            obj = self._bus.get_object(BLUEZ, self._adapter_path)
            dbus.Interface(obj, ADAPTER_IFACE).StopDiscovery()
        except dbus.exceptions.DBusException:
            pass   # not running, or not ours

    def _check_global_pause(self):
        if self._paused:
            return True   # our own connection, handled by pause()/resume()
        active = global_pause_active()
        if active and not self._ext_paused:
            log.debug('another driver is connecting: pausing discovery')
            self._ext_paused = True
            self._stop_discovery()
        elif not active and self._ext_paused:
            self._ext_paused = False
            self._ensure_discovery(force=True)
        return True

    def pause(self, seconds=60):
        """
        Stop scanning in this and all other driver processes while a GATT
        connection is being made (see PAUSE_FILE). `seconds` is a safety
        expiry in case this process dies before resume().
        """
        self._paused = True
        request_global_pause(seconds)
        self._stop_discovery()

    def resume(self):
        if self._paused:
            self._paused = False
            clear_global_pause()
            self._ensure_discovery(force=True)

    # ------------------------------------------------------------------ signals

    def _on_interfaces_added(self, path, interfaces):
        props = interfaces.get(DEVICE_IFACE)
        if props:
            self._handle(path, props)

    def _on_properties_changed(self, interface, changed, invalidated, path=None):
        self._handle(path, changed)

    def _handle(self, path, props):
        mac = _mac_from_path(path)
        if mac is None:
            return
        if 'RSSI' in props or 'ManufacturerData' in props:
            self.last_any = time.monotonic()        # any device: tells whether the scan works at all
        if self._mac_filter is not None and mac not in self._mac_filter:
            return
        if 'RSSI' in props:
            self._rssi[mac] = int(props['RSSI'])
        if 'ManufacturerData' not in props:
            return
        try:
            self._callback(mac, _convert_mfr_data(props['ManufacturerData']),
                           self._rssi.get(mac))
        except Exception:
            # Never let a parser bug kill the main loop
            log.exception('Error handling advertisement from %s', mac)
