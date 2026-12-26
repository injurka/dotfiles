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
PREVIOUS_SKILLS = {
    'skills/software-development/lean-engineering/SKILL.md': '917d9580a197fe5b2441e27f687d6bf2df474c8aef4da172d53a24e983d0d4e1',
    'skills/software-development/test-driven-development/SKILL.md': '01fe2abbe6bf228b336667138aae2c0340622a31db4b64d9e790255ed9dbd897',
}
PREVIOUS_SOUL = '0a1010cffc4c89faf90e1ea0255c4b935747fcbdebfc36bab4efd16937d05e73'
DISABLED = set((HERE/'swarm-disabled.txt').read_text().split())
SOUL = (HERE/'swarm-instructions.md').read_text().strip()


def targets():
    return {f'skills/software-development/{name}/SKILL.md': (HERE/name/'SKILL.md').read_bytes() for name in NAMES}


def content(path):
    if path.is_symlink() or not path.resolve().is_relative_to(PROFILE.resolve()):
        raise SystemExit(f'Проверь путь {path}')
    return path.read_bytes() if path.exists() else None


def write(path, data):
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


def main():
    if not (PROFILE/'config.yaml').is_file() or PROFILE.is_symlink():
        raise SystemExit('Нужен существующий профиль swarm-pumper')
    os.umask(0o077)
    os.environ.update(HERMES_HOME=str(PROFILE), HERMES_PLATFORM='kanban')
    from hermes_cli.config import get_config_path, save_config
    if get_config_path().resolve() != PROFILE/'config.yaml':
        raise SystemExit('Wrong profile')
    planned = targets()
    before = {k:content(PROFILE/k) for k in [*planned, 'SOUL.md', 'config.yaml']}
    backups = PROFILE/'backups/dotfiles-engineering'
    if len(sys.argv)==3 and sys.argv[1]=='rollback' and sys.argv[2].isdigit():
        backup = backups/sys.argv[2]
        state = json.loads((backup/'state.json').read_text())
        if not state or not set(state) <= set(before) or any(digest(before[k])!=v['after'] for k,v in state.items()):
            raise SystemExit('После установки файлы изменились. Сверь копии вручную.')
        originals = {k:content(backup/k) for k in state}
        if any(digest(originals[k])!=v['before'] for k,v in state.items()):
            raise SystemExit('Backup mismatch')
        for k,v in originals.items():
            if before[k]!=v: write(PROFILE/k,v)
        print('Restored', backup)
        return
    if sys.argv[1:] not in (['apply'], ['check']):
        raise SystemExit('apply | check | rollback ID')
    for k,data in planned.items():
        if before[k] not in (None,data) and digest(before[k]) != PREVIOUS_SKILLS.get(k):
            raise SystemExit(f'Локальные отличия в {k}. Сначала объедини вручную.')
    text=(before['SOUL.md'] or b'').decode()
    if SOUL not in text:
        begin, end = '<!-- dotfiles:engineering -->', '<!-- /dotfiles:engineering -->'
        if begin in text or end in text:
            prefix, _, block_and_rest = text.partition(begin)
            block, marker, suffix = block_and_rest.partition(end)
            previous = begin + block + marker
            if text.count(begin) != 1 or text.count(end) != 1 or digest(previous.encode()) != PREVIOUS_SOUL:
                raise SystemExit('Сначала объедини блок SOUL.md вручную.')
            planned['SOUL.md'] = (prefix + SOUL + suffix).encode()
        else:
            planned['SOUL.md'] = (text.rstrip()+'\n\n'+SOUL+'\n').encode()
    cfg=yaml.safe_load(before['config.yaml']) or {}
    old=cfg.get('skills',{}).get('disabled',[])
    if not isinstance(old,list):
        raise SystemExit('Expected skills.disabled list')
    change=bool(DISABLED-set(old))
    diff={k:v for k,v in planned.items() if v!=before[k]}
    if not diff and not change:
        verify()
        return
    if sys.argv[1]=='check':
        raise SystemExit('Нужна установка профиля')
    backup=backups/str(time.time_ns())
    backup.mkdir(parents=True)
    for k,v in before.items():
        if v is not None: write(backup/k,v)
    print('Backup',backup,flush=True)
    touched=[]
    try:
        for k,data in diff.items():
            if content(PROFILE/k)!=before[k]: raise RuntimeError('Concurrent edit')
            write(PROFILE/k,data)
            touched.append(k)
        if change:
            if content(PROFILE/'config.yaml')!=before['config.yaml']: raise RuntimeError('Concurrent config edit')
            wanted=sorted(DISABLED.union(old))
            touched.append('config.yaml')
            save_config({'skills':{'disabled':wanted}},merge_existing=True)
            cfg.setdefault('skills',{})['disabled']=wanted
            if yaml.safe_load((PROFILE/'config.yaml').read_bytes())!=cfg:
                raise RuntimeError('Unexpected config edits')
        verify()
        state={k:dict(before=digest(v),after=digest(content(PROFILE/k))) for k,v in before.items()}
        write(backup/'state.json',json.dumps(state,indent=2).encode())
    except BaseException:
        for k in reversed(touched): write(PROFILE/k,before[k])
        raise

if __name__=='__main__':
    main()
