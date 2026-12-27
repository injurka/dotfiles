"""Portable Codex tests. No Codex installation or credentials required."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SKILLS = Path(__file__).resolve().parents[1] / 'skills'
sys.path.insert(0, str(SKILLS))
import codex
import codex_index
import fullstack
import validate


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dest = self.home / 'custom codex/skills'
        self.state = self.home / 'state/dotfiles'
        self.env = dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.dest.parent),
                        XDG_STATE_HOME=str(self.state.parent))
        self.skills = SKILLS

    def cli(self, *args, tool='codex', success=True):
        proc = subprocess.run([sys.executable, '-B', self.skills/f'{tool}.py', *args],
                              cwd=self.home, env=self.env, text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0 if success else 1, proc.stderr + proc.stdout)
        self.assertNotIn('Traceback', proc.stderr)
        return proc.stdout + proc.stderr

    def receipt(self, tool):
        record, = (self.state/tool).glob('*.json')
        return record

    def test_default_is_read_only_and_install_is_idempotent(self):
        self.cli()
        self.cli('plan')
        self.cli('check', success=False)
        self.assertEqual(list(self.home.iterdir()), [])
        self.cli('apply')
        self.cli('apply')
        self.cli('check')
        self.assertEqual({p.name for p in self.dest.iterdir()}, set(codex.NAMES))
        for name in codex.NAMES:
            self.assertEqual((self.dest/name).readlink(), SKILLS/name)
        self.assertEqual(set(json.loads(self.receipt('codex').read_text())['added']), set(codex.NAMES))

    def test_preserve_relative_link_and_reject_loop(self):
        self.dest.mkdir(parents=True)
        existing = self.dest/codex.NAMES[0]
        existing.symlink_to(os.path.relpath(SKILLS/existing.name, self.dest))
        loop = self.dest/codex.NAMES[1]
        loop.symlink_to(loop.name)
        report = self.cli('apply', success=False)
        self.assertIn(str(loop), report)
        self.assertNotIn(str(existing), report)
        self.assertEqual(set(self.dest.iterdir()), {existing, loop})
        loop.unlink()
        self.cli('apply')
        self.cli('check')
        self.cli('rollback', self.receipt('codex').stem)
        self.assertEqual(list(self.dest.iterdir()), [existing])
        self.assertFalse(existing.readlink().is_absolute())

    def test_reject_all_conflicts_before_writing(self):
        self.dest.mkdir(parents=True)
        file = self.dest/codex.NAMES[-1]
        file.write_text('local')
        dangling = self.dest/codex.NAMES[-2]
        dangling.symlink_to(self.home/'missing')
        report = self.cli('apply', success=False)
        for path in (file, dangling):
            self.assertIn(str(path), report)
        self.assertEqual(set(self.dest.iterdir()), {file, dangling})
        self.assertEqual(file.read_text(), 'local')
        self.assertFalse(self.state.exists())

    def test_rollback_only_removes_own_links(self):
        self.cli('apply', tool='frontend')
        self.cli('apply')
        self.cli('rollback', self.receipt('codex').stem)
        self.cli('check', tool='frontend')
        self.assertEqual({p.name for p in self.dest.iterdir()}, set(fullstack.FRONTEND))
        self.cli('check', tool='backend', success=False)

    def test_engineering_install_is_independent_from_personal_utilities(self):
        self.cli('apply', tool='backend')
        self.cli('apply', tool='fullstack')
        self.cli('check', tool='fullstack')
        self.assertEqual({p.name for p in self.dest.iterdir()}, set(fullstack.NAMES))
        self.assertFalse(any((self.dest/tool).exists() for tool in codex.DOTFILES))
        self.cli('apply')
        self.assertEqual(set(json.loads(self.receipt('codex').read_text())['added']), set(codex.DOTFILES))
        self.cli('rollback', self.receipt('codex').stem)
        self.cli('check', tool='fullstack')
        self.cli('rollback', self.receipt('fullstack').stem, tool='fullstack')
        self.cli('check', tool='backend')
        self.assertEqual({p.name for p in self.dest.iterdir()}, set(fullstack.BACKEND))

    def test_rollback_checks_all_links_including_recreated_link_to_same_source(self):
        self.cli('apply')
        record = self.receipt('codex')
        last = self.dest/codex.NAMES[-1]
        last.rename(self.home/'prior')
        last.symlink_to(SKILLS/last.name)
        self.cli('rollback', record.stem, success=False)
        self.cli('check')

    def test_prior_receipt_and_tampered_receipt(self):
        self.cli('apply', tool='backend')
        record = self.receipt('backend')
        data = json.loads(record.read_text())
        data.pop('links')
        record.write_text(json.dumps({**data, 'added': ['../external']}))
        self.cli('rollback', record.stem, tool='backend', success=False)
        self.cli('check', tool='backend')
        record.write_text(json.dumps(data))
        self.cli('rollback', record.stem, tool='backend')
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_index_reports_disabled_wrong_and_ambiguous_sources(self):
        names = ('disabled', 'other', 'missing', 'duplicate', 'no-display', 'normal')
        def item(name):
            return dict(name=name, scope='user', enabled=True, path=str(SKILLS/name/'SKILL.md'),
                        interface={'displayName': name})
        rows = [dict(item('disabled'), enabled=False), dict(item('other'), path='/elsewhere'),
                item('duplicate'), item('duplicate'), dict(item('no-display'), interface=None),
                item('normal')]
        failures = list(codex_index.discrepancies(rows, names, SKILLS))
        self.assertEqual([msg.split()[0] for msg in failures], list(names[:-1]))

    def test_index_reads_only_inventory_and_handles_async_notifications(self):
        self.cli('apply', tool='backend')
        self.env['PATH'] = str(self.home)
        (self.home/'python3').symlink_to(sys.executable)
        cli = self.home/'codex'
        cli.write_text("""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
assert sys.argv[1:] == ['app-server', '--listen', 'stdio://']
for method in ('initialize', 'initialized', 'skills/list'):
    message = json.loads(input())
    assert message['method'] == method
    if method == 'initialized':
        continue
    result = {}
    if method == 'skills/list':
        cwd, = message['params']['cwds']
        assert cwd == str(Path.home())
        root = Path(os.environ['CODEX_HOME'])/'skills'
        rows = [dict(name=p.name, enabled=True, scope='user', path=str(p/'SKILL.md'),
                     interface={'displayName': p.name}) for p in root.iterdir()]
        result = {'data': [{'cwd': cwd, 'skills': rows}]}
    print(json.dumps({'method':'event', 'params': {'value': 'private-result'}}))
    print(json.dumps({'id': message['id'], 'result': result}), flush=True)
""")
        cli.chmod(0o700)
        report = self.cli('index', str(self.home), tool='backend')
        self.assertIn('Индекс Codex', report)
        self.assertNotIn('private-result', report)
        cli.write_text('#!/bin/sh\necho "private-result" >&2\nexit 1\n')
        report = self.cli('index', tool='backend', success=False)
        self.assertNotIn('private-result', report)

    def test_catalog_uses_selected_codex_home(self):
        self.cli('apply')
        proc = subprocess.run([sys.executable, '-B', SKILLS/'catalog.py', 'list'],
                              cwd=self.home, env=self.env, text=True, capture_output=True, check=True)
        self.assertIn('frontend-architecture', proc.stdout)
        self.assertIn('backend-architecture', proc.stdout)
        self.assertNotIn('hermes-kanban-routing', proc.stdout)

    def test_keep_hermes_specific_keys_out_of_codex(self):
        skill = self.home/'example/SKILL.md'
        skill.parent.mkdir()
        skill.write_text('---\nname: example\ndescription: Hermes only\nplatforms: [linux]\n---\nBody')
        validate.validate_skill(skill, managed=False)
        with self.assertRaisesRegex(ValueError, 'Codex'):
            validate.validate_skill(skill, managed=True)

    def test_validation_catches_missing_references_and_wrong_prompt(self):
        self.skills = self.home / 'skills'
        shutil.copytree(SKILLS, self.skills)
        (self.home/'readme.md').touch()
        (self.home/'AGENTS.md').touch()
        for folder in ('end4/skills/end4-transfer-setup', 'end4/skills/end4-update-active-config',
                       'services/optional/hindsight'):
            (self.home/folder).mkdir(parents=True)
        for entry in ('end4-transfer-setup', 'end4-update-active-config'):
            (self.home/'end4/skills'/entry/'SKILL.md').write_text(
                f'---\nname: {entry}\ndescription: Fixture\n---\nExample')
        (self.home/'services/optional/hindsight/readme.md').touch()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(validate.validate(self.home), [])
        (self.skills/'backend-architecture/references/boundaries.md').unlink()
        ui = self.skills/'frontend-architecture/agents/openai.yaml'
        ui.write_text(ui.read_text().replace('$frontend-architecture', '$frontend-architecture-extra'))
        with contextlib.redirect_stdout(io.StringIO()):
            problems = '\n'.join(validate.validate(self.home))
        self.assertIn('boundaries.md', problems)
        self.assertIn('frontend-architecture/skill.md', problems.lower())
