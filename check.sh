#!/usr/bin/env bash
# Сверка без записи. Различия на другом ПК допустимы.
set -euo pipefail
cd -- "$(dirname -- "$0")"
./packages/preset.py diff
./services/check.sh

echo '[fonts]'
for font in Inter 'Maple Mono'; do
    actual=$(fc-match -f '%{family[0]}' "$font")
    [[ "$actual" == "$font" ]] || echo "$font → $actual"
done

echo '[config]'
config=${XDG_CONFIG_HOME:-$HOME/.config}
python3 end4/qt6-fonts.py "$config"
python3 end4/monitor-profile.py
for file in fish/conf.d/end4-git-aliases.fish systemd/user/voice-assistant.service; do
    cmp -s "end4/home/.config/$file" "$config/$file" || echo "Отличается или отсутствует $file"
done
for file in "$config/fish/config.fish" "$HOME/.gitconfig" "$config"/Code/User/{settings,keybindings}.json; do
    [[ -s "$file" ]] || echo "Нет или пуст $file"
done

python3 - "$config" <<'PYTHON'
import json, sys
from pathlib import Path
def main_font(root):
    path = Path(root) / "illogical-impulse/config.json"
    if path.is_file():
        return json.loads(path.read_text()).get("appearance", {}).get("fonts", {}).get("main")
if main_font(sys.argv[1]) != main_font("end4/home/.config"):
    print("Отличается или отсутствует основной шрифт Quickshell")
PYTHON

if command -v bun >/dev/null; then
    bun - "$config" <<'JS'
const read = async path => Bun.JSONC.parse(await Bun.file(path).text())
for (const name of ["settings", "keybindings"]) {
    const path = process.argv[2] + "/Code/User/" + name + ".json"
    if (!Bun.file(path).size) continue
    const saved = await read("development/vscode/" + name + ".json")
    const live = await read(path)
    if (!Bun.deepEquals(saved, name === "settings"
        ? Object.fromEntries(Object.keys(saved).map(key => [key, live[key]]))
        : live)) console.log("Отличается " + name + ".json")
}
JS
else
    echo 'Без Bun содержимое VS Code не сверяется'
fi
