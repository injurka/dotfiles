import { Action, ActionPanel, List, Icon } from "@vicinae/api";
import { projects, launch } from "./local";
import Scripts from "./scripts";

export default function Projects() {
  return (
    <List searchBarPlaceholder="Найти проект в ~/my или ~/work">
      {projects().map((p) => (
        <List.Item
          key={p.dir}
          title={p.name}
          icon={Icon.Folder}
          subtitle={[p.location, p.branch].filter(Boolean).join(" · ")}
          accessories={p.scripts.length ? [{ text: p.manager }] : []}
          actions={
            <ActionPanel>
              <Action
                title="Открыть в VS Code"
                onAction={() => launch("code", p.dir)}
              />
              <Action
                title="Открыть в Kitty"
                shortcut={{ modifiers: ["ctrl"], key: "t" }}
                onAction={() => launch("kitty", "--directory", p.dir)}
              />
              <Action
                title="Открыть в Dolphin"
                shortcut={{ modifiers: ["ctrl"], key: "o" }}
                onAction={() => launch("dolphin", p.dir)}
              />
              {p.scripts.length > 0 && (
                <Action.Push
                  title="Скрипты проекта"
                  target={<Scripts dir={p.dir} />}
                />
              )}
              <Action.CopyToClipboard
                title="Скопировать путь"
                content={p.dir}
              />
            </ActionPanel>
          }
        />
      ))}
    </List>
  );
}
