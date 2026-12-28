"""Check the pinned Waywallen profile and its private Hyprland adapter offline."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

END4 = Path(__file__).resolve().parents[1] / 'end4'
LAUNCHER = END4 / 'home/.config/quickshell/ii/scripts/waywallen.sh'
COMPAT = Path('.local/lib/waywallen-0.7.1-hyprland/hyprctl')
APP = 'waywallen-0.7.1-x86_64.AppImage'


class WaywallenTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'new home'
        self.helper = self.home / COMPAT
        self.helper.parent.mkdir(parents=True)
        shutil.copy2(END4/'home'/COMPAT, self.helper)
        self.app = self.home/'Applications'/APP
        self.app.parent.mkdir()
        self.app.write_text('#!/bin/sh\nprintf "%s\\n" "$PATH" "$@"\n')
        self.app.chmod(0o700)
        self.env = dict(HOME=str(self.home), PATH=os.environ['PATH'])

    def test_autopause_and_existing_profile(self):
        settings = tomllib.loads((END4/'waywallen/config.toml').read_text())
        self.assertNotIn('last_wallpaper', settings['global'])
        policy = settings['global']['auto_replay']
        for field in ('maximized', 'fullscreen', 'session_locked', 'session_inactive', 'gamemode'):
            self.assertEqual(policy[field], 'pause')
        for field in ('maximized_scope', 'fullscreen_scope'):
            self.assertEqual(policy[field], 'current_display')
        self.assertEqual(policy['resume_delay_ms'], 250)
        config = self.home/'.config/waywallen/config.toml'
        config.parent.mkdir(parents=True)
        contents = '[global]\nlast_wallpaper = "42"\n[plugin.waywallen-gltf]\nfps = "24"\n'
        config.write_text(contents)
        plugin = self.home/'.local/share/waywallen/plugins/org.waywallen.open-wallpaper-engine'
        plugin.mkdir(parents=True)
        if os.uname().machine == 'x86_64':
            subprocess.run([sys.executable, END4/'waywallen/install.py'], env=self.env, check=True,
                           capture_output=True)
            self.assertEqual(config.read_text(), contents)

    def test_launcher_limits_path_to_pinned_appimage(self):
        def launch(flag):
            return subprocess.check_output([LAUNCHER, flag], env=self.env, text=True).splitlines()

        path = self.env['PATH']
        self.assertEqual(launch('--no-ui'), [f'{self.helper.parent}:{path}', '--no-ui'])
        self.app.rename(self.app.with_name(APP.replace('0.7.1', '0.7.2')))
        self.assertEqual(launch('--open'), [path])

    @unittest.skipUnless(Path('/usr/bin/jq').exists() and Path('/proc/self/comm').exists(),
                         'The adapter needs jq and Linux procfs')
    def test_hyprland_special_workspace_filter_only_for_watcher(self):
        # Pass fixtures through stdin without contacting a running compositor.
        fake = self.helper.read_text().replace('/usr/bin/hyprctl "$@"', '/usr/bin/cat')
        self.helper.write_text(fake)
        client = [{'workspace': {'type': 'special'}}, {'workspace': {'id': 42}}]
        monitor = [{'activeWorkspace': {'id': 42}, 'specialWorkspace': {'type': 'special'}}]

        def query(kind, data, watcher=True):
            cmd = [self.helper, kind, '-j']
            if watcher:
                script = ("from pathlib import Path; import subprocess,sys;"
                          "Path('/proc/self/comm').write_text('waywallen-layer');"
                          "subprocess.run(sys.argv[1:], check=True)")
                cmd = [sys.executable, '-c', script, *cmd]
            return json.loads(subprocess.check_output(cmd, env=self.env, input=json.dumps(data), text=True))

        self.assertEqual(query('clients', client, watcher=False), client)
        result = query('clients', client)
        self.assertIsInstance(result[0]['workspace']['id'], int)
        self.assertEqual(result[1], client[1])
        display = query('monitors', monitor)[0]
        self.assertEqual(display['activeWorkspace']['id'], 42)
        self.assertEqual(display['specialWorkspace']['id'], result[0]['workspace']['id'])
