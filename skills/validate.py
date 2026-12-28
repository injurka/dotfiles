"""Offline checks for the checkout. Never read or modify the installed profiles."""
import re
import sys
from pathlib import Path
from urllib.parse import unquote

sys.dont_write_bytecode = True

try:
    import yaml
except ImportError:
    sys.exit("Для проверки YAML нужен PyYAML (пакет python-yaml в Arch Linux).")

from codex import NAMES

ROOT = Path(__file__).resolve().parents[1]


def markdown_links(text):
    """Inline local links used in these guides, outside fenced examples."""
    fence = None
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            marker = line.lstrip()[:3]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
        elif not fence:
            for href in re.findall(r"\]\(([^)]+)\)", line):
                if not re.match(r"(?:[a-zA-Z][\w+.-]*:|//|#)", href):
                    yield unquote(re.split("[?#]", href)[0])


def validate_skill(path, managed):
    name = path.parent.name
    head, sep, body = path.read_text().partition("\n---\n")
    if not head.startswith("---\n") or not sep or not body.strip():
        raise ValueError("Нет заголовка или инструкции")
    meta = yaml.safe_load(head[4:])
    if not isinstance(meta, dict) or meta.get("name") != name or len(name) > 64 or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        raise ValueError("Проверь имя навыка и каталога")
    desc = meta.get("description")
    if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024 or "[TODO" in desc:
        raise ValueError("Проверь описание навыка")
    if managed:
        extra = set(meta) - {"name", "description", "license", "metadata", "allowed-tools"}
        if extra or "<" in desc or ">" in desc:
            raise ValueError("Проверь поля заголовка Codex и угловые скобки в описании")
    interface = path.parent / "agents/openai.yaml"
    if not managed and not interface.exists():
        return
    config = yaml.safe_load(interface.read_text())
    ui = config.get("interface") if isinstance(config, dict) else None
    if not isinstance(ui, dict) or not all(isinstance(ui.get(key), str) and ui[key].strip()
                                          for key in ("display_name", "short_description", "default_prompt")):
        raise ValueError("Проверь поля agents/openai.yaml")
    if not 25 <= len(ui["short_description"]) <= 64:
        raise ValueError("Длина short_description должна быть от 25 до 64 символов")
    if not re.search(r"\$" + re.escape(name) + r"(?![\w-])", ui["default_prompt"]):
        raise ValueError(f"В default_prompt нет точного вызова ${name}")


def validate(root=ROOT):
    errors = []
    skills = root / "skills"
    if len(set(NAMES)) != len(NAMES):
        errors.append("Повтор в списке навыков Codex")
    entries = sorted(skills.glob("*/SKILL.md")) + sorted((root / "end4/skills").glob("*/SKILL.md"))
    for entry in entries:
        try:
            validate_skill(entry, entry.parent.name in NAMES)
        except (ValueError, OSError, yaml.YAMLError) as error:
            errors.append(f"{entry.relative_to(root)}: {error}")

    # Check only maintained guides. Do not descend into personal or generated directories.
    guides = {root / "readme.md", root / "AGENTS.md", skills / "readme.md", skills / "catalog.md"}
    for folder in ("packages", "development", "services", "refind", "end4"):
        guides.update((root / folder).glob("*.md"))
    guides.update((root / "services/optional").glob("*/readme.md"))
    guides.update(entries)
    references = {ref for entry in entries for ref in (entry.parent / "references").rglob("*.md")}
    graph = {}
    count = 0
    for doc in sorted(guides | references):
        targets = set()
        graph[doc] = targets
        if not doc.is_file():
            errors.append(f"Нет {doc.relative_to(root)}")
            continue
        for href in markdown_links(doc.read_text()):
            count += 1
            target = (doc.parent / href).resolve()
            if not target.is_relative_to(root) or not target.exists():
                errors.append(f"{doc.relative_to(root)} → {href}")
            targets.add(target)
    for name in NAMES:
        entry = skills / name / "SKILL.md"
        if not entry.is_file() or entry not in graph[skills / "readme.md"]:
            errors.append(f"Нет навыка {name} или ссылки на него из skills/readme.md")
        if entry not in graph[skills / "catalog.md"]:
            errors.append(f"Нет ссылки на {name} в skills/catalog.md")
    reachable = set(entries)
    queue = list(entries)
    while queue:
        for target in graph[queue.pop()] & references:
            if target not in reachable:
                reachable.add(target)
                queue.append(target)
    for ref in sorted(references - reachable):
        errors.append(f"Нет пути из SKILL.md к {ref.relative_to(root)}")
    print(f"Навыки: {len(entries)}, в наборах Codex: {len(NAMES)}, локальные ссылки: {count}")
    return errors


if __name__ == "__main__":
    problems = validate()
    for message in problems:
        print(message, file=sys.stderr)
    sys.exit(int(bool(problems)))
