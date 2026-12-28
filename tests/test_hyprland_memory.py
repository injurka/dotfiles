"""Isolated checks for the optional system policy. No real logins or systemctl."""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'services/optional/hyprland-memory'
SPEC = importlib.util.spec_from_file_location('hyprland_memory', SOURCE / 'manage.py')
manager = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manager)
UID = 2718


class HyprlandMemoryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.object(manager, 'LIB', self.home / 'hyprland-memory-low.py'))
        self.enterContext(patch.object(manager, 'UNITS', self.home))
        self.files = manager.render(UID)
        self.runtime = {'__name__': 'fixture', '__file__': str(manager.LIB)}
        exec(self.files[manager.LIB], self.runtime)
        self.runtime.update(LIB=manager.LIB, UNITS=manager.UNITS, STATE=self.home / 'run',
                            CG=self.home / 'cg', run=self.fake_run)
        self.active = True

    def fake_run(self, command, *args, **kwargs):
        if command == 'loginctl' and args[0] == 'list-sessions':
            return '2 99 other\n3 2718 local\n4 2718 ssh\n' if self.active else ''
        if command == 'loginctl' and args[0] == 'show-session':
            sid = args[1]
            self.assertIn(sid, ('3', '4'))
            return (f'User=2718\nState=active\nScope=session-{sid}.scope\nClass=user\n'
                    f'Type=wayland\nDesktop=Hyprland\nRemote={"yes" if sid == "4" else "no"}')
        if command == 'systemctl' and args[0] == 'show':
            return '/user.slice/user-2718.slice/session-3.scope'
        if command == 'systemctl' and args[:2] == ('set-property', '--runtime'):
            value = {'MemoryLow=1G': str(1024**3), 'MemoryLow=0': '0'}[args[3]]
            self.memory(args[2]).write_text(value)
            return ''
        self.fail((command, args))

    def memory(self, unit):
        return self.runtime['CG'] / self.runtime['group'](unit).lstrip('/') / 'memory.low'

    def test_uid_and_units_round_trip(self):
        self.assertEqual(self.runtime['UID'], UID)
        manager.LIB.write_bytes(self.files[manager.LIB])
        self.assertEqual(self.runtime['paths'](), self.files)
        self.assertNotEqual(manager.render(UID + 1)[manager.LIB], self.files[manager.LIB])
        with self.assertRaises(ValueError):
            manager.user_id('root')

    def test_login_logout_only_own_budget(self):
        r = self.runtime
        units = ['user.slice', 'user-2718.slice', 'session-3.scope']
        for name in units:
            path = self.memory(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('0')
        r['sync']()
        self.assertEqual([r['low'](n) for n in units], [str(1024**3)] * 3)
        self.memory(units[0]).write_text(str(2 * 1024**3))
        self.active = False
        r['sync']()
        self.assertEqual([r['low'](n) for n in units], [str(2 * 1024**3), '0', '0'])

    def test_repeat_install_only_checks(self):
        for path, body in self.files.items():
            path.write_bytes(body)
        status = 'user.slice 1073741824\nuser-2718.slice 1073741824\nsession-3.scope 1073741824\n'
        with patch.object(manager.subprocess, 'run') as run, \
                patch.object(manager.subprocess, 'check_output', return_value=status):
            manager.manage('install', UID)
            self.assertEqual([c.args[0][1] for c in run.call_args_list],
                             ['is-enabled', 'is-enabled', 'is-active'])

    def test_changed_files_and_other_user_are_preserved(self):
        for path, body in self.files.items():
            path.write_bytes(body)
        with self.assertRaises(RuntimeError):
            manager.manage('remove', UID + 1)
        manager.LIB.write_text('local')
        with self.assertRaises(RuntimeError):
            manager.manage('install', UID)
        self.assertEqual(manager.LIB.read_text(), 'local')

    def test_no_privilege_escalation(self):
        with patch.object(manager.os, 'geteuid', return_value=UID), \
                patch.object(manager.subprocess, 'run') as run:
            with self.assertRaises(RuntimeError):
                manager.manage('install', UID)
            run.assert_not_called()
