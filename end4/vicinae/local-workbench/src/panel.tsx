import { existsSync } from "node:fs";
import {
  Action,
  ActionPanel,
  List,
  confirmAlert,
  showToast,
  Toast,
} from "@vicinae/api";
import { useEffect, useState } from "react";
import { readFileSync, readlinkSync, readdirSync } from "node:fs";
import { homedir } from "node:os";
import { join, basename, dirname } from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { launch, projects } from "./local";
const home = homedir(),
  vault = join(home, "Documents/obsidian-mark"),
  hypr = join(home, ".config/hypr");
const text = (p: string) => {
  try {
    return readFileSync(p, "utf8").trim();
  } catch {
    return "";
  }
};
const run = async (cmd: string, ...args: string[]) =>
  (await promisify(execFile)(cmd, args, { timeout: 8000, maxBuffer: 16000000 }))
    .stdout;
type Task = { label: string; cmd: string[]; ask?: boolean };
type Row = { title: string; info?: string; tasks: Task[] };
const task = (label: string, ...cmd: string[]): Task => ({ label, cmd });
const row = (title: string, ...cmd: string[]): Row => ({
  title,
  tasks: [task(title, ...cmd)],
});
const obs = (path: string) =>
  "obsidian://open?vault=obsidian-mark&file=" + encodeURIComponent(path);
async function load(mode: string): Promise<Row[]> {
  switch (mode) {
    case "obsidian-search":
      return (
        await run(
          "fd",
          "--type",
          "f",
          "--extension",
          "md",
          "--absolute-path",
          "--no-ignore",
          ".",
          vault,
        )
      )
        .split("\n")
        .filter(Boolean)
        .map((f) => {
          let path = f.slice(vault.length + 1);
          return {
            title: basename(f, ".md"),
            info: dirname(path),
            tasks: [
              task("Открыть заметку", "obsidian", obs(path)),
              task("Показать в Dolphin", "dolphin", "--select", f),
            ],
          };
        });
    case "trip-scheduler": {
      const dir = "Personal Note/Travel";
      return [
        row("Открыть Trip Scheduler", "gtk-launch", "trip-scheduler"),
        ...readdirSync(join(vault, dir), { withFileTypes: true })
          .filter((x) => x.isDirectory() && !x.name.startsWith("."))
          .map((x) => ({
            title: x.name,
            info: "Obsidian",
            tasks: [
              task(
                "Показать заметки",
                "obsidian",
                "obsidian://search?vault=obsidian-mark&query=" +
                  encodeURIComponent('path:"' + dir + "/" + x.name + '/"'),
              ),
              task("Открыть папку", "dolphin", join(vault, dir, x.name)),
            ],
          })),
      ];
    }
    case "git-dashboard": {
      const result: Row[] = [];
      for (const p of projects().filter((p) => p.branch)) {
        let info = "Статус недоступен";
        try {
          const changes = (
            await run(
              "git",
              "--no-optional-locks",
              "-C",
              p.dir,
              "status",
              "--porcelain",
              "--untracked-files=normal",
            )
          ).trimEnd();
          info = changes ? changes.split("\n").length + " изм." : "Чисто";
        } catch {}
        result.push({
          title: p.name,
          info: [p.location, p.branch, info].join(" · "),
          tasks: [
            task("Открыть LazyGit", "kitty", "--directory", p.dir, "lazygit"),
            task("Открыть VS Code", "code", p.dir),
          ],
        });
      }
      return result.sort(
        (a, b) =>
          Number(a.info?.endsWith("Чисто")) - Number(b.info?.endsWith("Чисто")),
      );
    }
    case "codex-sessions": {
      const rows = new Map<string, Row>();
      const threads = new Map<string, { cwd: string; archived: number }>();
      const codexDir = join(home, ".codex");
      const db = existsSync(codexDir)
        ? readdirSync(codexDir)
            .filter((name) => /^state_\d+\.sqlite$/.test(name))
            .sort((a, b) => a.localeCompare(b, "en", { numeric: true }))
            .pop()
        : undefined;
      if (db) {
        try {
          const output = await run(
            "sqlite3",
            "-readonly",
            "-json",
            join(codexDir, db),
            "SELECT id, cwd, archived FROM threads",
          );
          for (const thread of JSON.parse(output || "[]")) {
            threads.set(thread.id, thread);
          }
        } catch {
          throw new Error("Не удалось прочитать статусы сессий Codex из SQLite");
        }
      }
      for (const line of text(join(codexDir, "session_index.jsonl"))
        .split("\n")
        .reverse()) {
        try {
          const { id, thread_name, updated_at } = JSON.parse(line);
          if (!/^[a-f0-9-]{36}$/.test(id) || rows.has(id)) continue;
          const thread = threads.get(id);
          if (thread?.archived === 1) continue;
          const cwd = thread?.cwd;
          rows.set(id, {
            title: thread_name || id,
            info: [cwd?.replace(home, "~"), updated_at?.slice(0, 10)]
              .filter(Boolean)
              .join(" · "),
            tasks: [
              task(
                "Продолжить в Codex CLI",
                "kitty",
                "--directory",
                cwd && existsSync(cwd) ? cwd : home,
                join(home, ".local/bin/codex"),
                "resume",
                id,
              ),
            ],
          });
        } catch {}
      }
      return [...rows.values()];
    }
    case "monitor-profiles":
      return [
        row(
          "HDR ↔ SDR · " +
            text(join(hypr, ".state/color_profile")).toUpperCase(),
          join(hypr, "scripts/switch_monitors_profile.sh"),
        ),
        row(
          "27″ ↔ 32″ · " + text(join(hypr, ".state/size_profile")) + "″",
          join(hypr, "scripts/switch_monitors_size.sh"),
        ),
        row("Параметры мониторов", "kitty", "--hold", "hyprctl", "monitors"),
      ];
    case "end4-control":
      return [
        row(
          "Настройки end-4",
          "qs",
          "-p",
          join(home, ".config/quickshell/ii/settings.qml"),
        ),
        row(
          "Выбрать обои",
          "qs",
          "-c",
          "ii",
          "ipc",
          "call",
          "wallpaperSelector",
          "toggle",
        ),
        row(
          "Следующие обои",
          join(hypr, "custom/scripts/end4-wallpaper-cycle.py"),
          "next",
        ),
        row(
          "Предыдущие обои",
          join(hypr, "custom/scripts/end4-wallpaper-cycle.py"),
          "prev",
        ),
        row(
          "Показать или скрыть панель",
          "qs",
          "-c",
          "ii",
          "ipc",
          "call",
          "bar",
          "toggle",
        ),
      ];
    case "docker-manager": {
      let ps: string;
      try {
        ps = await run("docker", "ps", "-a", "--format", "{{json .}}");
      } catch {
        return [
          row(
            "Docker недоступен · Открыть Docker Desktop",
            "gtk-launch",
            "docker-desktop",
          ),
          row("Диагностика", "kitty", "--hold", "docker", "info"),
        ];
      }
      return ps
        .split("\n")
        .filter(Boolean)
        .map((s) => {
          const c = JSON.parse(s);
          return {
            title: c.Names,
            info: c.Status + " · " + c.Image,
            tasks: [
              task(
                "Логи",
                "kitty",
                "--hold",
                "docker",
                "logs",
                "--tail",
                "150",
                "-f",
                c.ID,
              ),
              ...(c.State === "running" ? ["stop", "restart"] : ["start"]).map(
                (op) => ({
                  ...task(
                    "Docker " + op,
                    "kitty",
                    "--hold",
                    "docker",
                    op,
                    c.ID,
                  ),
                  ask: true,
                }),
              ),
            ],
          };
        });
    }
    case "dev-servers": {
      const found = new Map<string, Row>();
      for (const l of (await run("ss", "-H", "-ltnp")).split("\n")) {
        const port = l.trim().split(/\s+/)[3]?.split(":").pop(),
          m = l.match(/"([^"]+)",pid=(\d+)/);
        if (!port || !m || !/^\d+$/.test(port)) continue;
        const [, app, pid] = m;
        let dir = "";
        try {
          dir = readlinkSync("/proc/" + pid + "/cwd");
        } catch {
          continue;
        }
        if (
          !dir.startsWith(home + "/my/") &&
          !/^(node|bun|deno|vite|next-server|python[0-9.]*|php|ruby|uvicorn|java|dotnet|cargo|go)$/.test(
            app,
          )
        )
          continue;
        const url = "http://localhost:" + port;
        found.set(pid + ":" + port, {
          title: basename(dir) + " · :" + port,
          info: app + " #" + pid,
          tasks: [
            task("Открыть localhost", "xdg-open", url),
            task("Открыть проект", "code", dir),
            { ...task("Остановить процесс", "kill", "-TERM", pid), ask: true },
          ],
        });
      }
      return [...found.values()];
    }
    default:
      return [];
  }
}
export function Panel({ mode }: { mode: string }) {
  const [rows, setRows] = useState<Row[]>([]),
    [busy, setBusy] = useState(true),
    [query, setQuery] = useState(""),
    [err, setErr] = useState("");
  useEffect(() => {
    load(mode)
      .then(setRows)
      .catch((e) => setErr(e.message))
      .finally(() => setBusy(false));
  }, [mode]);
  const words = query.toLowerCase().split(/\s+/);
  const items = rows
    .filter((r) =>
      words.every((w) =>
        (r.title + " " + (r.info ?? "")).toLowerCase().includes(w),
      ),
    )
    .slice(0, 150);
  return (
    <List
      isLoading={busy}
      filtering={false}
      onSearchTextChange={setQuery}
      searchBarPlaceholder={busy ? "Загрузка…" : "Поиск · " + rows.length}
    >
      {!busy && !items.length && (
        <List.EmptyView title={err || "Ничего не найдено"} />
      )}
      {items.map((r, i) => (
        <List.Item
          key={r.title + i}
          title={r.title}
          subtitle={r.info}
          actions={
            <ActionPanel>
              {r.tasks.map((t) => (
                <Action
                  key={t.label}
                  title={t.label}
                  onAction={async () => {
                    if (
                      t.ask &&
                      !(await confirmAlert({
                        title: t.label,
                        message: r.title + " · " + r.info,
                      }))
                    )
                      return;
                    const [app, ...args] = t.cmd;
                    if (app === "kill") {
                      try {
                        const pid = args[1];
                        const current = await run("ss", "-H", "-ltnp");
                        if (
                          !current
                            .split("\n")
                            .some(
                              (l) =>
                                l.includes("pid=" + pid + ",") &&
                                l.includes(
                                  ":" + r.title.split(":").pop() + " ",
                                ),
                            )
                        )
                          throw Error("Процесс уже изменился");
                        await run(app, ...args);
                        setRows(rows.filter((x) => x.info !== r.info));
                        return;
                      } catch (e) {
                        await showToast({
                          style: Toast.Style.Failure,
                          title: String(e),
                        });
                        return;
                      }
                    }
                    await launch(app, ...args);
                  }}
                />
              ))}
            </ActionPanel>
          }
        />
      ))}
    </List>
  );
}
