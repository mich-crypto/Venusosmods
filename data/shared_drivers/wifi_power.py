"""Keep the Pi's Wi-Fi power saving off.

With power saving on, the Pi's Wi-Fi sleeps between beacons and only wakes every DTIM (on a phone/MiFi hotspot often
3 x 100 ms): pings of 60-300 ms and lost packets, so the mods page and the Venus OS screen load very slowly over
Wi-Fi. Connman turns it back on after a reconnect, so this checks once a minute (`iw` is quick; it runs as a child
process through starlink_hub.run_async and never blocks the main loop).
"""
import logging
import os

log = logging.getLogger('wifi_power')

IW_PATHS = ('/usr/sbin/iw', '/sbin/iw', '/usr/bin/iw')
NET_DIR = '/sys/class/net'


def parse_power_save(text):
    """'Power save: on' -> True, 'off' -> False, anything else -> None."""
    for line in (text or '').splitlines():
        key, _, value = line.partition(':')
        if key.strip().lower() == 'power save':
            value = value.strip().lower()
            if value in ('on', 'off'):
                return value == 'on'
    return None


def wifi_interfaces(net_dir=NET_DIR):
    """The wireless network interfaces (those with a wireless/ or phy80211 entry), e.g. ['wlan0']."""
    out = []
    try:
        names = sorted(os.listdir(net_dir))
    except OSError:
        return out
    for name in names:
        base = os.path.join(net_dir, name)
        if os.path.exists(os.path.join(base, 'wireless')) or os.path.exists(os.path.join(base, 'phy80211')):
            out.append(name)
    return out


def iw_path():
    for p in IW_PATHS:
        if os.access(p, os.X_OK):
            return p
    return None


class PowerSaveOff(object):
    """check() once a minute: switches power saving off on every Wi-Fi interface where it is on."""

    def __init__(self, run_async, net_dir=NET_DIR, iw=None):
        self.run_async = run_async
        self.net_dir = net_dir
        self.iw = iw or iw_path()
        self.switched = 0                 # how often it had to be switched off (shown in the log)
        self.warned = False

    def check(self):
        if not self.iw:
            if not self.warned and wifi_interfaces(self.net_dir):
                log.warning('iw not found: Wi-Fi power saving cannot be switched off')
                self.warned = True
            return True
        for dev in wifi_interfaces(self.net_dir):
            self.run_async([self.iw, 'dev', dev, 'get', 'power_save'],
                           lambda code, out, dev=dev: self._got(dev, code, out), timeout=5)
        return True                       # GLib: keep the timer

    def _got(self, dev, code, out):
        if code != 0:
            return
        if parse_power_save((out or b'').decode('utf-8', 'replace')):
            self.switched += 1
            log.info('%s: Wi-Fi power saving was on, switching it off (slow pages, lost pings)', dev)
            self.run_async([self.iw, 'dev', dev, 'set', 'power_save', 'off'], lambda code, out: None, timeout=5)
