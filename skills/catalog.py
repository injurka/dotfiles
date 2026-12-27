"""Read-only inventory. Only 'snapshot' is intended for version control."""
import argparse
import difflib
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

from skill_bundle import DEST as CODEX

HERE = Path(__file__).resolve().parent
HOME = Path.home()
SHARED = HOME / ".agents/skills"
HERMES = HOME / ".hermes"
SWARM = HERMES / "profiles/swarm-pumper/skills"
ROUTING = "hermes-kanban-routing"
CAMPAIGNS = "hermes-kanban-campaigns"


def load(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def files(root):
    for pattern in ("*/SKILL.md", "*/*/SKILL.md"):
        for path in sorted(root.glob(pattern)):
            if path.is_file() and not any(x.startswith(".") for x in path.relative_to(root).parts):
                yield path


def snapshot():
    sources = load(SHARED.parent / ".skill-lock.json").get("skills", {})
    rows = ["# Установленные навыки", "",
            "Снимок основных каталогов. [Проверка и восстановление](readme.md).", ""]
    disabled = set((HERE / "swarm-disabled.txt").read_text().split())
    for title, root in (("Codex", CODEX), ("Общие", SHARED), ("Hermes · swarm-pumper", SWARM)):
        paths = list(files(root))
        if not paths:
            raise SystemExit(f"Пустой или недоступный каталог {root}")
        rows.extend([f"## {title} · {len(paths)}", ""])
        for path in paths:
            key = path.parent.name
            label = f"`{key}`"
            origin = ""
            if root == SHARED:
                source = sources.get(key, {}).get("source")
                if source in {"firecrawl/cli", "firecrawl/skills", "firecrawl/firecrawl-workflows"}:
                    origin = f" · [{source}](https://github.com/{source})"
                elif key in ("hindsight-coding-agent", "hindsight-coding-agent-setup"):
                    origin = " · [Hindsight](../services/optional/hindsight/)"
            elif (HERE / key / "SKILL.md").is_file():
                label = f"[{key}]({key}/SKILL.md)"
            if root == SWARM:
                origin = " · " + str(path.parent.parent.relative_to(root))
                if key in disabled:
                    origin += " · отключён по плану"
            rows.append("- " + label + origin)
        rows.append("")
    return "\n".join(rows)


def local(used):
    roots = [("Hermes default", HERMES / "skills")]
    roots += [(f"Hermes {p.name}", p / "skills") for p in sorted((HERMES / "profiles").glob("*")) if (p / "skills").is_dir()]
    if not used:
        roots[:0] = [("Codex", CODEX), ("Общие", SHARED)]
    for title, root in roots:
        usage = load(root / ".usage.json") if used else {}
        print(title)
        for path in files(root):
            key = path.parent.name
            if used and not usage.get(key, {}).get("last_used_at"):
                continue
            print("  ", path.parent.relative_to(root))


def check():
    before = (HERE / "catalog.md").read_text().splitlines()
    try:
        changes = list(difflib.unified_diff(before, snapshot().splitlines(), "dotfiles", "local", lineterm=""))
    except (OSError, ValueError, SystemExit) as error:
        changes = [f"Каталог не сверен: {error}"]
    if subprocess.run([sys.executable, "-B", str(HERE / "codex.py"), "check"]).returncode:
        changes.append("Проверь ссылки Codex через python3 skills/codex.py plan")
    for name, root in [(ROUTING, CODEX), (ROUTING, SWARM / "autonomous-ai-agents"),
                       (CAMPAIGNS, SWARM / "autonomous-ai-agents")]:
        for path in sorted((HERE / name).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            installed = root / path.relative_to(HERE)
            if not installed.is_file() or installed.read_bytes() != path.read_bytes():
                changes.append(f"Отсутствует или отличается {installed}")
    if subprocess.run(["bash", str(HERE / "swarm.sh"), "check"]).returncode:
        changes.append("Проверь настройки swarm-pumper")
    print("\n".join(changes) or "Список совпадает. Проверенные файлы своих навыков совпадают.")
    return int(bool(changes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "snapshot", "list", "used"], nargs="?", default="check")
    mode = parser.parse_args().mode
    if mode == "check":
        raise SystemExit(check())
    if mode == "snapshot":
        print(snapshot(), end="")
    else:
        local(mode == "used")
