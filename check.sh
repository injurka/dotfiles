#!/usr/bin/env bash
# Differences in the host inventory are informational. A failed check is not.
set -euo pipefail
cd -- "$(dirname -- "$0")"
export PYTHONDONTWRITEBYTECODE=1

usage() {
    cat <<'HELP'
./check.sh [--system | --repo | --skills | --all]
  --system  Пакеты, systemd, шрифты и настройки этого ПК (по умолчанию)
  --repo    Проверки репозитория и тесты с изолированными профилями
  --skills  Сверка установленных навыков Codex на этом ПК
  --all     Все разделы, включая полный каталог и профиль Hermes
HELP
}

failed=()
run() {
    local section=$1
    shift
    printf '\n[%s]\n' "$section"
    if ! "$@"; then
        printf 'Не пройдена проверка «%s».\n' "$section" >&2
        failed+=("$section")
    fi
}

fonts() {
    local actual font
    for font in Inter 'Maple Mono'; do
        actual=$(fc-match -f '%{family[0]}' "$font") || return 1
        [[ "$actual" == "$font" ]] || echo "$font → $actual"
    done
}

config_files() {
    local config=$1 file
    for file in fish/conf.d/end4-git-aliases.fish systemd/user/voice-assistant.service; do
        cmp -s "end4/home/.config/$file" "$config/$file" || echo "Отличается или отсутствует $file"
    done
    for file in "$config/fish/config.fish" "$HOME/.gitconfig" "$config"/Code/User/{settings,keybindings}.json; do
        [[ -s "$file" ]] || echo "Нет или пуст $file"
    done
}

shell_font() {
    python3 - "$1" <<'PYTHON'
import json, sys
from pathlib import Path

def main_font(root):
    path = Path(root) / "illogical-impulse/config.json"
    if path.is_file():
        try:
            return json.loads(path.read_text()).get("appearance", {}).get("fonts", {}).get("main")
        except (AttributeError, ValueError):
            sys.exit(f"Проверь формат {path}")

if main_font(sys.argv[1]) != main_font("end4/home/.config"):
    print("Отличается или отсутствует основной шрифт Quickshell")
PYTHON
}

system_checks() {
    local config=${XDG_CONFIG_HOME:-$HOME/.config}
    run 'pacman' ./packages/preset.py diff
    run 'systemd' ./services/check.sh
    run 'Шрифты' fonts
    run 'Qt 6' python3 end4/qt6-fonts.py "$config"
    run 'Мониторы' python3 end4/monitor-profile.py
    run 'Файлы настроек' config_files "$config"
    run 'Quickshell' shell_font "$config"
    if command -v bun >/dev/null; then
        run 'VS Code' bun --no-env-file development/check-vscode.mjs "$config"
    else
        echo 'Без Bun содержимое VS Code не сверяется'
    fi
}

shell_syntax() {
    local script count=0 errors=0
    for script in check.sh services/check.sh skills/*.sh end4/install.sh; do
        bash -n "$script" || errors=1
        ((count += 1))
    done
    echo "Проверено скриптов: $count"
    return "$errors"
}

repo_checks() {
    run 'Синтаксис Bash' shell_syntax
    run 'Списки pacman' ./packages/preset.py check
    run 'Инструкции и навыки' python3 skills/validate.py
    run 'Тесты пакетов' python3 -m unittest discover -s packages
    run 'Тесты установки и диагностики' python3 -m unittest discover -s tests
    if command -v node >/dev/null; then
        run 'Тесты Quickshell' node --test end4/tests/*.cjs
    else
        echo 'Без Node.js пропущены тесты JavaScript для Quickshell'
    fi
    local calendar_python=${XDG_DATA_HOME:-$HOME/.local/share}/ii-calendar/venv/bin/python
    if [[ ! -x "$calendar_python" ]]; then calendar_python=python3; fi
    if "$calendar_python" -B -c 'import icalendar, recurring_ical_events' 2>/dev/null; then
        run 'Тесты ICS' "$calendar_python" -B end4/tests/work-calendar.py
    else
        echo 'Без библиотек календаря пропущены тесты ICS. См. end4/readme.md'
    fi
}

if (( $# > 1 )); then usage >&2; exit 2; fi
case "${1:---system}" in
    --system) system_checks ;;
    --repo) repo_checks ;;
    --skills) run 'Codex' python3 skills/codex.py check ;;
    --all) repo_checks; system_checks; run 'Codex и Hermes' python3 skills/catalog.py check ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
if (( ${#failed[@]} )); then
    printf '\nТребуют внимания: %s\n' "${failed[*]}" >&2
    exit 1
fi
printf '\nПроверки завершены.\n'
