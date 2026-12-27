"""Manage links owned by a Codex skill bundle. Never replace local files."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time

HERE = Path(__file__).resolve().parent
DEST = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve() / "skills"
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "dotfiles"


def linked(name):
    path = DEST / name
    try:
        return path.is_symlink() and path.resolve(strict=True) == (HERE / name).resolve(strict=True)
    except (OSError, RuntimeError):
        # Broken or cyclic links remain occupied paths, never installation targets.
        return False


def identity(name):
    info = (DEST / name).lstat()
    return [info.st_dev, info.st_ino, info.st_ctime_ns]


def plan(names):
    missing, conflicts = [], []
    for name in names:
        source = HERE / name
        for file in ("SKILL.md", "agents/openai.yaml"):
            if not (source / file).is_file():
                conflicts.append(f"Не найден {source / file}")
        if linked(name):
            continue
        if os.path.lexists(DEST / name):
            conflicts.append(f"Занят путь {DEST / name}")
        else:
            missing.append(name)
    return missing, conflicts


def remove_links(links):
    for name, expected in links.items():
        if not linked(name) or identity(name) != expected:
            raise SystemExit(f"Ссылка изменилась, проверь {DEST / name}")
    for name, expected in links.items():
        if not linked(name) or identity(name) != expected:
            raise SystemExit(f"Путь изменился во время отката: {DEST / name}")
        (DEST / name).unlink()


def install(missing, state):
    DEST.mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    receipt = state / f"{time.time_ns()}.json"
    hashes = {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest()
              for name in missing for p in sorted((HERE / name).rglob("*"))
              if p.is_file() and p.suffix in {".md", ".yaml"}}
    created = {}
    try:
        for name in missing:
            (DEST / name).symlink_to(HERE / name, target_is_directory=True)
            created[name] = identity(name)
        with receipt.open("x") as stream:
            json.dump(dict(source=str(HERE), destination=str(DEST), added=missing,
                           links=created, sha256=hashes), stream, ensure_ascii=False, indent=2)
    except BaseException:
        remove_links(created)
        raise
    print(f"Подключено {len(created)}. Запись установки {receipt}")


def rollback(receipt, names):
    if not receipt.is_file():
        raise SystemExit(f"Нет записи установки {receipt}")
    record = json.loads(receipt.read_text())
    if record["source"] != str(HERE) or record["destination"] != str(DEST):
        raise SystemExit("Другой каталог установки")
    added = record["added"]
    if not isinstance(added, list) or not added or not set(added) <= set(names):
        raise SystemExit("Запись относится к другому набору")
    if "links" in record:
        links = record["links"]
        if not isinstance(links, dict) or set(links) != set(added):
            raise SystemExit("Повреждена запись установки")
    else:
        # Older receipts predate link identities. Never unlink a newer installation.
        links = {}
        for name in added:
            if not linked(name):
                raise SystemExit(f"Проверь старую установку: {DEST / name}")
            links[name] = identity(name)
            if links[name][2] > receipt.stat().st_mtime_ns:
                raise SystemExit(f"Ссылка новее записи установки: {DEST / name}")
    remove_links(links)
    print("Сняты ссылки установки", receipt.stem)


def run(bundle, names):
    state = STATE / bundle
    parser = argparse.ArgumentParser(description=f"Codex · {bundle}")
    parser.add_argument("action", choices=("plan", "apply", "check", "index", "rollback"),
                        nargs="?", default="plan", help="По умолчанию plan, без записи")
    parser.add_argument("target", nargs="?", help="ID установки для rollback или каталог проекта для index")
    args = parser.parse_args()
    try:
        if args.action == "rollback":
            if not args.target or not args.target.isdigit():
                parser.error("rollback ID")
            rollback(state / f"{args.target}.json", names)
            return
        if args.target and args.action != "index":
            parser.error("Аргумент допустим для rollback и index")
        missing, conflicts = plan(names)
        print(f"Codex · {sum(linked(n) for n in names)} из {len(names)} ссылок в {DEST}")
        if missing:
            print("К подключению: " + ", ".join(missing))
        if conflicts:
            raise SystemExit("\n".join(conflicts) + "\nСуществующие пути сохранены.")
        if missing and args.action in ("check", "index"):
            raise SystemExit(f"Для подключения: python3 skills/{bundle}.py apply")
        if missing and args.action == "apply":
            install(missing, state)
        if args.action == "index":
            from codex_index import verify
            verify(Path(args.target or "."), names, HERE)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Ошибка установки {bundle}: {error}") from error
