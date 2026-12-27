"""Install profile-local skills. Run via the installed Hermes Python."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import sys
import yaml

HERE = Path(__file__).resolve().parent
PROFILE = Path.home()/'.hermes/profiles/swarm-pumper'
NAMES = ('lean-engineering', 'vue-nuxt-expert', 'ui-engineering', 'test-driven-development')
# Reviewed predecessors, including the three local revisions merged into this release.
# An unrecognised edit always needs a manual merge.
PREVIOUS_SKILLS = {
    'lean-engineering': {
        '917d9580a197fe5b2441e27f687d6bf2df474c8aef4da172d53a24e983d0d4e1',
        '2b9fec1c6b589b3b972990b9dfa84d9e067370cdc6729225d95ea8e3d253db6c',
        '3a4d98ae2152beb4c3814cd3133bc7f2dc15f8b74a6d8bfe87d1c170e0aef955',
    },
    'test-driven-development': {
        '01fe2abbe6bf228b336667138aae2c0340622a31db4b64d9e790255ed9dbd897',
    },
    'vue-nuxt-expert': {
        '823e7b6c243c82e2c7f8d7253d9bda5c4aa0e7c0f89b44fbda2e911233a08d27',
        '32cce622bb07caa46db93af34af6a4c2d281adb1045d07ca562de8c202827cc2',
    },
    'ui-engineering': {
        '4992d970d37c72a0891cdc3578475bbbfcffe05c084daeb8694ab261c0ebb794',
        '289080a0d11ffb16917f0fc32b688de55dc9fa4944f8c0380840a19b3cb539a5',
    },
}
PREVIOUS_SOUL = '0a1010cffc4c89faf90e1ea0255c4b935747fcbdebfc36bab4efd16937d05e73'
DISABLED = set((HERE/'swarm-disabled.txt').read_text().split())
SOUL = (HERE/'swarm-instructions.md').read_text().strip()


def targets():
    return {f'skills/software-development/{name}/SKILL.md': (HERE/name/'SKILL.md').read_bytes() for name in NAMES}


def check_path(path):
    if path.is_symlink() or not path.resolve().is_relative_to(PROFILE.resolve()):
        raise SystemExit(f'Проверь путь {path}')


def content(path):
    check_path(path)
    return path.read_bytes() if path.exists() else None


def write(path, data):
    check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if data is None:
        path.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        if path.exists():
            os.fchmod(f.fileno(), path.stat().st_mode & 0o777)
    os.replace(f.name, path)


def verify():
    from agent.skill_utils import get_disabled_skill_names
    from agent.prompt_builder import build_skills_system_prompt
    from hermes_cli.config import get_config_path
    if get_config_path().resolve() != PROFILE/'config.yaml':
        raise RuntimeError('Wrong profile')
    if not DISABLED <= get_disabled_skill_names('kanban'):
        raise RuntimeError('Disabled list mismatch')
    import re
    prompt = build_skills_system_prompt()
    index = prompt.split('<available_skills>')[-1].split('</available_skills>')[0]
    names = set(re.findall(r'^\s*- ([\w-]+):', index, re.M))
    if DISABLED & names or not set(NAMES) <= names:
        raise RuntimeError('Skill index mismatch')
    if SOUL not in (PROFILE/'SOUL.md').read_text():
        raise RuntimeError('SOUL.md mismatch')
    print('Hermes index', len(names), 'entries,', len(index), 'characters')


def digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def plan(before):
    """Classify every path before the first write. Do not expose configuration values."""
    updates = {}
    conflicts = []
    for key, data in targets().items():
        old = before[key]
        if old == data:
            continue
        if old is not None and digest(old) not in PREVIOUS_SKILLS.get(Path(key).parent.name, ()):
            conflicts.append(key)
        else:
            updates[key] = data

    text = (before['SOUL.md'] or b'').decode()
    begin, end = '<!-- dotfiles:engineering -->', '<!-- /dotfiles:engineering -->'
    if begin not in text and end not in text:
        updates['SOUL.md'] = (text.rstrip() + '\n\n' + SOUL + '\n').encode()
    else:
        prefix, _, rest = text.partition(begin)
        block, marker, suffix = rest.partition(end)
        previous = begin + block + marker
        if text.count(begin) != 1 or text.count(end) != 1 or not marker:
            conflicts.append('SOUL.md')
        elif previous != SOUL:
            if digest(previous.encode()) == PREVIOUS_SOUL:
                updates['SOUL.md'] = (prefix + SOUL + suffix).encode()
            else:
                conflicts.append('SOUL.md')

    cfg = yaml.safe_load(before['config.yaml'])
    if cfg is None:
        cfg = {}
    skills = cfg.get('skills', {}) if isinstance(cfg, dict) else None
    old = skills.get('disabled', []) if isinstance(skills, dict) else None
    if not isinstance(old, list) or not all(isinstance(item, str) for item in old):
        raise SystemExit('Проверь список skills.disabled в config.yaml')
    if not DISABLED.issubset(old):
        cfg.setdefault('skills', {})['disabled'] = sorted(DISABLED.union(old))
        updates['config.yaml'] = cfg
    return updates, conflicts


def rollback(backup, before):
    raw = content(backup/'state.json')
    if not raw:
        raise SystemExit('Запись установки не найдена')
    state = json.loads(raw)
    if not state or not set(state) <= set(before):
        raise SystemExit('Проверь список файлов в резервной копии')
    # Historical receipts also included files that the installer did not change.
    keys = [k for k, item in state.items() if item['before'] != item['after']]
    originals = {k: content(backup/k) for k in keys}
    for key in keys:
        if digest(before[key]) != state[key]['after']:
            raise SystemExit(f'После установки изменён {key}. Сверь копии вручную.')
        if digest(originals[key]) != state[key]['before']:
            raise SystemExit(f'Повреждена резервная копия {key}')
    for key in keys:
        if content(PROFILE/key) != before[key]:
            raise RuntimeError(f'Параллельное изменение {key}')
        write(PROFILE/key, originals[key])
    print('Restored', backup)


def apply(updates, before, backups):
    backup = backups/str(time.time_ns())
    check_path(backup)
    backup.mkdir(parents=True)
    for key in updates:
        if before[key] is not None:
            write(backup/key, before[key])
    print('Backup', backup, flush=True)
    touched = {}
    try:
        for key, data in updates.items():
            path = PROFILE/key
            if content(path) != before[key]:
                raise RuntimeError(f'Параллельное изменение {key}')
            if key == 'config.yaml':
                from hermes_cli.config import save_config
                wanted = data['skills']['disabled']
                try:
                    save_config({'skills': {'disabled': wanted}}, merge_existing=True)
                finally:
                    touched[key] = content(path)
                if not touched[key] or yaml.safe_load(touched[key]) != data:
                    raise RuntimeError('Неожиданные изменения config.yaml')
            else:
                write(path, data)
                touched[key] = data
        verify()
        if any(content(PROFILE/k) != value for k, value in touched.items()):
            raise RuntimeError('Файл изменился во время проверки')
        state = {k: dict(before=digest(before[k]), after=digest(v)) for k, v in touched.items()}
        write(backup/'state.json', json.dumps(state, indent=2).encode())
    except BaseException:
        for key in reversed(touched):
            if content(PROFILE/key) == touched[key]:
                write(PROFILE/key, before[key])
            else:
                print(f'Сохранено параллельное изменение {key}', file=sys.stderr)
        raise


def main(args):
    restoring = len(args) == 2 and args[0] == 'rollback' and args[1].isdigit()
    if not restoring and args not in (['plan'], ['check'], ['apply']):
        raise SystemExit('plan | check | apply | rollback ID')
    if not (PROFILE/'config.yaml').is_file() or PROFILE.is_symlink():
        raise SystemExit('Нужен существующий профиль swarm-pumper')
    os.umask(0o077)
    os.environ.update(HERMES_HOME=str(PROFILE), HERMES_PLATFORM='kanban')
    before = {k: content(PROFILE/k) for k in [*targets(), 'SOUL.md', 'config.yaml']}
    backups = PROFILE/'backups/dotfiles-engineering'
    if restoring:
        rollback(backups/args[1], before)
        return
    updates, conflicts = plan(before)
    for key in updates:
        print('Добавить' if before[key] is None else 'Обновить', key)
    if conflicts:
        raise SystemExit('Сначала объедини локальные изменения: ' + ', '.join(conflicts))
    if args == ['plan']:
        print('Запланировано файлов:', len(updates))
        return
    if updates and args == ['check']:
        raise SystemExit('Нужна установка профиля')
    from hermes_cli.config import get_config_path
    if get_config_path().resolve() != PROFILE/'config.yaml':
        raise SystemExit('Wrong profile')
    if updates:
        apply(updates, before, backups)
    else:
        verify()


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except yaml.YAMLError:
        sys.exit('Проверь синтаксис config.yaml в профиле Hermes')
    except (OSError, KeyError, TypeError, ValueError):
        sys.exit('Проверь файлы профиля и запись установки Hermes')
