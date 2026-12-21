"""Prepare Hyprland input for the update skill. Never write to the active config."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile

root = Path(__file__).resolve().parent
active = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "hypr"
state = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "end4-update/profiles"
host = socket.gethostname()
mixed = ("custom/general.lua", "custom/personal-keybinds.lua", "hyprland.lua")
patterns = ("monitors*.lua", "monitors*.conf", "workspaces.lua", "workspaces.conf",
            "scripts/*monitor*.sh", ".state/color_profile", ".state/size_profile")


def screens():
    try:
        raw = subprocess.check_output(["hyprctl", "-j", "monitors", "all"],
                                      stderr=subprocess.DEVNULL, timeout=4)
        return {m["name"]: [m["make"], m["model"]] for m in json.loads(raw)}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        return {}


def capture(dest, displays):
    # Keep the first snapshot immutable. Later updates use live files.
    if dest.exists():
        return
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=state) as tmp:
        snapshot = Path(tmp) / "snapshot"
        snapshot.mkdir()
        (snapshot / "screens.json").write_text(json.dumps(displays, indent=2) + "\n")
        for pattern in patterns:
            for src in active.glob(pattern):
                if src.is_file():
                    target = snapshot / "hypr" / src.relative_to(active)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, target)
        for name in mixed:
            src = active / name
            if src.is_file():
                lines = [line for line in src.read_text().splitlines(True)
                         if "hl.monitor(" in line or "switch_monitors_" in line
                         or ("workspace_rule" in line and "monitor" in line)]
                if lines:
                    (snapshot / (src.name + ".rules")).write_text("".join(lines))
        snapshot.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, help="new temporary hypr directory")
    args = parser.parse_args()
    if host in ("", ".", "..") or "/" in host:
        parser.error("invalid hostname")
    displays = screens()
    profile = root / "profiles" / host
    match = profile / "screens.json"
    known = bool(displays) and match.is_file() and displays == json.loads(match.read_text())
    local = state / host
    print(profile if known else local)
    if not args.prepare:
        if known:
            for src in (profile / "hypr").rglob("*"):
                rel = src.relative_to(profile / "hypr")
                if src.is_file() and (not (active / rel).is_file()
                                      or src.read_bytes() != (active / rel).read_bytes()):
                    print(f"Отличается или отсутствует hypr/{rel}")
        return
    if not active.is_dir() or args.prepare.resolve().is_relative_to(active.resolve()):
        parser.error("expected active hypr config and a separate temporary destination")
    if not known:
        capture(local, displays)
    out = Path(shutil.copytree(root / "home/.config/hypr", args.prepare))
    if known:
        shutil.copytree(profile / "hypr", out, dirs_exist_ok=True)
        for name in mixed:
            path = out / name
            text = path.read_text()
            for key in ("bindings", "workspaces"):
                text = text.replace(f"-- @profile:{key}\n", (profile / f"{key}.lua").read_text())
            path.write_text(text)


if __name__ == "__main__":
    main()
