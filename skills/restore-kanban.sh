#!/usr/bin/env bash
# Copy only missing skills into an existing installation.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
profile="$HOME/.hermes/profiles/swarm-pumper"
copy_skill() {
    local name="$1" root="$2" target="$2/$1"
    if [[ -e "$target" || -L "$target" ]]; then
        printf 'Пропуск существующего пути %s\n' "$target"
        return
    fi
    mkdir -p "$root"
    mkdir "$target"
    cp -R "$here/$name/." "$target/"
    printf 'Установлено %s\n' "$target"
}
codex_home="${CODEX_HOME:-$HOME/.codex}"
if [[ -d "$codex_home" ]]; then
    copy_skill hermes-kanban-routing "$codex_home/skills"
else
    echo 'Codex не найден'
fi
if [[ -d "$profile" ]]; then
    for name in hermes-kanban-routing hermes-kanban-campaigns; do
        copy_skill "$name" "$profile/skills/autonomous-ai-agents"
    done
else
    echo 'Профиль swarm-pumper не найден'
fi
