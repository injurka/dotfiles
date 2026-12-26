import { Action, ActionPanel, List, Icon, confirmAlert } from "@vicinae/api";
import { projects, launch } from "./local";

export default function Scripts({ dir }: { dir?: string } = {}) {
  return (
    <List searchBarPlaceholder="Проект или скрипт, например trip dev">
      {projects()
        .filter((p) => !dir || p.dir === dir)
        .flatMap((p) =>
          p.scripts.map((script) => {
            const command = [p.manager, "run", script];
            const label = command.join(" ");
            return (
              <List.Item
                key={p.dir + "/" + script}
                title={p.name + " · " + script}
                subtitle={p.manager + " · " + p.location}
                icon={Icon.Terminal}
                actions={
                  <ActionPanel>
                    <Action
                      title="Запустить в Kitty"
                      onAction={async () => {
                        if (
                          await confirmAlert({
                            title: label,
                            message: p.dir,
                            primaryAction: { title: "Запустить" },
                          })
                        )
                          await launch(
                            "kitty",
                            "--hold",
                            "--directory",
                            p.dir,
                            ...command,
                          );
                      }}
                    />
                    <Action
                      title="Открыть package.json"
                      onAction={() => launch("code", p.dir + "/package.json")}
                    />
                  </ActionPanel>
                }
              />
            );
          }),
        )}
    </List>
  );
}
