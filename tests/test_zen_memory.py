"""Run Zen memory setup in a disposable HOME without launching a browser."""
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

PRESET = Path(__file__).resolve().parents[1] / 'services/optional/zen-memory'
BLOCK = (PRESET / 'user.js').read_bytes()


class ZenMemoryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = {'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / 'custom config'),
                    'XDG_STATE_HOME': str(self.home / 'state'), 'LANG': 'C.UTF-8'}
        self.zen = Path(self.env['XDG_CONFIG_HOME']) / 'zen'
        self.profile = self.zen / 'sample profile'
        self.profile.mkdir(parents=True)
        self.registry = self.zen / 'profiles.ini'
        self.registry.write_text('[Profile0]\nIsRelative=1\nPath=sample profile\n')
        self.user = self.profile / 'user.js'
        self.prefs = self.profile / 'prefs.js'
        self.backups = self.home / 'state/dotfiles/zen-memory'

    def command(self, *args, success=True):
        result = subprocess.run([sys.executable, '-B', PRESET / 'manage.py', *args],
                                env=self.env, cwd=self.home, text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_roundtrip_preserves_content_mode_and_subsequent_changes(self):
        old = b'// local\r\nuser_pref("custom.value", 100);'
        self.user.write_bytes(old)
        self.user.chmod(0o640)
        self.prefs.write_bytes(old)
        self.command('plan')
        self.command('check', success=False)
        self.assertFalse(self.backups.exists())
        self.command('apply')
        inode = self.user.stat().st_ino
        self.command('apply')
        self.command('check')
        self.assertEqual(self.user.stat().st_ino, inode)
        self.assertEqual(stat.S_IMODE(self.user.stat().st_mode), 0o640)
        self.assertEqual(self.user.read_bytes(), old + b'\n' + BLOCK)
        self.assertEqual([p.read_bytes() for p in self.backups.glob('*/user.js')], [old])
        self.user.write_bytes(self.user.read_bytes() + b'\n// added later\n')
        self.command('rollback')
        self.command('rollback')
        self.assertEqual(self.user.read_bytes(), old + b'\n// added later\n')
        self.assertEqual(self.prefs.read_bytes(), old)

    def test_missing_and_empty_files_are_distinct(self):
        self.command('apply')
        self.assertEqual(self.user.read_bytes(), BLOCK)
        self.assertEqual(BLOCK.count(b'user_pref('), 3)
        self.command('rollback')
        self.assertFalse(self.user.exists())
        self.user.touch()
        self.command('apply')
        self.command('rollback')
        self.assertEqual(self.user.read_bytes(), b'')
        self.assertFalse(self.prefs.exists())

    def test_multiple_profiles_require_explicit_registered_path(self):
        second = self.home / '.zen' / 'alternate'
        second.mkdir(parents=True)
        (second.parent / 'profiles.ini').write_text(f'[Profile1]\nIsRelative=0\nPath={second}\n')
        self.command('apply', success=False)
        self.command('apply', '--profile', self.home, success=False)
        self.command('apply', '--profile', second)
        self.assertEqual((second / 'user.js').read_bytes(), BLOCK)
        self.assertFalse(self.user.exists())
        self.assertFalse((self.home / 'user.js').exists())

    def test_existing_settings_and_edited_blocks_stop_before_writing(self):
        self.prefs.write_bytes(b'user_pref("browser.low_commit_space_threshold_percent", 2);\n')
        self.command('apply', success=False)
        self.assertFalse(self.user.exists())
        self.prefs.unlink()
        for data in [b'user_pref("browser.tabs.unloadOnLowMemory", false);',
                     BLOCK + BLOCK, BLOCK.replace(b'1800000', b'3600000')]:
            self.user.write_bytes(data)
            self.command('apply', success=False)
            self.command('rollback', success=False)
            self.assertEqual(self.user.read_bytes(), data)
        self.assertFalse(self.backups.exists())

    def test_reject_links_and_registry_escape(self):
        local = self.home / 'local'
        local.write_bytes(b'local')
        self.user.symlink_to(local)
        self.command('apply', success=False)
        self.assertEqual(local.read_bytes(), b'local')
        self.registry.write_text('[Profile0]\nPath=../..\n')
        self.command('apply', success=False)
        self.assertFalse((self.home / 'user.js').exists())
        self.assertFalse(self.backups.exists())
