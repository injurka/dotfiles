"""Host probes use tiny local fixtures. Never query the running system or edit a profile."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = dict(os.environ, HOME=str(self.home), XDG_CONFIG_HOME=str(self.home),
                        XDG_STATE_HOME=str(self.home/'state'), PATH=f"{self.home}:{os.environ['PATH']}")
        self.stub('systemctl', 'if [ "$1" = --system ]; then exit 1; fi\necho "example.timer enabled"')

    def stub(self, name, body):
        path = self.home/name
        path.write_text('#!/bin/sh\n' + body + '\n')
        path.chmod(0o700)

    def invoke(self, *args):
        return subprocess.run(args, cwd=self.home, env=self.env, capture_output=True, text=True)

    def test_service_failure_keeps_other_scope_without_reporting_false_gaps(self):
        proc = self.invoke(ROOT/'services/check.sh')
        self.assertEqual(proc.returncode, 1)
        self.assertIn('+ example.timer', proc.stdout)
        self.assertNotIn('- fstrim.timer', proc.stdout)

    def test_root_check_continues_after_failure(self):
        self.stub('pacman', 'case "$1" in -Q) echo "git 1";; *) echo git;; esac')
        self.stub('fc-match', 'echo Inter')
        self.stub('hyprctl', 'exit 1')
        self.stub('bun', 'echo vscode-reached')
        proc = self.invoke(ROOT/'check.sh')
        self.assertEqual(proc.returncode, 1)
        self.assertIn('vscode-reached', proc.stdout)
        self.assertIn('Требуют внимания: systemd', proc.stderr)

    def test_invalid_option_does_not_run_host_checks(self):
        proc = self.invoke(ROOT/'check.sh', '--unknown')
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn('[pacman]', proc.stdout)

    @unittest.skipUnless(shutil.which('bun'), 'Bun не установлен')
    def test_invalid_jsonc_is_redacted_and_keybindings_still_checked(self):
        settings = self.home/'Code/User'
        settings.mkdir(parents=True)
        (settings/'settings.json').write_text('{"private": "do-not-log", broken ...}')
        (settings/'keybindings.json').write_text('[]')
        proc = self.invoke('bun', '--no-env-file', ROOT/'development/check-vscode.mjs', self.home)
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn('do-not-log', proc.stdout + proc.stderr)
        self.assertIn('settings.json', proc.stderr)
        self.assertIn('сочетания клавиш', proc.stdout)
