"""Manage only the two qt6ct font entries. Qt 6 uses 400 for Regular."""
import argparse
from pathlib import Path

FONTS = {
    "fixed": '"CaskaydiaCove Nerd Font Mono,9,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"',
    "general": '"Cantarell,10,-1,5,400,0,0,0,0,0,0,0,0,0,0,1,"',
}


def merge(text):
    lines = text.splitlines(keepends=True)
    missing = FONTS.copy()
    inside = False
    for i, line in enumerate(lines):
        if line.strip().startswith("["):
            if inside:
                break
            inside = line.strip() == "[Fonts]"
        elif inside:
            key, sep, _ = line.partition("=")
            key = key.strip()
            if sep and key in FONTS:
                lines[i] = f"{key}={FONTS[key]}\n"
                missing.pop(key, None)
    else:
        i = len(lines)
    if not inside:
        lines.append("[Fonts]\n")
        i += 1
    lines[i:i] = [f"{key}={value}\n" for key, value in missing.items()]
    return "".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    path = args.config / "qt6ct/qt6ct.conf"
    if args.apply and any(p.is_symlink() for p in (path, *path.parents)):
        raise SystemExit(f"Refusing to write through a symlink: {path}")
    original = path.read_text() if path.exists() else ""
    updated = merge(original + ("\n" if original and not original.endswith("\n") else ""))
    if updated != original:
        if args.apply:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(updated)
        else:
            print(f"Отличаются или отсутствуют настройки шрифтов Qt 6 в {path}")
