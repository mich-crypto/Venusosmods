"""
routes_maint.py: the previous version kept at each update, and the backup of every setting.
"""

import json
import urllib.parse
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'data', 'shared_drivers'))

import fakes  # noqa: E402,F401
import routes_maint as rm  # noqa: E402
from test_web_ui import AppTestCase, CSRF, basic, body_of  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


class PreviousVersion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.code = os.path.join(self.tmp, 'shared_drivers')
        self.init = os.path.join(self.tmp, 'etc', 'init.d')
        write(os.path.join(self.code, 'web_ui.py'), "VERSION = '2.40.1'\n")
        write(os.path.join(self.code, 'web', 'index.html'), '<html>')
        write(os.path.join(self.code, '.version'), 'a' * 40 + '\n')
        write(os.path.join(self.code, 'config.ini'), '[web]\npin = 123456\n')
        write(os.path.join(self.code, 'config.ini.pre-update'), 'x')
        write(os.path.join(self.code, 'state', 'starlink.json'), '{}')
        write(os.path.join(self.code, '__pycache__', 'x.pyc'), 'x')
        write(os.path.join(self.init, 'web_ui', 'run'), '#!/bin/sh\n')
        self.prev = os.path.join(self.tmp, 'venusosmods-previous')

    def test_only_code_is_saved(self):
        self.assertIsNone(rm.previous_info(self.prev))
        self.assertEqual(rm.save_previous(self.code, self.init, self.prev, now=100), '2.40.1')
        saved = sorted(os.listdir(os.path.join(self.prev, 'shared_drivers')))
        self.assertEqual(saved, ['.version', 'web', 'web_ui.py'])          # no settings, history or caches
        self.assertTrue(os.path.isfile(os.path.join(self.prev, 'init.d', 'web_ui', 'run')))
        self.assertEqual(rm.previous_info(self.prev), {'version': '2.40.1', 'sha': 'a' * 40, 'time': 100})

    def test_supervise_fifos_do_not_freeze_the_save(self):
        """On a real Pi every service folder has supervise/ok and supervise/control: named pipes. Opening one to
        copy it waited forever: the page froze on Update, before update.sh started, until a reboot."""
        sup = os.path.join(self.init, 'web_ui', 'supervise')
        os.makedirs(sup)
        os.mkfifo(os.path.join(sup, 'ok'))
        os.mkfifo(os.path.join(sup, 'control'))
        os.mkfifo(os.path.join(self.init, 'web_ui', 'stray_fifo'))
        import subprocess
        code = ('import sys; sys.path[:0] = %r; import fakes, routes_maint as rm; print(rm.save_previous(%r, %r, %r))'
                % ([HERE, os.path.join(HERE, '..', 'data', 'shared_drivers')], self.code, self.init, self.prev))
        p = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=20)   # hangs = fails
        self.assertEqual(p.stdout.strip(), '2.40.1', p.stderr)
        self.assertEqual(sorted(os.listdir(os.path.join(self.prev, 'init.d', 'web_ui'))), ['run'])

    def test_a_new_save_replaces_the_old(self):
        rm.save_previous(self.code, self.init, self.prev)
        write(os.path.join(self.code, 'web_ui.py'), "VERSION = '2.41.0'\n")
        rm.save_previous(self.code, self.init, self.prev)
        self.assertEqual(rm.previous_info(self.prev)['version'], '2.41.0')
        self.assertFalse(os.path.exists(self.prev + '.new'))


class BackupCheck(unittest.TestCase):
    def test_good_backup(self):
        b = rm.make_backup({'config.ini': '[web]\npin = 123456\n', 'state/truma_schedules.json': '[]',
                            'state/microsensor_a1b2c3.json': '{"key": "x"}', 'state/dashboard_style': 'dark\n'}, '2.33.0')
        files, err = rm.check_backup(json.loads(json.dumps(b)))
        self.assertIsNone(err)
        self.assertEqual(len(files), 4)

    def test_bad_backups(self):
        ok = {'config.ini': '[web]\n'}
        for obj, why in [({'files': ok}, 'not a Venus OS mods backup'),
                         (rm.make_backup({}, 'x'), 'no config.ini'),
                         (rm.make_backup(dict(ok, **{'state/../../etc/passwd': 'x'}), 'x'), 'unknown file'),
                         (rm.make_backup(dict(ok, **{'state/starlink.json': '{}'}), 'x'), 'unknown file'),   # history
                         (rm.make_backup(dict(ok, **{'state/security.json': '{nope'}), 'x'), 'not valid'),
                         (rm.make_backup({'config.ini': 'no section line\n'}, 'x'), 'not valid')]:
            files, err = rm.check_backup(obj)
            self.assertIsNone(files)
            self.assertIn(why, err)

    def test_state_files_kept(self):
        self.assertTrue(rm.state_file_kept('microsensor_a1b2c3.json'))
        self.assertFalse(rm.state_file_kept('microsensor_a1b2c3_hist.json'))
        self.assertFalse(rm.state_file_kept('starlink.json'))
        self.assertFalse(rm.state_file_kept('truma_schedules.json.bak'))


class BackupRoutes(AppTestCase):
    def test_download_and_restore(self):
        state = os.path.join(self.tmp, 'state')
        write(os.path.join(state, 'truma_schedules.json'), '[{"on": "07:00"}]')
        write(os.path.join(state, 'starlink.json'), '{"big": "history"}')
        self.assertEqual(self.get('/api/backup', auth=False).status, 401)
        r = self.get('/api/backup')
        self.assertEqual(r.status, 200)
        self.assertIn('attachment', r.headers['Content-Disposition'])
        backup = json.loads(r.body)
        self.assertEqual(sorted(backup['files']), ['config.ini', 'serialbattery/config.ini', 'state/truma_schedules.json']
                         if os.path.isfile(os.path.join(self.sb, 'config.ini')) else ['config.ini', 'state/truma_schedules.json'])
        # change things, then restore
        original = self.config_text()
        write(self.config, original.replace('[web]', '[web]\nweather = no'))
        write(os.path.join(state, 'truma_schedules.json'), '[]')
        self.assertEqual(self.post('/api/restore', {'backup': json.dumps(backup)}, csrf=False).status, 403)
        r = self.post('/api/restore', {'backup': urllib.parse.quote(json.dumps(backup))})
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual(self.config_text(), original)
        with open(os.path.join(state, 'truma_schedules.json')) as f:
            self.assertEqual(f.read(), '[{"on": "07:00"}]')
        with open(os.path.join(state, 'before-restore.json')) as f:
            self.assertIn('weather = no', json.load(f)['files']['config.ini'])       # the settings before the restore
        self.assertEqual(self.post('/api/restore', {'backup': '{"nope": 1}'}).status, 400)

    def test_rollback_needs_a_saved_version(self):
        app = self.app
        app.previous_dir = os.path.join(self.tmp, 'prev')
        r = self.post('/api/update_rollback', {})
        self.assertEqual(r.status, 409)
        self.assertIn('no previous version', body_of(r)['error'])
        self.assertIsNone(body_of(self.get('/api/update_check'))['previous'])

    def test_update_script_runs_from_a_copy_and_logs_where_a_reboot_keeps_it(self):
        app = self.app
        script = os.path.join(self.tmp, 'update.sh')
        write(script, 'echo "Update finished"\n')
        proc = app.run_maint_script(script)
        proc.wait()
        self.assertEqual(proc.args[1], '/tmp/venusosmods-update.sh')        # not the file it replaces
        self.assertTrue(app.UPDATE_LOG.startswith(app.state_dir))
        with open(app.UPDATE_LOG) as f:
            self.assertIn('Update finished', f.read())

    def test_update_button_answers_at_once_and_starts_right_after(self):
        """The page must not wait for the copy of the running version: it follows the log at once."""
        from unittest import mock
        import web_ui
        app = self.app
        later, started = [], []
        app.keep_previous = lambda: started.append('copy')
        app.run_maint_script = lambda script: started.append('run') or mock.Mock(poll=lambda: None)
        with mock.patch.object(web_ui.GLib, 'timeout_add', side_effect=lambda ms, fn, *a: later.append((fn, a))):
            r = self.post('/api/update_run', {})
        self.assertEqual(r.status, 200, r.body)
        self.assertEqual(started, [])                                       # nothing slow before the answer
        self.assertTrue(body_of(self.get('/api/update_log'))['running'])    # the page sees it running already
        self.assertEqual(self.post('/api/update_run', {}).status, 409)
        fn, a = later[0]
        fn(*a)
        self.assertEqual(started, ['copy', 'run'])
        self.assertTrue(app.update_running())

    def test_the_last_three_update_logs_are_kept(self):
        app = self.app
        for n in range(4):
            script = os.path.join(self.tmp, 'update.sh')
            write(script, 'echo "run %d"\n' % n)
            app.run_maint_script(script).wait()
        logs = sorted(f for f in os.listdir(app.state_dir) if f.startswith('update.log'))
        self.assertEqual(logs, ['update.log', 'update.log.1', 'update.log.2'])
        for name, n in (('update.log', 3), ('update.log.1', 2), ('update.log.2', 1)):
            with open(os.path.join(app.state_dir, name)) as f:
                self.assertIn('run %d' % n, f.read())

    def test_update_and_rollback_end_by_checking_the_page_answers(self):
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'shared_drivers')
        for name in ('update.sh', 'rollback.sh'):
            with open(os.path.join(here, name)) as f:
                last = f.read().rstrip().splitlines()[-1]
            self.assertEqual(last, '[ -f /data/shared_drivers/after_update.sh ] && sh /data/shared_drivers/after_update.sh || true')


if __name__ == '__main__':
    unittest.main()
