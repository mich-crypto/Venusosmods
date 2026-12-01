"""
Photos from the dashboard phone's front camera: the alarm (motion while armed) and "Take photo".

The Van Display app watches with the front camera while the alarm is armed and sends a JPEG on
movement; on request (a button on the dashboard) it sends one at once. This store keeps the last
photos on the Pi (state/camera/), the armed switch, and the pending request. Pure Python, no D-Bus.
"""

import json
import os
import re
import time

KEEP = 40                       # photos kept on the Pi (about 3 MB)
MAX_BYTES = 900 * 1024          # one photo (the page server takes 1 MB per request)
REQUEST_TIMEOUT_S = 120         # a "Take photo" nobody answers is dropped after this
REASONS = ('motion', 'request')
ID_RE = re.compile(r'^\d{8}-\d{6}-\d{3}-(motion|request)$')


class CameraStore(object):
    def __init__(self, folder, clock=time.time):
        self.folder = folder
        self.clock = clock
        self.request = None                 # (id, time) of a "Take photo" not answered yet
        self.state_file = os.path.join(folder, 'alarm.json')
        try:
            with open(self.state_file) as f:
                self.armed = bool(json.load(f).get('armed'))
        except (OSError, ValueError):
            self.armed = False

    # ---------------------------------------------------------- armed
    def set_armed(self, armed):
        self.armed = bool(armed)
        os.makedirs(self.folder, exist_ok=True)
        tmp = self.state_file + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'armed': self.armed, 'since': int(self.clock())}, f)
        os.replace(tmp, self.state_file)

    # ---------------------------------------------------------- "Take photo"
    def ask(self):
        """A new request for the phone; returns its id."""
        rid = str(int(self.clock() * 1000))
        self.request = (rid, self.clock())
        return rid

    def pending(self):
        if self.request and self.clock() - self.request[1] > REQUEST_TIMEOUT_S:
            self.request = None
        return self.request[0] if self.request else None

    # ---------------------------------------------------------- photos
    @staticmethod
    def is_jpeg(data):
        return len(data) > 200 and data[:3] == b'\xff\xd8\xff' and data.rstrip(b'\0')[-2:] == b'\xff\xd9'

    def add(self, data, reason, request_id=None):
        """Store one photo. Returns (photo id, error)."""
        if reason not in REASONS:
            return None, 'reason must be motion or request'
        if len(data) > MAX_BYTES:
            return None, 'photo too large'
        if not self.is_jpeg(data):
            return None, 'not a JPEG photo'
        os.makedirs(self.folder, exist_ok=True)
        now = self.clock()
        stamp, ms = time.strftime('%Y%m%d-%H%M%S', time.localtime(now)), int(now * 1000) % 1000
        pid = '%s-%03d-%s' % (stamp, ms, reason)
        while os.path.exists(self.path(pid)) and ms < 999:          # two photos in one millisecond: both kept
            ms += 1
            pid = '%s-%03d-%s' % (stamp, ms, reason)
        tmp = os.path.join(self.folder, pid + '.tmp')
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, self.path(pid))
        if reason == 'request' and self.request and request_id == self.request[0]:
            self.request = None
        self._trim()
        return pid, None

    def path(self, pid):
        return os.path.join(self.folder, pid + '.jpg')

    def photos(self):
        """Newest first: [{'id', 'time', 'reason'}]."""
        try:
            names = os.listdir(self.folder)
        except OSError:
            return []
        out = []
        for name in sorted(names, reverse=True):
            pid = name[:-4]
            if name.endswith('.jpg') and ID_RE.match(pid):
                try:
                    t = os.path.getmtime(os.path.join(self.folder, name))
                except OSError:
                    continue
                out.append({'id': pid, 'time': int(t), 'reason': pid.rsplit('-', 1)[1]})
        return out

    def read(self, pid):
        """The JPEG bytes of a photo, or None (also for a bad id: no path tricks)."""
        if not ID_RE.match(pid or ''):
            return None
        try:
            with open(self.path(pid), 'rb') as f:
                return f.read()
        except OSError:
            return None

    def _trim(self):
        for p in self.photos()[KEEP:]:
            try:
                os.remove(self.path(p['id']))
            except OSError:
                pass

    def summary(self):
        latest = self.photos()[:1]
        return {'armed': self.armed, 'request': self.pending(), 'latest': latest[0] if latest else None}
