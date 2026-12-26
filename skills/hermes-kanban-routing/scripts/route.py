"""Plan locally, then atomically insert only new tasks with Hermes' own API."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

SOL, ASTRA = 'gpt-6.2-sol', 'gpt-6.3-astra'

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def route(complexity, risk):
    check(type(complexity) is int and 1 <= complexity <= 5, 'complexity: 1..5')
    check(risk in ('normal','elevated','critical'), 'risk: normal/elevated/critical')
    xhigh = complexity == 5 and risk != 'normal'
    return dict(model_override=ASTRA if xhigh or risk == 'critical' else SOL,
                provider_override='openai-codex',
                reasoning_effort='xhigh' if xhigh else 'high' if complexity == 5 or risk != 'normal' else 'medium')

def legacy_plan(items):
    check(isinstance(items,list) and items, 'Expected nonempty JSON array')
    out = {}
    for t in items:
        check(isinstance(t,dict) and {'key','title','body','complexity','risk'} <= set(t)
              <= {'key','title','body','complexity','risk','parents','priority','deferred','skills','completion_contract'}, 'Check task fields')
        key = t['key']
        check(isinstance(key,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,90}',key) and key not in out, 'Invalid or duplicate key')
        parents = t.get('parents',[])
        check(isinstance(parents,list) and all(isinstance(p,str) and p in out for p in parents)
              and len(parents)==len(set(parents)), f'{key}: list parents first, no cycles')
        check(all(isinstance(t[f],str) and t[f].strip() for f in ('title','body')), key)
        check(type(t.get('priority',0)) is int and type(t.get('deferred',False)) is bool, key)
        deferred=t.get('deferred',False)
        check(deferred or all(out[p]['assignee'] for p in parents), 'Active task depends on deferred work')
        fields=route(t['complexity'], t['risk'])
        out[key]=dict(title=t['title'],body=t['body'],parents=parents,
                      priority=t.get('priority',0),skills=t.get('skills'),
                      completion_contract=t.get('completion_contract'),
                      initial_status='blocked' if deferred or not parents else 'running',
                      assignee=None if deferred else 'swarm-pumper', **fields)
    return out

def paths(task, field):
    values = task.get(field, [])
    check(isinstance(values, list), f"{task['key']}: expected a list for {field}")
    out = []
    for value in values:
        check(isinstance(value, str) and value.strip() == value and value and
              not any(c in value for c in '*?[]{}\\\n\r\x00') and
              not value.startswith(('/', '~')) and '..' not in value.split('/') and
              str(Path(value)) == value.rstrip('/'), f"{task['key']}: use literal project paths")
        out.append(Path(value))
    return out


def overlaps(left, right):
    return any(a == b or a in b.parents or b in a.parents for a in left for b in right)


def policy(t, final):
    levels = ('targeted', 'extended', 'full')
    minimum = 2 if final else int(t['risk'] != 'normal' or t['complexity'] == 5)
    level = t.get('checks', levels[minimum])
    check(level in levels and levels.index(level) >= minimum, f"{t['key']}: need {levels[minimum]} or stronger")
    review = t.get('review')
    if 'review' in t:
        check(isinstance(review, str) and review.strip() and len(review) <= 400 and not t.get('deferred'),
              f"{t['key']}: specify one short independent review on active work")
    return level, review


def instructions(t, level, review, shared):
    checks = {
        'targeted': 'Проверь изменённое поведение и ошибки точечно.',
        'extended': 'Проверь затронутые модули, потребителей, границы и отказы на контрольных данных.',
        'full': 'Выполни полную приёмку согласованного объёма, включая применимые lint, типы, тесты, сборку и обязательные сценарии.',
    }
    scope = ', '.join(t['writes']) or 'только чтение'
    lines = [f'Изменения — {scope}. Риск {t["risk"]}, сложность {t["complexity"]}/5.',
             checks[level] + ' Сохрани обязательные проверки проекта. Учитывай подтверждённые результаты хуков на той же версии и среде.']
    if t.get('reads'):
        lines.append('Общие входы — ' + ', '.join(t['reads']) + '.')
    if shared:
        lines.append('Изолируй БД, порты и артефакты. Согласуй пересечения. Сериализуй общие сборки и Git с хуками под блокировкой проекта. Если её нет и есть Git, используй flock на файле из git rev-parse --git-path kanban.lock.')
    if review:
        lines.append('Если разбор ещё нужен и delegate_task доступен, параллельно поручи одному субагенту только чтение. '
                     + review.strip() + ' Без ключей, внешних запросов, изменений, повторных запусков и дальнейшей делегации. Сверь вывод сам. Если инструмент недоступен, проверь сам.')
    lines.append('Дочитывай только недостающее. В отчёте дай итог, проверки, пропуски с причиной и риски. Укажи SHA, если коммит предусмотрен.')
    return t['body'].rstrip() + '\n\n' + '\n'.join('- ' + line for line in lines)


def schedule(spec):
    """Keep declared dependencies, serialize conflicting scopes and bound concurrent chains."""
    check(isinstance(spec, dict) and {'tasks','final'} <= set(spec) <= {'tasks','final','parallelism'},
          'Expected tasks, final and optional parallelism')
    limit = spec.get('parallelism', 2)
    check(type(limit) is int and limit > 0, 'parallelism: positive integer')
    items = spec['tasks']
    check(isinstance(items, list) and all(isinstance(t, dict) and 'writes' in t for t in items),
          'Declare writes for each task (empty array for read-only)')
    extras = {'writes','reads','review','checks'}
    tasks = legacy_plan([{k:v for k,v in t.items() if k not in extras} for t in items])
    raw = {t['key']:t for t in items}
    final = spec['final']
    active = [k for k,t in tasks.items() if t['assignee']]
    check(isinstance(final, str) and final in active, 'Expected one active final task')
    distance = {final:1}
    for key in reversed(active):
        check(key in distance, f'{key}: missing path to final acceptance')
        for p in tasks[key]['parents']:
            distance[p] = max(distance.get(p, 0), distance[key]+1)
    scopes = {k:(paths(t,'writes'),paths(t,'reads')) for k,t in raw.items()}
    policy_by_key = {k:policy(t, k==final) for k,t in raw.items()}
    # Prefer long remaining chains when independent tasks compete for a slot.
    order = sorted(active, key=lambda k:-distance[k])
    ancestors, depth, lanes, notes = {}, {}, [], {}
    for key in order:
        t = tasks[key]
        parents = list(t['parents'])
        seen = set(parents).union(*(ancestors[p] for p in parents))
        added = []
        def require(p, reason):
            if p not in seen:
                parents.append(p)
                seen.update(ancestors[p], {p})
                added.append(f'{p}({reason})')
        w,r = scopes[key]
        for p in reversed(ancestors):
            if p in seen:
                continue
            pw,pr = scopes[p]
            if overlaps(w, pw+pr) or overlaps(r, pw):
                require(p, 'scope')
        available = [p for p in lanes if p in seen]
        if available:
            lanes.remove(max(available, key=depth.get))
        elif len(lanes) >= limit:
            p = min(lanes, key=depth.get)
            require(p, 'limit')
            lanes.remove(p)
        lanes.append(key)
        t['parents'] = parents
        t['initial_status'] = 'running' if parents else 'blocked'
        ancestors[key] = seen
        depth[key] = 1 + max((depth[p] for p in parents), default=0)
        level, review = policy_by_key[key]
        notes[key] = [level, 'review' if review else '-', ','.join(added) or '-']
    for key in active:
        shared = any(k != key and k not in ancestors[key] and key not in ancestors[k] for k in active)
        tasks[key]['body'] = instructions(raw[key], *policy_by_key[key], shared)
    result = {k:tasks[k] for k in order + [k for k in tasks if k not in depth]}
    return result, notes, depth[final], len(lanes)


def plan(items):
    return legacy_plan(items) if isinstance(items, list) else schedule(items)[0]


def insert(k, conn, board, tasks):
    ids={}
    with k.write_txn(conn):
        for key,t in tasks.items():
            token=f'{board}-{key}'
            parents=[ids[p] for p in t['parents']]
            fields=dict(t,parents=parents,idempotency_key=token,workspace_kind='dir')
            from hermes_cli.kanban_pr_acceptance import validate_contract
            fields["completion_contract"]=validate_contract(t["completion_contract"])
            task_id=k.create_task(conn,board=board,**fields)
            row=conn.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
            for f in ('title','body','assignee','priority','model_override','provider_override','reasoning_effort','completion_contract','workspace_kind'):
                check(row[f]==fields[f], f'{key}: conflict in {f}, no changes committed')
            check((json.loads(row['skills'] or '[]') or [])==(t['skills'] or []),key)
            links={r[0] for r in conn.execute('SELECT parent_id FROM task_links WHERE child_id=?',(task_id,))}
            check(links==set(parents) and row['status']==('blocked' if t['initial_status']=='blocked' else 'todo'),
                  f'{key}: status or dependency conflict')
            ids[key]=task_id
    return ids

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('spec',type=Path)
    parser.add_argument('--apply',metavar='BOARD')
    a=parser.parse_args()
    spec=json.loads(a.spec.read_text(encoding='utf-8'))
    if isinstance(spec, list):
        tasks=legacy_plan(spec)
        notes={}
    else:
        tasks,notes,length,width=schedule(spec)
        if not a.apply:
            print(f'critical_path={length} lanes={width} final={spec["final"]}')
            print('key model reasoning owner parents checks delegation added_edges')
    if not a.apply:
        for key,t in tasks.items():
            extra=[','.join(t['parents']) or '-', *notes.get(key, ['-','-','-'])] if notes else []
            print(key,t['model_override'],t['reasoning_effort'],t['assignee'] or 'deferred',*extra)
        return
    board=a.apply
    check(re.fullmatch('[a-z0-9][a-z0-9_-]*',board) and not os.getenv('HERMES_KANBAN_DB'),'Use explicit board outside pinned workers')
    from hermes_cli import kanban_db as k
    check(k.board_exists(board),'Create the named board first')
    meta=k.read_board_metadata(board)
    check(meta.get('slug')==board and not meta.get('archived') and meta.get('project_profile') in (None,'','swarm-pumper'),'Wrong board/profile')
    wd=meta.get('default_workdir')
    check(wd and Path(wd).is_absolute() and Path(wd).is_dir(),'Check board default_workdir')
    from hermes_cli.kanban_db_connect import connect_closing
    with connect_closing(board=board) as conn:
        print(json.dumps(insert(k,conn,board,tasks),ensure_ascii=False))
if __name__=='__main__':
    main()
