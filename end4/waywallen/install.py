"""Install pinned releases and seed a fresh Waywallen library only."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import tempfile
import zipfile

root = Path(__file__).resolve().parent
home = Path.home()
data = Path(os.getenv("XDG_DATA_HOME") or home / ".local/share") / "waywallen"
config = Path(os.getenv("XDG_CONFIG_HOME") or home / ".config") / "waywallen/config.toml"
app = home / "Applications/waywallen-0.7.1-x86_64.AppImage"
plugin = data / "plugins/org.waywallen.open-wallpaper-engine"
db = data / "waywallen-v2.db"


def fetch(repo, version, name, digest, dest):
    url = f"https://github.com/waywallen/{repo}/releases/download/v{version}/{name}"
    subprocess.run(["curl", "-fLsS", "--retry", "3", "-o", dest, url], check=True)
    with dest.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise SystemExit(f"SHA256 mismatch: {name}")


def seed(tmp):
    # Let the pinned daemon create its own schema, isolated from the live session.
    runtime = tmp / "run"
    runtime.mkdir(mode=0o700)
    env = dict(PATH=os.environ["PATH"], HOME=str(tmp), XDG_RUNTIME_DIR=str(runtime))
    result = subprocess.run(["dbus-run-session", "--", "timeout", "-k", "3", "5",
                             app, "--appimage-extract-and-run", "--no-display",
                             "--no-restore", "--no-tray", "--no-ui"], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    fresh = tmp / ".local/share/waywallen" / db.name
    if result.returncode not in (0, 124) or not fresh.is_file():
        raise SystemExit("Waywallen initialization failed\n" + result.stderr.decode(errors="replace")[-1200:])

    asset = json.loads((root / "scene/.waywallen/asset.json").read_text())
    uid, info = asset["remote_id"], asset["metadata"]
    library = data / "remote/sketchfab"
    with sqlite3.connect(fresh) as conn:
        source = conn.execute("INSERT INTO source_plugin(name,version) VALUES('sketchfab','0.1.0')").lastrowid
        lib = conn.execute("INSERT INTO library(plugin_id,path,name,metadata) VALUES(?,?,'sketchfab',?)",
                           (source, str(library), '{"waywallen.managed":"remote"}')).lastrowid
        item = conn.execute("""INSERT INTO item(plugin_id,library_id,path,type,display_name,
            preview_path,external_id,size,web_url) VALUES(?,?,?,?,?,?,?,?,?)""",
            (source, lib, f"{uid}/scene.gltf", "gltf", info["title"], f"{uid}/.waywallen/preview",
             uid, info["size"], info["web_url"])).lastrowid
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()
    template = (root / "config.toml").read_text()
    config.parent.mkdir(parents=True, exist_ok=True)
    if not (library / uid).exists():
        shutil.copytree(root / "scene", library / uid)
    os.link(fresh, db)
    with config.open("x") as out:
        out.write(template.replace("[global]", f'[global]\nlast_wallpaper = "{item}"'))


if platform.machine() != "x86_64":
    raise SystemExit("Waywallen snapshot requires x86_64")
if not app.exists():
    app.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=app.parent) as work:
        binary = Path(work) / app.name
        fetch("waywallen", "0.7.1", app.name,
              "7a82f2de03827287f0a79180415037d4b6724e3ed2a177d5042e190acf94fa19", binary)
        binary.chmod(0o755)
        os.link(binary, app)
if plugin.is_dir() and (db.exists() or config.exists()):
    print("Waywallen: keeping existing library and settings")
    raise SystemExit(0)
plugin.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=data) as work:
    tmp = Path(work)
    if not plugin.exists():
        archive = tmp / "plugin.zip"
        fetch("open-wallpaper-engine", "0.4.2", "open-wallpaper-engine-0.4.2-linux-x86_64.zip",
              "9c392469e002912d62dbcd96a6b06401f1ce6028041c4767371eed94e898e227", archive)
        with zipfile.ZipFile(archive) as package:
            for entry in package.infolist():
                path = Path(package.extract(entry, tmp / "plugin"))
                if entry.external_attr >> 16 & 0o111:
                    path.chmod(0o755)
        (tmp / "plugin").rename(plugin)
    if not db.exists() and not config.exists():
        seed(tmp)
    else:
        print("Waywallen: keeping existing library and settings")
