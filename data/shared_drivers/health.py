"""
System health: one list of what needs attention (a silent device, a driver that is down or keeps restarting, a full
SD card, memory, temperature, under-voltage, weak Wi-Fi of a micro sensor). Shown on Home and in Settings; a problem
that lasts 5 minutes goes to Telegram once, and so does its end.

Pure: checks() takes plain data, Tracker keeps the timing. Tests in tests/test_health.py.
"""

DELAY_S = 300                  # a problem must last this long before Telegram hears of it
RESTART_WINDOW_S = 3600
RESTARTS_WARN = 3              # this many restarts of one driver within the window
DISK_WARN, DISK_BAD = 90, 97   # % of /data used
MEM_WARN = 92
TEMP_WARN, TEMP_BAD = 75, 82   # °C, the Pi's CPU
RSSI_WEAK = -82                # dBm of a micro sensor
SILENT_GRACE_S = 180           # after the page starts, devices get this long to show up

KIND_FIX = {
    'io': 'Is the I/O extension powered? Settings → Devices → I/O extension shows the link.',
    'ioext': 'Is the I/O extension powered? Settings → Devices → I/O extension shows the link.',
    'micro': 'Is the sensor powered and on the van Wi-Fi?',
    'fridge': 'Is the fridge on? Its Bluetooth reaches a few metres only.',
    'gas': 'Is the sensor under the bottle? Its battery may be flat.',
    'bms': 'Is the BMS awake and in Bluetooth range?',
    'phone': 'Is the display phone on and on the van Wi-Fi?',
}


def checks(devices=(), services=(), system=None, power=None, restarts=None, uptime_s=None, ms_rssi=None):
    """[{'key', 'level': 'bad'|'warn', 'text', 'fix'}], the worst first.
    devices: device_list() rows; services: service_states() rows; system: system_status(); power: pi_power();
    restarts: {service: restarts in the last hour}; uptime_s: how long this page runs; ms_rssi: {name: dBm}."""
    out = []
    warm = uptime_s is None or uptime_s >= SILENT_GRACE_S
    for d in devices or ():
        if not d.get('ok') and warm:
            ago = d.get('ago')
            out.append({'key': 'dev:' + d.get('kind', '') + ':' + (d.get('name') or ''), 'level': 'warn',
                        'text': '%s is silent%s' % (d.get('name') or 'A device', ' for %s' % _dur(ago) if ago else ''),
                        'fix': KIND_FIX.get(d.get('kind'), '')})
    for s in services or ():
        if s.get('enabled') and s.get('state') != 'up' and s.get('name') != 'web_ui':
            out.append({'key': 'svc:' + s['name'], 'level': 'bad', 'text': 'Driver %s is down' % s['name'],
                        'fix': 'Settings → Raspberry Pi: restart it, or look at its log under Debug.'})
    for name, n in sorted((restarts or {}).items()):
        if n >= RESTARTS_WARN:
            out.append({'key': 'rst:' + name, 'level': 'warn', 'text': 'Driver %s restarted %d times in an hour' % (name, n),
                        'fix': 'Its log under Debug shows why (a device out of range, a wrong setting).'})
    sysi = system or {}
    disk = sysi.get('disk')
    if disk and disk.get('total_mb'):
        pct = 100.0 * disk['used_mb'] / disk['total_mb']
        if pct >= DISK_WARN:
            out.append({'key': 'disk', 'level': 'bad' if pct >= DISK_BAD else 'warn',
                        'text': 'The SD card is %d %% full' % round(pct),
                        'fix': 'Clear the raw logs under Debug; history and settings need little space.'})
    mem = sysi.get('mem')
    if mem and mem.get('total_mb') and 100.0 * mem['used_mb'] / mem['total_mb'] >= MEM_WARN:
        out.append({'key': 'mem', 'level': 'warn', 'text': 'Memory is %d %% used' % round(100.0 * mem['used_mb'] / mem['total_mb']),
                    'fix': 'A restart of the Pi frees it; if it comes back, tell the maker which drivers run.'})
    temp = sysi.get('temp')
    if isinstance(temp, (int, float)) and temp >= TEMP_WARN:
        out.append({'key': 'temp', 'level': 'bad' if temp >= TEMP_BAD else 'warn', 'text': 'The Pi is hot: %.0f °C' % temp,
                    'fix': 'Give it air; out of the sun, away from the heater.'})
    pw = power or {}
    if pw.get('now'):
        out.append({'key': 'volt', 'level': 'bad', 'text': 'The Pi gets too little voltage now',
                    'fix': 'Use a stronger 5 V supply or a shorter, thicker cable: the SD card can break.'})
    elif pw.get('since_boot'):
        out.append({'key': 'volt', 'level': 'warn', 'text': 'The Pi had too little voltage since it started',
                    'fix': 'Use a stronger 5 V supply or a shorter, thicker cable.'})
    for name, rssi in sorted((ms_rssi or {}).items()):
        if isinstance(rssi, (int, float)) and rssi <= RSSI_WEAK:
            out.append({'key': 'rssi:' + name, 'level': 'warn', 'text': '%s has weak Wi-Fi (%d dBm)' % (name, rssi),
                        'fix': 'Move it or the Wi-Fi router closer; walls and the van body block a lot.'})
    return sorted(out, key=lambda p: 0 if p['level'] == 'bad' else 1)


def _dur(s):
    s = int(s)
    return '%d min' % (s // 60) if s < 7200 else '%d h' % (s // 3600) if s < 172800 else '%d days' % (s // 86400)


class Tracker(object):
    """Which problems are new, lasting (send now) or over (send the all-clear). Also counts driver restarts."""

    def __init__(self):
        self.since = {}            # key -> first seen
        self.sent = {}             # key -> text sent to Telegram
        self.pids = {}             # service -> last pid
        self.restarts = {}         # service -> [times]

    def note_services(self, services, now):
        for s in services or ():
            name, pid = s.get('name'), s.get('pid')
            if not name or not pid:
                continue
            old = self.pids.get(name)
            if old and old != pid:
                self.restarts.setdefault(name, []).append(now)
            self.pids[name] = pid
        for name in list(self.restarts):
            self.restarts[name] = [t for t in self.restarts[name] if now - t < RESTART_WINDOW_S]
        return {n: len(t) for n, t in self.restarts.items() if t}

    def update(self, problems, now):
        """-> (to send: [problem], cleared: [text]). A problem is sent once it lasted DELAY_S; its end once sent."""
        keys = set(p['key'] for p in problems)
        for k in list(self.since):
            if k not in keys:
                del self.since[k]
        send = []
        for p in problems:
            first = self.since.setdefault(p['key'], now)
            if p['key'] not in self.sent and now - first >= DELAY_S:
                self.sent[p['key']] = p['text']
                send.append(p)
        cleared = [self.sent.pop(k) for k in list(self.sent) if k not in keys]
        return send, cleared
