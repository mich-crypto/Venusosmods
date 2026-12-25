"""
Backup Wi-Fi: the dashboard phone's hotspot, used only while the van Wi-Fi (Starlink) is gone.

Pure functions; routes_wifi.py runs them every TICK_S in the page's GLib loop.

  - The Pi: connman gets the hotspot as a provisioned network (a .config file), so it joins it by itself when
    it is the only known network in range. While on the hotspot the Pi keeps scanning; the van Wi-Fi seen for
    REPORT_S is reported (/api/state "backup".van_seen: the app then switches the hotspot off), seen for
    BACK_S the Pi moves back itself (a hotspot switched on by hand).
  - The I/O extension (5.12+) and the micro sensors (1.0.5+) get the hotspot ahead of time and decide for
    themselves (firmware wifi_backup.h).

One Wi-Fi for the whole van (2.38): every network typed in here stays saved on the Pi, and the devices (I/O extension
5.29+, micro sensors 1.0.24+) are told about it too ("wifi add"), so they find their way when the van changes network.
A join can take the devices along ("wifi try"): they go first, and come back by themselves when the Pi does not follow.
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


MAX_JOINED = 8           # networks typed in on the Wi-Fi page, the last one first


def join_text(nets):
    """Text of connman's provisioning file for the networks joined on the Wi-Fi page, or None without any.
    One section each: connman forgets a network that disappears from the file, so all of them stay in it."""
    good = [n for n in nets if not join_error(n['ssid'], n.get('password'))][:MAX_JOINED]
    if not good:
        return None
    lines = ['[global]', 'Name = Venus OS mods Wi-Fi']
    for i, n in enumerate(good):
        lines += ['', '[service_vanmods_join%s]' % (i or ''), 'Type = wifi', 'Name = %s' % n['ssid']]
        if n.get('password'):
            lines.append('Passphrase = %s' % n['password'])
        if n.get('hidden'):
            lines.append('Hidden = true')
    return '\n'.join(lines) + '\n'


def join_read(text):
    """The networks in that file: [{ssid, password, hidden}] (also the one-network file of before 2.38)."""
    out, cur = [], None
    for line in (text or '').splitlines():
        if line.startswith('['):
            cur = {'ssid': '', 'password': '', 'hidden': False} if line.startswith('[service_') else None
            if cur is not None:
                out.append(cur)
        elif cur is not None and ' = ' in line:
            key, value = line.split(' = ', 1)
            if key == 'Name':
                cur['ssid'] = value
            elif key == 'Passphrase':
                cur['password'] = value
            elif key == 'Hidden':
                cur['hidden'] = value == 'true'
    return [n for n in out if n['ssid']]


def join_put(nets, ssid, password, hidden=False):
    return ([{'ssid': ssid, 'password': password or '', 'hidden': bool(hidden)}] +
            [n for n in nets if n['ssid'] != ssid])[:MAX_JOINED]


JOIN_TIMEOUT_S = 45
DEVICES_WAIT_S = 200     # after a join: the devices that went first must be reachable by then (they give up after 300 s)
JOIN_CONNECT_S = 10      # ask connman to connect this often while it does not try by itself


def join_step(job, now, service):
    """One look (every 2 s) at a join in progress. job: {ssid, start, asked, tried}; service: connman's
    {state, error} of that network, or None (not seen). Returns (state, message, connect):
    state trying | ok | failed; connect True = ask connman to connect now."""
    age = now - job['start']
    name = job['ssid']
    if age < 0:
        return 'trying', 'The devices go first…', False
    st = (service or {}).get('state', '')
    if st in ('ready', 'online'):
        return 'ok', 'Connected to “%s”.' % name, False
    if st in ('association', 'configuration'):
        job['tried'] = True
    if st == 'failure' and (job.get('tried') or age > 6):
        why = (service or {}).get('error') or ''
        if why == 'invalid-key':
            return 'failed', 'Wrong password for “%s”.' % name, False
        if age > 20:
            return 'failed', 'Could not connect to “%s”%s.' % (name, ' (%s)' % why if why else ''), False
    if age > JOIN_TIMEOUT_S:
        if service is None:
            return 'failed', '“%s” was not found: out of range?' % name, False
        return 'failed', 'No connection to “%s” after %d s: check the password and the signal.' % (name, JOIN_TIMEOUT_S), False
    connect = service is not None and st not in ('association', 'configuration') and now - job.get('asked', 0) >= JOIN_CONNECT_S
    if connect:
        job['asked'] = now
    return 'trying', 'Connecting to “%s”…' % name, connect


def share_next(known, nets, backup, sent, now):
    """The next network a device should remember, or None. known: the names it reports; nets: [(ssid, password)] the
    Pi can join; backup: the phone hotspot (sent on its own way); sent: {ssid: time} of earlier tries."""
    for ssid, password in nets:
        if ssid != backup and ssid not in known and now - sent.get(ssid, -PUSH_EVERY_S) >= PUSH_EVERY_S:
            return ssid, password
    return None


def io_wifi_command(word, ssid, password):
    """"wifi add|try|join" of the I/O extension; password None: the one it remembers."""
    return 'wifi %s %s%s' % (word, ssid, '' if password is None else '\t' + password)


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
