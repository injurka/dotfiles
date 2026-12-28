"""Offline checks for the per-user recorder. Never contact the real systemd or IPC."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / 'services/optional/freeze-watch'


class Recorder(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.watch = runpy.run_path(str(ROOT / 'freeze-watch'))
        self.scope = self.watch['watch'].__globals__
        self.scope['STATE'] = self.home/'events'

    def test_thresholds(self):
        row = dict(interval_ms=1000, hypr_ms=.15, memory_psi_ms=0, cpu_psi_ms=0, io_psi_ms=0)
        self.assertEqual(self.watch['triggers'](row), [])
        for field, value, reason in [('hypr_ms', 250, 'ipc'), ('hypr_ms', 'timeout', 'timeout'),
                                     ('interval_ms', 1750, 'scheduling'), ('memory_psi_ms', 150, 'memory'),
                                     ('cpu_psi_ms', 650, 'cpu'), ('io_psi_ms', 250, 'io')]:
            self.assertEqual(self.watch['triggers']({**row, field: value}), [reason])

    def test_rotation_and_access(self):
        for i in range(30):
            self.watch['save']({'index': i})
        files = self.watch['reports']()
        self.assertEqual([json.loads(p.read_bytes())['index'] for p in files], list(range(29, 5, -1)))
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in files))
        self.assertEqual(self.scope['STATE'].stat().st_mode & 0o777, 0o700)
        with self.assertRaises(ValueError):
            self.watch['save']({'note': 'x' * 65536})

    def test_kernel_only_records_categories(self):
        event = json.dumps({'MESSAGE': 'GPU reset private message', '__REALTIME_TIMESTAMP': '123000'})
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, stdout=event)):
            self.assertEqual(self.watch['kernel'](), [[123, 'gpu']])
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, stdout='')):
            self.assertEqual(self.watch['kernel'](), [])

    def test_pressure_does_not_hide_desktop_timeout(self):
        saved = []
        clock = iter(range(12))
        delays = iter([.1, 'timeout', 'timeout', 45, 30, 30, 'timeout', 'timeout', 15, 15, 15])

        def sample(*_):
            t = next(clock)
            return dict(ts=str(t), t=t, boot=t + 500*(t >= 9), total=t*1000, idle=t*700,
                        io=400000*t, cpu=0, memory=0, avail=1000, swap=12)

        self.scope.update(live_socket=lambda: ('socket', 7), sample=sample, hardware=lambda: (),
                          proc_table=lambda: (0, {}), save=saved.append, kernel=lambda: [],
                          processes=lambda *_: {}, probe=lambda _: next(delays))
        with patch('time.sleep'), patch('signal.signal'), self.assertRaises(StopIteration):
            self.watch['watch']()
        self.assertEqual([e['reason'] for e in saved], [['io'], ['timeout', 'io']])


class Install(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.home/'config'
        self.enterContext(patch.dict(os.environ, XDG_CONFIG_HOME=str(self.config)))
        self.run = self.enterContext(patch('subprocess.run'))
        self.manage = runpy.run_path(str(ROOT/'manage.py'))['manage']
        self.binary = self.home/'.local/bin/freeze-watch'

    def test_plan_install_check_repeat_and_remove(self):
        self.assertEqual(self.manage('plan', self.home), 0)
        self.assertFalse(any(self.home.iterdir()))
        self.assertEqual(self.manage('install', self.home), 0)
        self.assertTrue(os.access(self.binary, os.X_OK))
        unit = self.config/'systemd/user/freeze-watch.service'
        self.assertEqual(unit.read_bytes(), (ROOT/'freeze-watch.service').read_bytes())
        stamp = self.binary.stat().st_mtime_ns
        self.assertEqual(self.manage('install', self.home), 0)
        self.assertEqual(self.binary.stat().st_mtime_ns, stamp)
        self.assertEqual(self.manage('check', self.home), 0)
        report = self.home/'.local/state/freeze-watch/event-0.json'
        report.write_text('{}')
        self.assertEqual(self.manage('remove', self.home), 0)
        self.assertFalse(unit.exists() or self.binary.exists())
        self.assertTrue(report.exists())

    def test_local_changes_and_symlinks_are_untouched(self):
        self.binary.parent.mkdir(parents=True)
        self.binary.write_text('custom')
        for action in ('install', 'remove'):
            with self.assertRaises(SystemExit):
                self.manage(action, self.home)
        self.assertEqual(self.binary.read_text(), 'custom')
        self.binary.unlink()
        self.binary.symlink_to(ROOT/'freeze-watch')
        with self.assertRaises(SystemExit):
            self.manage('install', self.home)
        self.run.assert_not_called()

    def test_invalid_unit_rolls_back_new_files(self):
        self.run.side_effect = subprocess.CalledProcessError(1, 'verify')
        with self.assertRaises(subprocess.CalledProcessError):
            self.manage('install', self.home)
        self.assertFalse(self.binary.exists())
        self.assertFalse((self.config/'systemd/user/freeze-watch.service').exists())
