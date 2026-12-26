import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";
import { spawn } from "node:child_process";
import { closeMainWindow, showToast, Toast } from "@vicinae/api";

function readGitBranch(dir: string): string {
  const marker = join(dir, ".git");
  try {
    let gitDir = marker;
    if (statSync(marker).isFile()) {
      const match = /^gitdir: (.+)$/.exec(readFileSync(marker, "utf8").trim());
      if (!match) return "";
      gitDir = resolve(dir, match[1]);
    }
    const head = readFileSync(join(gitDir, "HEAD"), "utf8").trim();
    if (head.startsWith("ref: refs/heads/")) return head.slice("ref: refs/heads/".length);
    return /^[a-f0-9]{40}(?:[a-f0-9]{24})?$/i.test(head) ? head.slice(0, 8) : head;
  } catch {
    return "";
  }
}

function isRunnableScript(name: string): boolean {
  const label = name.trim();
  return (
    !label.startsWith("-") &&
    /[\p{L}\p{N}]/u.test(label) &&
    !/^[=*_#~─━]{3,}.*[=*_#~─━]{3,}$/.test(label)
  );
}

export function projects() {
  const home = homedir();
  return ["my", "work"].flatMap((rootName) => {
    const root = join(home, rootName);
    if (!existsSync(root)) return [];
    const entries = readdirSync(root, { withFileTypes: true });
    return entries
      .filter((entry) => entry.isDirectory() && !entry.name.startsWith("."))
      .flatMap((entry) => {
        const dir = join(root, entry.name);
        const has = (file: string) => existsSync(join(dir, file));
        if (!has(".git") && !has("package.json") && !has("Cargo.toml")) return [];
        let scripts: string[] = [];
        let manager =
          has("bun.lock") || has("bun.lockb")
            ? "bun"
            : has("pnpm-lock.yaml")
              ? "pnpm"
              : has("yarn.lock")
                ? "yarn"
                : "npm";
        if (has("package.json")) {
          try {
            const pkg = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
            const declared = pkg.packageManager?.split("@")[0];
            if (["bun", "npm", "pnpm", "yarn"].includes(declared)) manager = declared;
            scripts = Object.entries(pkg.scripts ?? {})
              .filter(([name, command]) => isRunnableScript(name) && typeof command === "string" && command.trim())
              .map(([name]) => name)
              .sort();
          } catch {
            /* Leave projects with invalid manifests accessible. */
          }
        }
        return [{
          dir,
          name: entry.name,
          location: "~/" + rootName + "/" + entry.name,
          branch: has(".git") ? readGitBranch(dir) : "",
          manager,
          scripts,
        }];
      });
  });
}

export async function launch(app: string, ...args: string[]) {
  try {
    await new Promise<void>((resolve, reject) => {
      const child = spawn(app, args, { detached: true, stdio: "ignore" });
      child.once("error", reject);
      child.once("spawn", () => {
        child.unref();
        resolve();
      });
    });
    await closeMainWindow();
  } catch (e) {
    await showToast({
      style: Toast.Style.Failure,
      title: "Не удалось запустить " + app,
      message: String(e),
    });
  }
}
