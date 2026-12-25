"""
The mods page's care routes: the previous version (kept at each update, one tap back), and the backup of every
setting in one file (download, restore).

A mixin of web_ui.App: the methods use the App's state (self.driver_config, self.state_dir, ...).
ROUTES maps "METHOD /path" to a method name; web_ui.App.handle looks routes up here after its own.
Pure helpers (no D-Bus) are module functions with a test in tests/test_routes_maint.py.
"""

import json
import logging
import os
import re
import time

from gi.repository import GLib

import config_tools as ct
import health
from web_core import Response, jsonr

log = logging.getLogger('web_ui')

ROUTES = {
    'POST /api/update_rollback': 'api_update_rollback',
    'GET /api/backup': 'api_backup',
    'POST /api/restore': 'api_restore',
    'GET /api/health': 'api_health',
}

HERE = os.path.dirname(os.path.abspath(__file__))
BACKUP_FORMAT = 1

# ------------------------------------------------------------------ the previous version

# what is not code: kept in place when the code is saved or put back
NOT_CODE = ('state', '__pycache__', 'config.ini')


def is_code(name):
    """A file or folder of /data/shared_drivers that belongs to the version (not settings, history or caches)."""
    return not (name in NOT_CODE or name.startswith('config.ini') or name.endswith(('.log', '.tmp', '.pyc')))


def version_of(code_dir):
    """VERSION of the web_ui.py in code_dir, or None."""
    try:
        with open(os.path.join(code_dir, 'web_ui.py'), encoding='utf-8', errors='replace') as f:
            m = re.search(r"^VERSION = '([^']+)'", f.read(), re.M)
            return m.group(1) if m else None
    except OSError:
        return None


def remove_tree(path):
    """rm -rf in plain Python (Venus OS's Python may lack shutil)."""
    if not os.path.lexists(path):
        return
    if os.path.isfile(path) or os.path.islink(path):
        os.remove(path)
        return
    for root, dirs, files in os.walk(path, topdown=False):
        for name in files:
            os.remove(os.path.join(root, name))
        for name in dirs:
            p = os.path.join(root, name)
            os.remove(p) if os.path.islink(p) else os.rmdir(p)
    os.rmdir(path)


def copy_file(src, dst):
    with open(src, 'rb') as a, open(dst, 'wb') as b:
        while True:
            chunk = a.read(65536)
            if not chunk:
                break
            b.write(chunk)
    st = os.stat(src)
    os.chmod(dst, st.st_mode & 0o7777)
    os.utime(dst, (st.st_atime, st.st_mtime))


# daemontools' runtime folder in every service folder: its "ok" and "control" are named pipes (FIFOs). Opening one
# to copy it waits forever for a partner: the page froze on "Update" (before update.sh even started) until a reboot.
SKIP_DIRS = ('__pycache__', 'supervise')


def copy_tree(src, dst):
    """cp -rp of the files, folders and links, without caches and daemontools' supervise folders, in plain Python.
    Anything else (named pipes, sockets, devices) is skipped: open() on a FIFO would block the page for good."""
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        if name in SKIP_DIRS or name.endswith('.pyc'):
            continue
        s, d = os.path.join(src, name), os.path.join(dst, name)
        if os.path.islink(s):
            os.symlink(os.readlink(s), d)
        elif os.path.isdir(s):
            copy_tree(s, d)
        elif os.path.isfile(s):                   # a regular file only: not a FIFO, socket or device
            copy_file(s, d)


def save_previous(code_dir, init_dir, prev_dir, now=None):
    """Copy the running code (and its service folders) to prev_dir, replacing an older copy. The copy goes to a
    new folder first, so a failed copy never leaves half a version behind. Returns the saved version."""
    tmp = prev_dir + '.new'
    remove_tree(tmp)
    os.makedirs(os.path.join(tmp, 'shared_drivers'))
    for name in os.listdir(code_dir):
        if not is_code(name):
            continue
        src, dst = os.path.join(code_dir, name), os.path.join(tmp, 'shared_drivers', name)
        if os.path.isdir(src):
            copy_tree(src, dst)
        else:
            copy_file(src, dst)
    if init_dir and os.path.isdir(init_dir):
        copy_tree(init_dir, os.path.join(tmp, 'init.d'))
    version = version_of(code_dir)
    sha = ''
    try:
        with open(os.path.join(code_dir, '.version')) as f:
            sha = f.read().strip()[:40]
    except OSError:
        pass
    with open(os.path.join(tmp, 'saved.json'), 'w') as f:
        json.dump({'version': version, 'sha': sha, 'time': now or time.time()}, f)
    remove_tree(prev_dir)
    os.rename(tmp, prev_dir)
    return version


def previous_info(prev_dir):
    """{'version', 'sha', 'time'} of the saved previous version, or None."""
    try:
        with open(os.path.join(prev_dir, 'saved.json')) as f:
            info = json.load(f)
    except (OSError, ValueError):
        return None
    if not os.path.isfile(os.path.join(prev_dir, 'shared_drivers', 'web_ui.py')):
        return None
    return {'version': info.get('version'), 'sha': info.get('sha') or '', 'time': info.get('time')}


# ------------------------------------------------------------------ backup of the settings

def state_file_kept(name):
    """The files in state/ that are settings (pairings, schedules, alarm, rules), not history or caches."""
    if name.endswith(('_hist.json', '.tmp')):
        return False
    return name in ('truma_schedules.json', 'security.json', 'phone_ble.json', 'microsensors_seen.json',
                    'dashboard_style', 'rules.json', 'health.json') or bool(re.match(r'^microsensor_[0-9a-f]{4,16}\.json$', name))


def make_backup(files, version, now=None):
    """The backup file: {'venusosmods_backup': 1, 'version', 'created', 'files': {name: text}}."""
    return {'venusosmods_backup': BACKUP_FORMAT, 'version': version, 'created': now or time.time(), 'files': files}


def check_backup(obj):
    """(files, None) for a backup this version can restore, or (None, reason). Only known names; config files
    must be valid INI; state files valid JSON (dashboard_style: one short word)."""
    if not isinstance(obj, dict) or obj.get('venusosmods_backup') != BACKUP_FORMAT:
        return None, 'this is not a Venus OS mods backup'
    files = obj.get('files')
    if not isinstance(files, dict) or 'config.ini' not in files:
        return None, 'the backup has no config.ini'
    clean = {}
    for name, text in files.items():
        if not isinstance(text, str) or len(text) > 512 * 1024:
            return None, 'the backup is damaged (%s)' % name
        if name in ('config.ini', 'serialbattery/config.ini'):
            problem = ct.check_syntax(text)
            if problem:
                return None, '%s in the backup is not valid: %s' % (name, problem)
        elif name.startswith('state/') and state_file_kept(name[6:]):
            if name != 'state/dashboard_style':
                try:
                    json.loads(text)
                except ValueError:
                    return None, '%s in the backup is not valid' % name
            elif not re.match(r'^[a-z0-9_-]{0,20}\s*$', text):
                return None, '%s in the backup is not valid' % name
        else:
            return None, 'unknown file in the backup: %s' % name[:60]
        clean[name] = text
    return clean, None


class MaintRoutes(object):
    """Mixin for web_ui.App."""
    _health = None             # health.Tracker
    _health_now = None         # the last list of problems
    _started = None

    # ------------------------------------------------ system health

    def health_problems(self, now=None):
        now = now or time.time()
        if self._health is None:
            self._health = health.Tracker()
        if self._started is None:
            self._started = now
        services = self.service_states()
        restarts = self._health.note_services(services, now)
        rssi = {n['name']: n.get('rssi') for n in self.ms_nodes_brief() if n.get('rssi') is not None}
        return health.checks(self.device_list(), services, self.system_status(), self.pi_power(), restarts,
                             now - self._started, rssi)

    def health_tick(self):
        """Timer (60 s): what needs attention; Telegram hears of what lasts 5 minutes, and of its end."""
        try:
            now = time.time()
            if self._health is None:
                self._health = health.Tracker()
            problems = self._health_now = self.health_problems(now)
            before = dict(self._health.sent)                     # key -> text: "back to normal" keeps its kind
            send, cleared = self._health.update(problems, now)
            for p in send:
                text = '⚠️ %s. %s' % (p['text'], p['fix'])
                self._notify_record(text)
                if self.starlink.tg['kinds'].get('health', True):
                    self._notify_send('health:' + p['key'], text, 6 * 3600)
            for t in cleared:
                text = '✅ Back to normal: %s' % t[0].lower() + t[1:]
                self._notify_record(text)
                if self.starlink.tg['kinds'].get('health', True):
                    key = next((k for k, v in before.items() if v == t), t)
                    self._notify_send('health-ok:' + key, text, 0)
        except Exception:                                  # noqa: BLE001 - never stop the timer
            log.exception('health check failed')
        return True

    def api_health(self, req):
        problems = self._health_now if self._health_now is not None and req.query.get('fresh') != '1' else self.health_problems()
        return jsonr({'ok': True, 'problems': problems, 'checked': int(time.time())})

    # ------------------------------------------------ previous version

    def prev_dir(self):
        return getattr(self, 'previous_dir', None) or os.path.join(os.path.dirname(self.code_dir()), 'venusosmods-previous')

    def code_dir(self):
        return getattr(self, 'code_root', None) or HERE

    def keep_previous(self):
        """Before an update: save the running version. A failure is logged; the update goes on."""
        try:
            version = save_previous(self.code_dir(), self.init_dir, self.prev_dir())
            log.info('previous version %s saved in %s', version, self.prev_dir())
            return True
        except OSError as e:
            log.warning('could not save the running version before the update: %s', e)
            return False

    def api_update_rollback(self, req):
        """Go back to the version saved before the last update (rollback.sh copies it back and restarts)."""
        if self.update_running():
            return jsonr({'ok': False, 'error': 'an update is already running'}, 409)
        why = self.update_blocked('mods')
        if why:
            return jsonr({'ok': False, 'error': why}, 409)
        info = previous_info(self.prev_dir())
        if not info:
            return jsonr({'ok': False, 'error': 'no previous version is saved (one is kept from the next update on)'}, 409)
        script = os.path.join(self.code_dir(), 'rollback.sh')
        if not os.path.isfile(script):
            return jsonr({'ok': False, 'error': 'rollback.sh not found'}, 400)
        try:
            self.update_proc = self.run_maint_script(script, self.prev_dir())
        except OSError as e:
            return jsonr({'ok': False, 'error': 'could not start: %s' % e}, 500)
        return jsonr({'ok': True, 'message': 'Going back to %s. The page restarts when it is done.' % (info['version'] or 'the previous version')})

    # ------------------------------------------------ backup and restore

    def backup_sources(self):
        """{name in the backup: path on the Pi} for every settings file that exists now."""
        out = {'config.ini': self.driver_config}
        sb = self.serialbattery_path()
        if sb and os.path.isfile(os.path.join(sb, 'config.ini')):
            out['serialbattery/config.ini'] = os.path.join(sb, 'config.ini')
        try:
            names = sorted(os.listdir(self.state_dir))
        except OSError:
            names = []
        for name in names:
            if state_file_kept(name) and os.path.isfile(os.path.join(self.state_dir, name)):
                out['state/' + name] = os.path.join(self.state_dir, name)
        return out

    def backup_target(self, name):
        if name == 'config.ini':
            return self.driver_config
        if name == 'serialbattery/config.ini':
            sb = self.serialbattery_path()
            return os.path.join(sb, 'config.ini') if sb else None
        return os.path.join(self.state_dir, name[6:])

    def read_backup_files(self):
        files = {}
        for name, path in self.backup_sources().items():
            text = self.read_text(path)
            if text is not None:
                files[name] = text
        return files

    def api_backup(self, req):
        """Every setting in one file to download (it holds the PIN and the Telegram key: keep it private)."""
        from web_ui import VERSION
        body = json.dumps(make_backup(self.read_backup_files(), VERSION), indent=1, sort_keys=True)
        name = 'venusosmods-backup-%s.json' % time.strftime('%Y%m%d-%H%M')
        return Response(200, body, 'application/json; charset=utf-8',
                        {'Content-Disposition': 'attachment; filename="%s"' % name, 'Cache-Control': 'no-store'})

    def api_restore(self, req):
        """Put a backup back: the current settings are saved first (state/before-restore.json), then every file of
        the backup is written and the drivers and this page restart."""
        try:
            obj = json.loads(req.form.get('backup', ''))
        except ValueError:
            return jsonr({'ok': False, 'error': 'this is not a Venus OS mods backup'}, 400)
        files, error = check_backup(obj)
        if error:
            return jsonr({'ok': False, 'error': error}, 400)
        if 'serialbattery/config.ini' in files and not self.serialbattery_path():
            files.pop('serialbattery/config.ini')              # dbus-serialbattery is not installed here
        from web_ui import VERSION
        try:
            os.makedirs(self.state_dir, exist_ok=True)
            with open(os.path.join(self.state_dir, 'before-restore.json'), 'w') as f:
                json.dump(make_backup(self.read_backup_files(), VERSION), f)
            for name, text in sorted(files.items()):
                ct.write_file(self.backup_target(name), text)
            self._restore_sb = 'serialbattery/config.ini' in files
        except OSError as e:
            return jsonr({'ok': False, 'error': 'could not write: %s' % e}, 500)
        log.info('backup restored (%d files, made by %s)', len(files), obj.get('version'))
        GLib.timeout_add(800, self._restart_all)
        return jsonr({'ok': True, 'files': sorted(files), 'from_version': obj.get('version'),
                      'message': 'Restored %d files. The drivers and this page restart now.' % len(files)})

    def _restart_all(self):
        for name in self.init_services():
            if name != 'web_ui':
                self.restart_service(name)
        if getattr(self, '_restore_sb', False) and self.serialbattery_path():
            self.run_restart_script(self.serialbattery_path())
        self.restart_service('web_ui')
        return False
