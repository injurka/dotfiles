#!/usr/bin/env python3
"""Профили пакетов для уже установленной Arch Linux или CachyOS."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
INVENTORY = ROOT / "inventory/pacman.tsv"
HEADER = "name\tversion\treason\tsource"
NAME = re.compile(r"[a-z0-9_@+][a-z0-9._@+-]*")


def query(option):
    return subprocess.check_output(["pacman", option], text=True).splitlines()


def current():
    packages = dict(line.split() for line in query("-Q"))
    explicit = set(query("-Qqe"))
    native = set(query("-Slq"))
    if not packages or not native or not explicit <= packages.keys():
        raise ValueError("Проверь локальную базу pacman и базы репозиториев")
    return {
        name: (version, "explicit" if name in explicit else "dependency",
               "native" if name in native else "foreign")
        for name, version in packages.items()
    }


def snapshot(packages):
    print(HEADER)
    for name in sorted(packages):
        print(name, *packages[name], sep="\t")


def baseline():
    header, *rows = INVENTORY.read_text().splitlines()
    if header != HEADER or not rows:
        raise ValueError(f"Проверь заголовок и строки {INVENTORY}")
    packages = {}
    for row in rows:
        name, version, reason, source = row.split("\t")
        if (name in packages or not NAME.fullmatch(name) or not version
                or reason not in ("explicit", "dependency") or source not in ("native", "foreign")):
            raise ValueError(f"Ошибка в снимке pacman: {row}")
        packages[name] = version, reason, source
    return packages


def lists(folder):
    result = {}
    for path in sorted((ROOT / folder).glob("*.txt")):
        items = [line.partition("#")[0].strip() for line in path.read_text().splitlines()]
        items = [item for item in items if item]
        if (not items or len(items) != len(set(items)) or not NAME.fullmatch(path.stem)
                or not all(NAME.fullmatch(item) for item in items)):
            raise ValueError(f"Пустой список, повтор или неверное имя в {path}")
        result[path.stem] = items
    return result


def catalog(packages):
    groups, manual, profiles = map(lists, ("groups", "manual", "profiles"))
    if groups.keys() & profiles.keys() or "default" not in profiles:
        raise ValueError("Проверь имена групп и профилей")
    known = set()
    for folder, entries in (("groups", groups), ("manual", manual), ("excluded", lists("excluded"))):
        for group, items in entries.items():
            for name in items:
                if name in known or name not in packages:
                    raise ValueError(f"{folder}/{group}: повтор или нет в снимке: {name}")
                if folder == "groups" and packages[name][2] == "foreign":
                    raise ValueError(f"Проверь источник {name} и перенеси в manual/")
                known.add(name)
    missing = {n for n, (_, reason, _) in packages.items() if reason == "explicit"} - known
    if missing:
        raise ValueError("Распредели по groups/, manual/ или excluded/: " + " ".join(sorted(missing)))
    for profile, items in profiles.items():
        if set(items) - groups.keys():
            raise ValueError(f"Неизвестная группа в profiles/{profile}.txt")
    if set(profiles.get("full", [])) != groups.keys():
        raise ValueError("Профиль full должен содержать все группы")
    return groups, manual, profiles


def select(groups, profiles, names):
    selected = set()
    for name in names:
        for group in profiles.get(name, [name]):
            if group not in groups:
                raise ValueError(f"Нет группы или профиля «{group}». См. команду list")
            selected.update(groups[group])
    return selected


def report(label, names):
    print(f"{label} ({len(names)})", *sorted(names))


def diff(saved, live):
    common = saved.keys() & live.keys()
    missing = saved.keys() - live.keys()
    # Keep the inventory usable while a new snapshot is being classified.
    try:
        groups, manual, profiles = catalog(saved)
    except ValueError as error:
        print(f"Распределение не проверено: {error}", file=sys.stderr)
        report("Отсутствуют явные", {n for n in missing if saved[n][1] == "explicit"})
    else:
        default = select(groups, profiles, ["default"])
        extra = select(groups, profiles, ["full"]) - default
        report("Нет из профиля default", missing & default)
        report("Нет из остальных групп full", missing & extra)
        report("Нет из ручных списков", missing & set().union(*manual.values()))
        report("Нет из исключённых (ожидаемо)", missing & set().union(*lists("excluded").values()))
    report("Новые явные", {n for n in live.keys() - saved.keys() if live[n][1] == "explicit"})
    report("Сменили причину установки", {n for n in common if saved[n][1] != live[n][1]})
    report("Сменили native/foreign", {n for n in common if saved[n][2] != live[n][2]})
    print("Отсутствует зависимостей из снимка:",
          sum(saved[n][1] == "dependency" for n in saved.keys() - live.keys()))
    print("Новых зависимостей:",
          sum(live[n][1] == "dependency" for n in live.keys() - saved.keys()))
    print("Другие версии:", sum(saved[n][0] != live[n][0] for n in common))


def restore(selected, install, available_only):
    installed = set(query("-Qq"))
    missing = selected - installed
    available = set(query("-Slq")) if missing else set()
    targets = sorted(missing & available)
    unavailable = missing - available
    print(f"Выбрано {len(selected)}, уже установлено {len(selected & installed)}")
    report("К установке", targets)
    report("Нет в подключённых репозиториях", unavailable)
    if not install:
        return
    if unavailable and not available_only:
        raise ValueError("Установка отменена. Для пропуска недоступных добавь --available-only")
    if targets:
        if os.geteuid() == 0:
            raise ValueError("Запускай скрипт от обычного пользователя")
        print("Проверь транзакцию pacman перед подтверждением.", flush=True)
        subprocess.run(["sudo", "pacman", "-S", "--needed", "--", *targets], check=True)
        remaining = selected - unavailable - set(query("-Qq"))
        if remaining:
            raise ValueError("После установки отсутствуют: " + " ".join(sorted(remaining)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="показать профили и группы")
    commands.add_parser("check", help="проверить списки и покрытие снимка без pacman")
    commands.add_parser("manual", help="показать недостающие пакеты для ручной проверки")
    commands.add_parser("diff", help="сравнить снимок с этим компьютером")
    commands.add_parser("snapshot", help="вывести полный снимок pacman в TSV")
    for command, help_text in (("plan", "показать план"), ("install", "поставить недостающие")):
        sub = commands.add_parser(command, help=help_text)
        sub.add_argument("names", nargs="*" if command == "plan" else "+", metavar="PROFILE_OR_GROUP")
        if command == "install":
            sub.add_argument("--available-only", action="store_true", help="пропустить недоступные")
    args = parser.parse_args()
    if args.command == "snapshot":
        snapshot(current())
        return
    saved = baseline()
    if args.command == "diff":
        diff(saved, current())
        return
    groups, manual, profiles = catalog(saved)
    if args.command == "list":
        for name, items in profiles.items():
            print(f"{name} ({len(select(groups, profiles, [name]))}):", *items)
        for label, entries in (("Группы", groups), ("Вручную", manual)):
            print(label, *(f"{name}({len(items)})" for name, items in entries.items()))
    elif args.command == "manual":
        installed = set(query("-Qq"))
        for name, items in manual.items():
            report(name, set(items) - installed)
    elif args.command == "check":
        print(f"OK. В снимке {len(saved)}, в группах {sum(map(len, groups.values()))}, "
              f"вручную {sum(map(len, manual.values()))}, "
              f"исключено {sum(map(len, lists('excluded').values()))}")
    else:
        selected = select(groups, profiles, args.names or ["default"])
        restore(selected, args.command == "install", getattr(args, "available_only", False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
