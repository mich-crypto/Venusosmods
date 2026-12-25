"""
Backup Wi-Fi: the dashboard phone's hotspot, used only while the van Wi-Fi (Starlink) is gone.

Pure functions; routes_wifi.py runs them every TICK_S in the page's GLib loop.

  - The Pi: connman gets the hotspot as a provisioned network (a .config file), so it joins it by itself when
    it is the only known network in range. While on the hotspot the Pi keeps scanning; the van Wi-Fi seen for
    REPORT_S is reported (/api/state "backup".van_seen: the app then switches the hotspot off), seen for
    BACK_S the Pi moves back itself (a hotspot switched on by hand).
  - The I/O extension (5.12+) and the micro sensors (1.0.5+) get the hotspot ahead of time and decide for
    themselves (firmware wifi_backup.h).
"""

TICK_S = 30
REPORT_S = 60
BACK_S = 300
PUSH_EVERY_S = 600
CONF_NAME = 'vanmods-backup.config'


def valid(ssid, password):
    """An error text, or None."""
    if not ssid or len(ssid) > 32 or any(c in ssid for c in '\t\r\n'):
        return 'hotspot name: 1 to 32 characters'
    if password and (not 8 <= len(password) <= 63 or any(c in password for c in '\t\r\n')):
        return 'hotspot password: 8 to 63 characters'
    return None


def connman_config(ssid, password):
    """Text of connman's provisioning file for the hotspot, or None (no or a bad hotspot set)."""
    if not ssid or valid(ssid, password):
        return None
    lines = ['[global]', 'Name = Venus OS mods backup Wi-Fi', '', '[service_vanmods_backup]', 'Type = wifi',
             'Name = %s' % ssid]
    if password:
        lines.append('Passphrase = %s' % password)
    return '\n'.join(lines) + '\n'


JOIN_NAME = 'vanmods-join.config'


def join_error(ssid, password):
    """An error text for joining a Wi-Fi network by hand, or None."""
    if not ssid or len(ssid) > 32 or any(c in ssid for c in '\t\r\n'):
        return 'network name: 1 to 32 characters'
    if password and (not 8 <= len(password) <= 63 or any(c in password for c in '\t\r\n')):
        return 'Wi-Fi password: 8 to 63 characters'
    return None


def join_config(ssid, password):
    """Text of connman's provisioning file for a network joined on the Connectivity page, or None."""
    if join_error(ssid, password):
        return None
    lines = ['[global]', 'Name = Venus OS mods Wi-Fi', '', '[service_vanmods_join]', 'Type = wifi', 'Name = %s' % ssid]
    if password:
        lines.append('Passphrase = %s' % password)
    return '\n'.join(lines) + '\n'


def current_network(services):
    """The name of the Wi-Fi network connman is connected to ([{name, state}] from wifi_services), or None."""
    return next((n['name'] for n in services or [] if n.get('state') in ('ready', 'online')), None)


def new_state():
    return {'on': False, 'since': None, 'van_since': None, 'tried': 0}


def pi_step(state, now, current, van, backup, visible):
    """One tick. current: the network the Pi is on (None = none); van: the learned van network; backup: the
    hotspot's name; visible: names connman sees. Changes state; returns a list of actions:
    'gone' (now on the hotspot), 'back' (left it), 'connect_van' (ask connman to join the van network)."""
    actions = []
    on = bool(backup) and current == backup
    if on != state['on']:
        state['on'] = on
        state['since'] = now
        state['van_since'] = None
        actions.append('gone' if on else 'back')
    if on and van and van in (visible or ()):
        if state['van_since'] is None:
            state['van_since'] = now
        if now - state['van_since'] >= BACK_S and now - state['tried'] >= BACK_S:
            state['tried'] = now
            actions.append('connect_van')
    elif on:
        state['van_since'] = None
    return actions


def report(state, now):
    """What /api/state shows (no names): on the hotspot, the van Wi-Fi back for REPORT_S, since when."""
    vs = state.get('van_since')
    return {'on': bool(state.get('on')), 'van_seen': bool(state.get('on') and vs is not None and now - vs >= REPORT_S),
            'since': state.get('since')}


def learn_van(current, backup, known):
    """The van network: the one the Pi is on while it is not the hotspot (else what was known)."""
    if current and current != backup:
        return current
    return known


def needs_push(reported, want, last_push, now):
    """A device reported its backup network name (None = firmware without it): send ours?"""
    if reported is None:
        return False
    if (reported or '') == (want or ''):
        return False
    return last_push is None or now - last_push >= PUSH_EVERY_S


def io_command(ssid, password):
    """The I/O extension's command (firmware 5.12+)."""
    if not ssid:
        return 'wifi backup -'
    return 'wifi backup %s\t%s' % (ssid, password or '') if password else 'wifi backup %s' % ssid


def device_status(reported, want, on_backup=None):
    """'ready' | 'on' (on the hotspot now) | 'old' (firmware too old) | 'wait' (not sent yet) | 'off'."""
    if not want:
        return 'off'
    if reported is None:
        return 'old'
    if reported != want:
        return 'wait'
    return 'on' if on_backup else 'ready'
