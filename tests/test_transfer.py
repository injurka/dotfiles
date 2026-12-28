"""Exercise the actual end-4 config transfer in a disposable HOME."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

END4 = Path(__file__).resolve().parents[1]/'end4'


@unittest.skipIf(os.getuid() == 0, 'Установщик запускается обычным пользователем')
class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = tmp/'new home'
        self.home.mkdir()
        self.ii = self.home/'.config/quickshell/ii'
        self.external = tmp/'external'
        self.external.mkdir()
        # Keep personal fontconfig caches and installed packages out of the test.
        for name, output in [('fc-cache', ''), ('fc-match', 'Maple Mono')]:
            path = tmp/name
            path.write_text(f'#!/bin/sh\necho "{output}"\n')
            path.chmod(0o700)
        self.env = dict(HOME=str(self.home), PATH=f"{tmp}:{os.environ['PATH']}",
                        PYTHONDONTWRITEBYTECODE="1", LANG="C.UTF-8")

    def install(self):
        return subprocess.run([END4/'install.sh', '--configs-only', '--monitor-scale', '1.25'],
                              cwd=self.home, env=self.env, text=True, capture_output=True)

    def test_skip_archives_and_bytecode_preserve_local_content_and_links(self):
        archive = self.ii/'scripts/calendar/backups/20261012-203352-ui/AgendaWindow.qml'
        archive.parent.mkdir(parents=True)
        local = b'local copy /home/injurka -- do not rewrite'
        archive.write_bytes(local)
        agenda = self.home/'.local/state/ii/agenda.json'
        agenda.parent.mkdir(parents=True)
        agenda.write_text('local events')
        for _ in range(2):
            proc = self.install()
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(archive.read_bytes(), local)
            self.assertEqual(list(self.ii.rglob('backups')), [archive.parent.parent])
            self.assertFalse(list(self.ii.rglob('*.pyc')))
            self.assertFalse(list(self.ii.rglob('__pycache__')))
            self.assertEqual(agenda.read_text(), 'local events')
            self.assertTrue((self.ii/'scripts/waywallen.sh').stat().st_mode & 0o111)
            self.assertTrue((self.home/'.local/lib/waywallen-0.7.1-hyprland/hyprctl').stat().st_mode & 0o111)
            self.assertTrue((self.ii/'assets/icons/google-gemini-symbolic.svg').is_symlink())
            self.assertTrue((self.ii/'assets/icons/google-gemini-symbolic.svg').is_file())
            self.assertIn('scale = 1.25', (self.home/'.config/hypr/monitors.lua').read_text())
            self.assertTrue((self.home/'.local/bin/start-end4-hyprland').stat().st_mode & 0o111)
            settings = json.loads((self.home/'.config/vicinae/config.json').read_text())
            excluded = settings['providers']['files']['preferences']['excludedIndexingPaths']
            self.assertIn(str(self.home/'.local/share/Steam/appcache'), excluded)
            self.assertTrue(all(Path(item).is_relative_to(self.home) for item in excluded))
            for name in ('Documents', 'work', 'my', '.codex/worktrees', '.local/share/Steam/userdata'):
                self.assertFalse(any((self.home/name).is_relative_to(item) for item in excluded))
            if all(os.access('/usr/bin/'+exe, os.X_OK) for exe in ('rg', 'nice', 'ionice')):
                wrapper = self.home/'.local/bin/rg'
                self.assertTrue(os.access(wrapper, os.X_OK))
                result = subprocess.run([wrapper, '-F', '--', 'a b'], input='a b\nc\n',
                                        capture_output=True, text=True, env=self.env)
                self.assertEqual((result.returncode, result.stdout), (0, 'a b\n'))
        backups = list((self.home/'.local/state/end4-transfer-backups').iterdir())
        self.assertEqual(len(backups), 2)
        for backup in backups:
            self.assertEqual((backup/archive.relative_to(self.home)).read_bytes(), local)

    def test_existing_rg_is_preserved(self):
        wrapper = self.home/'.local/bin/rg'
        wrapper.parent.mkdir(parents=True)
        wrapper.write_text('custom local rg')
        proc = self.install()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(wrapper.read_text(), 'custom local rg')

    def test_filter_and_adaptation_use_only_snapshot_files(self):
        source = self.external/'config'
        source.mkdir()
        (source/'text').write_text('path=/old/user/file')
        (source/'binary').write_bytes(b'/old/user/\x00data')
        for file in ('settings.bak', 'main.qml~', 'test.pyc', '.env', '.env.local'):
            (source/file).write_text('not portable')
        target = self.home/'config'
        target.mkdir()
        (target/'.env.local').write_text('local /old/user')
        command = [sys.executable, END4/'snapshot.py', self.external, self.home, '/old/user', 'config']
        subprocess.run(command, env=self.env, cwd=self.home, check=True)
        self.assertEqual(list(target.iterdir()), [target/'.env.local'])
        subprocess.run([*command, '--apply'], env=self.env, cwd=self.home, check=True)
        self.assertEqual({p.name for p in target.iterdir()}, {'text', 'binary', '.env.local'})
        self.assertEqual((source/'text').read_text(), 'path=/old/user/file')
        self.assertEqual((target/'text').read_text(), f'path={self.home}/file')
        self.assertEqual((target/'binary').read_bytes(), b'/old/user/\x00data')
        self.assertEqual((target/'.env.local').read_text(), 'local /old/user')

    def test_stop_before_writing_through_linked_directory(self):
        self.ii.mkdir(parents=True)
        (self.ii/'scripts').symlink_to(self.external)
        proc = self.install()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn('symlink', proc.stderr)
        self.assertFalse(list(self.external.iterdir()))
        self.assertFalse((self.home/'.config/hypr').exists())
        self.assertFalse((self.home/'.local/state/end4-transfer-backups').exists())
