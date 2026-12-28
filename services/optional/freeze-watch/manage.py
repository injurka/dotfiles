#!/usr/bin/env python3
"""Install or check the per-user recorder without replacing local edits."""
import argparse
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
UNIT = "freeze-watch.service"


def systemctl(*args, check=True):
    return subprocess.run(["systemctl", "--user", *args], check=check)


def inspect(home):
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    if not config.is_absolute():
        config = home / ".config"
    state = home / ".local/state/freeze-watch"
    targets = {home / ".local/bin/freeze-watch": 0o755, config / "systemd/user" / UNIT: 0o644}
    for path in [*targets, state]:
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise SystemExit(f"Проверьте символьную ссылку в пути {path}")
    if state.exists() and (not state.is_dir() or state.stat().st_mode & 0o077):
        raise SystemExit(f"Нужен закрытый каталог {state} с правами 0700")
    missing = {}
    for path, mode in targets.items():
        if not path.exists():
            missing[path] = mode
            print(f"Отсутствует {path}")
        elif not path.is_file() or path.read_bytes() != (HERE / path.name).read_bytes():
            raise SystemExit(f"Локальный файл отличается, сохраните его и проверьте вручную: {path}")
        elif mode & 0o100 and not os.access(path, os.X_OK):
            raise SystemExit(f"Нет прав на исполнение {path}")
        else:
            print(f"Совпадает {path}")
    return targets, missing, state


def manage(command, home):
    targets, missing, state = inspect(home)
    if command == "plan":
        return 0
    if command == "check":
        if missing or not state.is_dir():
            return 1
        systemctl("is-enabled", UNIT)
        systemctl("is-active", UNIT)
        return 0
    if command == "remove":
        if missing:
            raise SystemExit("Неполная установка. Проверьте файлы вручную.")
        systemctl("disable", "--now", UNIT)
        for path in targets:
            path.unlink()
        systemctl("daemon-reload")
        print(f"Отчёты оставлены в {state}")
        return 0

    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    created = []
    try:
        for path, mode in missing.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as target:
                created.append(path)
                target.write((HERE / path.name).read_bytes())
                os.fchmod(target.fileno(), mode)
        unit = next(p for p in targets if p.name == UNIT)
        subprocess.run(["systemd-analyze", "--user", "verify", unit], check=True)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    if created:
        systemctl("daemon-reload")
    systemctl("enable", "--now", UNIT)
    systemctl("is-active", UNIT)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan", "install", "check", "remove"])
    args = parser.parse_args()
    if os.geteuid() == 0 and args.command != "plan":
        parser.error("Запустите из графической сессии обычного пользователя без sudo")
    try:
        raise SystemExit(manage(args.command, Path.home()))
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
