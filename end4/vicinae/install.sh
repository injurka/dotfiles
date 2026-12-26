#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "$0")" && pwd)"

if [[ ! -x "$HOME/.local/bin/vicinae" ]] && ! command -v vicinae >/dev/null; then
    if pacman -Si vicinae >/dev/null 2>&1; then
        sudo pacman -S --needed vicinae
    else
        yay -S --needed vicinae-bin
    fi
fi
sudo pacman -S --needed gcc pkgconf qt6-base qt6-declarative layer-shell-qt breeze-icons npm

scratch="$(mktemp -d)"
extension_stage=""
trap 'rm -rf -- "$scratch"; if [[ -n "$extension_stage" ]]; then rm -rf -- "$extension_stage"; fi' EXIT
cp "$root"/bridge.{cpp,json} "$scratch/"
(
    cd "$scratch"
    /usr/lib/qt6/moc $(pkg-config --cflags-only-I Qt6Quick Qt6DBus Qt6Network) bridge.cpp -o bridge.moc
    g++ -std=c++23 -shared -fPIC -O2 bridge.cpp -o libend4bridge.so \
        $(pkg-config --cflags --libs Qt6Quick Qt6DBus Qt6Network) -lLayerShellQtInterface
)
plugin="$HOME/.local/opt/vicinae/end4/generic/libend4bridge.so"
mkdir -p -- "$(dirname -- "$plugin")"
plugin_stage="$(mktemp "${plugin}.XXXXXX")"
install -m 755 "$scratch/libend4bridge.so" "$plugin_stage"
mv -fT -- "$plugin_stage" "$plugin"

data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
icons="$data_home/icons/Breeze-Material/index.theme"
if [[ ! -e "$icons" ]]; then
    install -D -m 644 "$root/breeze-material.theme" "$icons"
fi

extensions="$data_home/vicinae/extensions"
if [[ ! -e "$extensions/local-workbench" ]]; then
    cp -R "$root/local-workbench" "$scratch/local-workbench"
    (
        cd "$scratch/local-workbench"
        npm ci
        npm run build -- --out "$scratch/workbench-bundle"
    )
    mkdir -p -- "$extensions"
    extension_stage="$(mktemp -d "$extensions/.local-workbench-XXXXXX")"
    cp -R -- "$scratch/workbench-bundle/." "$extension_stage/"
    mv -nT -- "$extension_stage" "$extensions/local-workbench"
fi
