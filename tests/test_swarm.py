"""Exercise profile planning and recovery without loading the real Hermes runtime."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills'))
import swarm


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(swarm, 'PROFILE', self.profile))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.backups = self.profile/'backups'
        self.files = swarm.targets()
        self.keys = list(self.files)
        self.before = {**self.files, 'SOUL.md': swarm.SOUL.encode(),
                       'config.yaml': swarm.yaml.safe_dump({'skills': {'disabled': sorted(swarm.DISABLED)}}).encode()}

    def test_reports_all_conflicts_without_writing(self):
        for key in self.keys[:2]:
            self.before[key] = b'local edit'
        self.before['SOUL.md'] += b'\n<!-- dotfiles:engineering -->'
        changes, conflicts = swarm.plan(self.before)
        self.assertEqual(set(conflicts), {*self.keys[:2], 'SOUL.md'})
        self.assertFalse(changes)
        self.assertFalse(list(self.profile.iterdir()))

    def test_append_preserves_profile_settings(self):
        changes, conflicts = swarm.plan({**self.before, 'SOUL.md': b'local',
                                         'config.yaml': b'skills:\n  disabled: [local]\nother: true\n'})
        self.assertFalse(conflicts)
        self.assertTrue(changes['SOUL.md'].startswith(b'local\n'))
        self.assertIn('local', changes['config.yaml']['skills']['disabled'])
        self.assertTrue(changes['config.yaml']['other'])

    def test_rollback_leaves_untouched_config_alone(self):
        key = self.keys[0]
        self.before[key] = None
        changes, conflicts = swarm.plan(self.before)
        self.assertFalse(conflicts)
        with patch.object(swarm, 'verify'):
            swarm.apply(changes, self.before, self.backups)
        backup, = self.backups.iterdir()
        self.assertFalse((backup/'config.yaml').exists())
        self.assertFalse((backup/'SOUL.md').exists())
        swarm.rollback(backup, {**self.before, **changes, 'config.yaml': b'changed later'})
        self.assertFalse((self.profile/key).exists())

    def test_failed_runtime_check_restores_original(self):
        key = self.keys[0]
        swarm.write(self.profile/key, b'previous')
        with patch.object(swarm, 'verify', side_effect=RuntimeError('failed')):
            with self.assertRaises(RuntimeError):
                swarm.apply({key: b'new'}, {key: b'previous'}, self.backups)
        self.assertEqual((self.profile/key).read_bytes(), b'previous')

    def test_concurrent_update_survives_failed_apply(self):
        first, second = self.keys[:2]
        swarm.write(self.profile/second, b'concurrent')
        with self.assertRaises(RuntimeError):
            swarm.apply({first: b'new', second: b'new'}, {first: None, second: None}, self.backups)
        self.assertFalse((self.profile/first).exists())
        self.assertEqual((self.profile/second).read_bytes(), b'concurrent')

    def test_refuses_redirected_backup_before_writing(self):
        with tempfile.TemporaryDirectory() as external:
            self.backups.symlink_to(external)
            key = self.keys[0]
            with patch.object(swarm, 'verify'):
                with self.assertRaises(SystemExit):
                    swarm.apply({key: b'new'}, {key: None}, self.backups)
            self.assertFalse((self.profile/key).exists())
            self.assertFalse(list(Path(external).iterdir()))

    def test_rollback_stops_before_changing_any_file_if_one_was_edited(self):
        first, second = self.keys[:2]
        original = {first: b'first version', second: b'second version'}
        for name, value in original.items():
            swarm.write(self.profile/name, value)
        with patch.object(swarm, 'verify'):
            swarm.apply({first: b'one', second: b'two'}, original, self.backups)
        backup, = self.backups.iterdir()
        swarm.write(self.profile/second, b'later edit')
        with self.assertRaises(SystemExit):
            swarm.rollback(backup, {first: b'one', second: b'later edit'})
        self.assertEqual((self.profile/first).read_bytes(), b'one')
        self.assertEqual((self.profile/second).read_bytes(), b'later edit')

    def test_refuses_link_outside_profile(self):
        with tempfile.TemporaryDirectory() as external:
            (self.profile/'skills').symlink_to(external)
            with self.assertRaises(SystemExit):
                swarm.content(self.profile/self.keys[0])
