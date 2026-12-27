"""Query the installed Codex CLI. No model request, thread creation or config edits."""
import asyncio
import json
from pathlib import Path


async def query(project):
    proc = await asyncio.create_subprocess_exec(
        "codex", "app-server", "--listen", "stdio://", stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=16 * 1024 * 1024,
    )

    async def send(method, params, request_id=None):
        data = {"method": method, "params": params}
        if request_id is not None:
            data["id"] = request_id
        proc.stdin.write((json.dumps(data) + "\n").encode())
        await proc.stdin.drain()
        if request_id is None:
            return
        while raw := await proc.stdout.readline():
            reply = json.loads(raw)
            if reply.get("id") != request_id or "method" in reply:
                continue
            if "result" not in reply:
                raise SystemExit(f"Codex не выполнил {method}. Проверь версию CLI и доступ к профилю.")
            return reply["result"]
        raise SystemExit(f"Codex завершился до ответа {method}. Проверь доступ к профилю.")

    try:
        await send("initialize", {"clientInfo": {"name": "dotfiles_check", "version": "1.0"}}, 1)
        await send("initialized", {})
        result = await send("skills/list", {"cwds": [str(project)], "forceReload": True}, 2)
        for row in result["data"]:
            if Path(row["cwd"]).resolve() == project:
                return row["skills"]
        raise SystemExit("Codex не вернул индекс для указанного каталога.")
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 2)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()


def discrepancies(skills, names, source):
    for name in names:
        matches = [item for item in skills if item["name"] == name]
        if not matches:
            yield f"{name} отсутствует в индексе"
        elif len(matches) > 1:
            yield f"{name} найден несколько раз. Сверь область действия и локальные правила."
        elif not matches[0]["enabled"]:
            yield f"{name} отключён"
        elif matches[0]["scope"] != "user" or Path(matches[0]["path"]).resolve() != source/name/"SKILL.md":
            yield f"{name} загружен из другого источника. Проверь локальный навык проекта."
        elif not (matches[0].get("interface") or {}).get("displayName"):
            yield f"{name} не имеет отображаемого имени"


def verify(project, names, source):
    project = project.expanduser().resolve()
    if not project.is_dir():
        raise SystemExit(f"Нет каталога проекта {project}")
    try:
        skills = asyncio.run(asyncio.wait_for(query(project), timeout=15))
        errors = list(discrepancies(skills, names, source))
    except FileNotFoundError:
        raise SystemExit("Для проверки индекса нужен исполняемый файл codex в PATH.") from None
    except asyncio.TimeoutError:
        raise SystemExit("Codex не ответил за 15 секунд.") from None
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, BrokenPipeError):
        raise SystemExit("Не удалось прочитать skills/list. Проверь версию Codex CLI.") from None
    print(f"Индекс Codex · {len(names) - len(errors)} из {len(names)} в {project}")
    if errors:
        raise SystemExit("\n".join(errors))
