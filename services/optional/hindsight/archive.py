#!/usr/bin/env python3
"""Back up a running Hindsight or restore to a fresh Compose instance."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
ADMIN = "/app/api/.venv/bin/hindsight-admin"


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def container_id(operation, explicit):
    if explicit:
        return explicit
    if operation == "backup":
        # The original desktop installation is a standalone container.
        result = subprocess.run(
            ["docker", "inspect", "--format", "{{.State.Running}}", "hindsight"],
            text=True, capture_output=True,
        )
        if result.stdout.strip() == "true":
            return "hindsight"
    result = run(str(ROOT / "stack"), "ps", "-q", "hindsight", text=True, stdout=subprocess.PIPE)
    cid = result.stdout.strip().splitlines()
    if len(cid) != 1:
        raise SystemExit("Start the Compose service hindsight first.")
    return cid[0]


def verify_zip(archive):
    with zipfile.ZipFile(archive) as backup:
        manifest = json.loads(backup.read("manifest.json"))
        if not isinstance(manifest.get("tables"), dict) or "banks" not in manifest["tables"]:
            raise ValueError("Invalid Hindsight backup manifest")
        bad = backup.testzip()
        if bad:
            raise ValueError(f"Corrupt archive member: {bad}")


def backup(cid, target, inside):
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(prefix=".hindsight-backup-", dir=target.parent) as temp:
        local = Path(temp) / "backup.zip"
        run("docker", "exec", cid, ADMIN, "backup", inside)
        run("docker", "cp", f"{cid}:{inside}", local)
        local.chmod(0o600)
        verify_zip(local)
        os.link(local, target)
    print(f"Verified backup: {target}")


def restore(cid, source, inside):
    verify_zip(source)
    # Query the target through its own loopback so changing host ports cannot
    # make the emptiness check run against a different server.
    check = """
import json
from urllib.request import urlopen
with urlopen('http://127.0.0.1:8888/v1/default/banks', timeout=5) as response:
    banks = json.load(response)['banks']
if banks:
    raise SystemExit('Restore requires an empty instance. Found existing memory banks.')
"""
    run("docker", "exec", cid, "python3", "-c", check)
    # docker cp defaults to root ownership. Write as the service user instead.
    with source.open("rb") as stream:
        run("docker", "exec", "-i", cid, "sh", "-c", 'umask 077; cat > "$1"', "sh", inside, stdin=stream)
    run("docker", "exec", cid, ADMIN, "restore", inside, "--yes")
    print("Restore complete. Check the banks in the Hindsight dashboard.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("backup", "restore"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("--container", help="Source container for backup")
    args = parser.parse_args()
    if args.operation == "restore" and args.container:
        parser.error("restore targets the running Compose project")
    if args.archive.suffix != ".zip":
        parser.error("the archive must have a .zip extension")
    os.umask(0o077)
    path = args.archive.expanduser().absolute()
    if args.operation == "backup":
        # Refuse to place raw memory archives inside any Git checkout.
        git = subprocess.run(["git", "-C", path.parent, "rev-parse", "--show-toplevel"], cwd="/", capture_output=True)
        if git.returncode == 0:
            parser.error("choose a backup location outside Git")
    cid = container_id(args.operation, args.container)
    temp = subprocess.check_output(
        ["docker", "exec", cid, "mktemp", "-d", "/tmp/hindsight-archive.XXXXXXXX"],
        text=True,
    ).strip()
    inside = f"{temp}/archive.zip"
    try:
        if args.operation == "backup":
            backup(cid, path, inside)
        else:
            restore(cid, path, inside)
    finally:
        subprocess.run(["docker", "exec", cid, "rm", "-f", "--", inside], check=False)
        subprocess.run(["docker", "exec", cid, "rmdir", "--", temp], check=False)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
