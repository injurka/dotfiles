#!/usr/bin/env bash
# Сверяем только имена включённых юнитов. Ничего не включаем и не запускаем.
set -euo pipefail
export LC_ALL=C
cd -- "$(dirname -- "$0")"

categories=(core network gaming optional)
if (( $# )); then
    categories=("$@")
fi
for category in "${categories[@]}"; do
    case "$category" in
        core|network|gaming|optional) ;;
        *) echo "Использование: $0 [core] [network] [gaming] [optional]" >&2; exit 2 ;;
    esac
done

print_units() {
    if [[ -n "$1" ]]; then printf '%s\n' "$1"; fi
}

failed=0
for scope in system user; do
    files=()
    for category in "${categories[@]}"; do
        if [[ -f "$category/$scope.txt" ]]; then
            files+=("$category/$scope.txt")
        fi
    done
    if (( ${#files[@]} )); then
        expected=$(sort -u "${files[@]}")
    else
        expected=""
    fi
    if (( $# )) && [[ -z "$expected" ]]; then continue; fi
    printf '[%s]\n' "$scope"
    if ! enabled=$(systemctl "--$scope" list-unit-files --state=enabled --no-legend --no-pager --plain |
        awk 'NF {print $1}' | sort -u); then
        printf 'Не удалось получить список systemd (%s). Сравнение пропущено.\n' "$scope" >&2
        failed=1
        continue
    fi
    comm -23 <(print_units "$expected") <(print_units "$enabled") | sed 's/^/- /'
    if (( $# == 0 )); then
        comm -13 <(print_units "$expected") <(print_units "$enabled") | sed 's/^/+ /'
    fi
done
exit "$failed"
