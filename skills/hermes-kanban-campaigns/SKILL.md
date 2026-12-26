---
name: hermes-kanban-campaigns
description: "Author and inspect Hermes kanban boards and campaigns."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Kanban, Multi-Agent, Forensics, Hermes]
    category: autonomous-ai-agents
---

# Hermes Kanban Campaigns

При создании и наполнении досок для swarm-pumper сразу используй навык hermes-kanban-routing для планирования веток, моделей, reasoning, субагентов и проверок до создания карточек.

Разбор автономных многопрофильных кампаний Hermes: kanban-доска + клоны
профилей-исполнителей + отдельный git worktree, обычно запущенных внешним
контроллером (скрипт вида `launch.sh` / `bootstrap.py`, часто из каталога
другого агента, например `~/Documents/Codex/...`).

## When to Use

- «Что это за папка и зачем оно столько работало?»
- «Где правки / почему в main ничего нет / где чаты и kanban?»
- Нужно проверить статус кампании, разобрать отчёты, понять причину остановки.
- Нужно прибрать следы кампании (worktree, ветка, клоны профилей, доска).
- Нужно разложить концепцию/ТЗ в граф зависимых задач на kanban-доске (план проекта под исполнение воркерами).
- Нужно наполнить существующую доску задачами, не запуская воркеров раньше времени.
- Воркер запустился не на той модели / упал с provider error — нужно закрепить модель, провайдера и reasoning effort на карточках.

## Где что лежит

| Что | Где | Как смотреть |
|---|---|---|
| Состояние кампании | `~/.local/state/<campaign-dir>/<id>/` (путь печатает контроллер; в родителе лежит `active.json`) | `manifest.json` (board, branch, worktree, profiles, stages, base_head), `backlog.json`, `baseline.json` |
| Отчёты задач | `<state>/reports/X.json`, `X-verification.json`, `X-inventory.json` | читать JSON, не переигрывать сессии |
| Логи гейтов | `<state>/checks/<stage>-roundN/{verdict.json, *.log, metrics.json}` | `verdict` PASS/FAIL, `errors[]` |
| Worktree и ветка | `manifest.worktree`, `manifest.branch` | `git -C <worktree> log --oneline <base>..HEAD`, `git diff --stat <base>..HEAD` |
| Kanban-доска | `~/.hermes/kanban/boards/<slug>/kanban.db` (slug = `manifest.board`) | `hermes kanban boards list`; `hermes kanban --board <slug> list`; `... show <task_id>` |
| Сессии агентов | `<profile>/state.db` в `~/.hermes/profiles/<name>/` (каталог `sessions/` часто пуст) | `HERMES_HOME=~/.hermes/profiles/<name> hermes sessions list --all`, затем `... sessions export --session-id <id> --format md <dir>` |

## Procedure

① **Найти кампанию.** `ls ~/.local/state/` → каталог кампании и `active.json`;
`manifest.json` даёт всё остальное (board, branch, worktree, профили, стадии с
`round` и `passed`). Профили-клоны: `hermes profile list` (имена вида
`<prefix>-worker-…`, `-review-…`, `-audit-…`), размеры — `du -sh`.

② **Понять, что сделано.** `git -C <worktree> log --format='%h %ad %s' --date=format:'%H:%M' <base>..HEAD | wc -l`
и `git diff --stat <base>..HEAD`. Какие этапы прошли, сколько было раундов
ремонта и на каком гейт встал — `manifest.stages`. Статусы карточек
(done/blocked/todo) — `hermes kanban --board <slug> list`.

③ **Понять причину остановки.** `checks/<stage>-roundN/verdict.json` →
`errors[]`; последний `...-verification.json` → `findings[]` с
`severity`/`status: open`. Типичная остановка — «Лимит ремонтов исчерпан»:
контроллер делает до N раундов авторемонта на этап, следующие этапы остаются
`todo`, их гейты — `blocked`.

④ **Проверить, жив ли контроллер.** `ps -eo pid,lstart,cmd | grep -E "bootstrap|launch\.sh"`.
Плюс максимальный mtime в `<state>`: контроллер пишет `checks/<stage>-roundN/*`
на каждом гейте. Нет процесса и нет свежих записей — кампания остановлена.

⑤ **Ответить пользователю** (по-русски, кратко, с готовыми командами): явно
сказать, что правки **не в main**, а в ветке/worktree (число коммитов,
diffstat); назвать slug доски и имена профилей; дать путь к `reports/`.
Вопрос «он как будто не применил правки» почти всегда означает лишь, что
изменения в audit-ветке, а не в основном checkout.

## Планирование и создание карточек

① **Проверь доску до наполнения.** `hermes kanban boards list` — доска может уже
существовать (её создают из UI/проекта). `hermes kanban boards show` печатает только
*текущую* доску, поэтому параметры нужной читай из
`~/.hermes/kanban/boards/<slug>/board.json` (`default_workdir`, `project_id`,
`project_profile`). Спецификации из чата лежат в
`~/.hermes/profiles/<profile>/attachments/` — скопируй их в `<workdir>/docs/`
(воркеры не видят чат и вложения, только файлы в рабочей папке) и ссылайся на них
в телах карточек.

② **Разложи проект на результаты.** Используй `templates/task-card.md` для содержания.
Укажи реальных родителей каждой задачи, зоны записи и общие входы. После общего
контракта веди независимые части параллельно. Интеграция ждёт все её ветки.
Порядок номеров не создаёт зависимостей. Для каждой задачи подбери достаточные
проверки. Полный прогон планируй на ключевых приёмках и там, где он обязателен.
Post-MVP идеи оставляй заблокированными без исполнителя.

③ **Подготовь план без запуска.** Для swarm-pumper используй объект с tasks, final
и parallelism из `hermes-kanban-routing`. Сначала выполни локальный расчёт
`bash scripts/run.sh /путь/plan.json` в каталоге этого навыка маршрутизации.
Сверь добавленные связи, конечную приёмку, выбор Sol/Astra, reasoning и проверки.
При полезной независимой проверке добавь короткое задание review. Не передавай
навык планирования самим воркерам.

④ **Создай только заказанные карточки.** Проверь доску и примени тот же файл через
`bash scripts/run.sh /путь/plan.json --apply slug-доски` из навыка маршрутизации.
Для явного выбора пользователя, внешних родителей и worktree сохрани согласованные
настройки через API Hermes. На других профилях используй штатный create с
--body-file, --assignee, --workspace, --priority, --idempotency-key, --json и нужными
--parent. Диспетчер может сразу забрать ready. Каждый новый корень до запуска
должен быть blocked, потомки ждут незавершённых родителей в todo. Разблокируй
согласованные корни только по поручению пользователя после проверки графа.
Не меняй назначения и состояние действующих воркеров.

⑤ **Проверь результат по БД, а не только по list.**
`hermes kanban --board <slug> list --json` не отдаёт родителей, а `stats` не
показывает связи. Связи лежат в `task_links`:
```bash
sqlite3 ~/.hermes/kanban/boards/<slug>/kanban.db \
  "select parent_id, child_id from task_links;"
```
Сравни точное множество связей с итоговым планом после расчёта. Проверь
отсутствие циклов, путь от каждой основной задачи до финальной приёмки,
изоляцию отложенных задач, workspace_kind/path, project_id, модель, провайдера
и reasoning. До старта у новых карточек не должно быть ready, running и
записей в task_runs. При повторном импорте проверь idempotency_key, тело
и поля. Для больших проектов сверь покрытие ТЗ и индекс с фактическими ID.

⑥ **Вставка нового этапа в готовую цепочку только по поручению изменить существующие связи.** Не затрагивай ready, running или захваченные карточки. Для нескольких веток сохрани все входы и выходы. Пример для одной ветки. Новая концепция/срез = новые
карточки + правка затронутых существующих. Порядок:
1. Скопируй новый документ в `<workdir>/docs/` и сошлись на него в новых карточках.
2. Создай новые карточки с `--parent <предыдущая>` (первая цепляется к последней
   карточке перед точкой вставки) и новыми `--idempotency-key`.
3. Сначала `hermes kanban --board <slug> link <last_new_id> <old_successor_id>`, и
   только ПОТОМ `unlink <old_prev_id> <old_successor_id>`: если отвязать первым,
   старый наследник временно останется без родителей, станет `ready` и диспетчер
   может запустить его раньше времени.
4. Правь существующие карточки `hermes kanban edit <id> --title … --body … --priority …`.
   Обнови номера в заголовках (например 23→29) и ссылки «карточка N» в телах, а
   также глобальные инварианты: число таблиц БД, расписание, финальную приёмку.
   Замены в длинных телах делай скриптом с `assert` на искомую строку, чтобы ни
   одна не применилась молча вхолостую. После правок снова проверь граф: нет
   циклов, fork/join только ожидаемые, 0 `ready` (если старт ещё не нужен).

## Модель, провайдер и усилия воркера

- **Без override воркер берёт дефолт профиля-исполнителя** (`model.default` и
  `provider` из `~/.hermes/profiles/<profile>/config.yaml`), который может не
  совпадать с моделью текущего чата. Пиновать модель на карточку:
  `hermes kanban --board <slug> set-model <task_id> <model> --provider <provider>`;
  для всей доски — циклом по id из `list --json` (у карточек с assignee).
- Новые задачи не наследуют override соседей. Для swarm-pumper применяй
  `hermes-kanban-routing` также при добавлении новых этапов. При ручном
  создании через Python передавай model_override, provider_override и
  reasoning_effort сразу в create_task. Не применяй массовые UPDATE к профилю.
- **«deepseek max» у пользователя может означать не имя модели, а уровень
  усилий** в селекторе «Усилия» (Максимум / Ультра→Максимум) у DeepSeek Flash.
  На DeepSeek direct-провайдере: `deepseek-flash` = DeepSeek Flash,
  `deepseek-v4-pro` = DeepSeek V4 Pro. Не подменяй Flash на Pro, если речь про
  effort; при сомнении сверься со скриншотом селектора «Усилия · <модель>».
- **Новые model/provider/effort применяются только к следующему запуску.**
  Текущего воркера оставь работать. Только по отдельному поручению на прерывание можно вернуть его в очередь через
  `hermes kanban --board <slug> reclaim <task_id> --reason …`, затем дождаться
  диспетчера. Карточку `blocked` после terminal provider error сначала
  `unblock`. Смена только `set-model` идущий процесс не трогает.
- **Проверка фактического запуска — по логу профиля**, а не по `profile list`:
  `grep "platform=kanban" ~/.hermes/profiles/<profile>/logs/agent.log | tail`
  (строка `agent.turn_context: … model=… provider=…`); статус — `hermes kanban
  --board <slug> list --json`, разбор — `show <task_id>` и
  `~/.hermes/kanban/boards/<slug>/logs/<task_id>.log`. При расхождении сообщи фактическую модель и проверь override без перезапуска.

## Субагенты внутри карточек канбана

- Карточку захватывает и закрывает только kanban-воркер; субагенты
  (`delegate_task`) не имеют kanban-тулзов и не могут взять/закрыть карточку.
- Воркер может распараллелить независимые части своей карточки через
  `delegate_task`, если у профиля в `platform_toolsets.cli` есть `delegation`
  (проверь `~/.hermes/profiles/<profile>/config.yaml`; `delegation.orchestrator_enabled`,
  `max_concurrent_children`). В новом плане `review` задаёт один независимый разбор
  только для чтения. Родитель проверяет вывод и отвечает за результат.
  Реализацию с самостоятельным результатом планируй отдельной веткой.
- Не рассчитывай, что субагент ускорит последовательную цепочку карточек:
  параллелизм на уровне доски = несколько `ready` карточек + общий host-cap
  (`kanban.max_in_progress`, по умолчанию считается от RAM/512 МБ, клампится
  2–8) и per-profile cap (`kanban.max_in_progress_per_profile`, читается на лету).

## Pitfalls

- **Чистый main ≠ «ничего не применено»**: контроллеры намеренно работают в
  отдельном worktree (`git worktree list`, `git branch -a`) и запрещают
  merge/push. Сначала прочитай `manifest.json`, потом отвечай.
- **`hermes sessions list` без `HERMES_HOME` видит только текущий профиль** —
  сессии клонов не видны ни в CLI, ни в desktop UI: переключайся через
  `HERMES_HOME=~/.hermes/profiles/<name> hermes sessions list --all` (env
  `HERMES_PROFILE` для `sessions` не работает).
- **Доска кампании — отдельный board**, её не видно на доске профиля по
  умолчанию: `hermes kanban --board <slug> …`.
- **`task_runs.summary` и `metadata` в `kanban.db`** — самый быстрый способ
  узнать, что сделала карточка (head, тесты, report, verdict), без чтения
  транскриптов; `read_file` умеет читать SQLite, для выборок — `hermes kanban
  show` или разовый скрипт-файл (не `python -c`).
- **Не запускай `./launch.sh run` / `resume` сам** — это продолжит кампанию и
  потратит токены; только по явной просьбе пользователя.
- **Уборка следов — только по явному запросу.** Порядок: `git worktree remove
  <path>` → `git branch -D <branch>` → `hermes profile delete <clone>` →
  удалить `~/.hermes/kanban/boards/<slug>/` и `<state>`. Перед этим покажи
  `du -sh` (клоны профилей бывают по сотне-другой МБ каждый).
- **`hermes kanban boards show` печатает текущую доску, а не запрошенный slug** —
  параметры нужной доски бери из `~/.hermes/kanban/boards/<slug>/board.json`, а все
  рабочие команды вызывай с `--board <slug>`.
- **Воркер не видит чат и его вложения** — спецификации/концепции копируй в
  `<workdir>/docs/` до создания карточек и ссылайся на них в теле, иначе карточки
  останутся без исходного контекста.
- **`config.yaml` профиля нельзя менять через patch/write_file** — Hermes отклоняет такие записи; используй `hermes config set <key> <value>` и проверяй `hermes config get <key>`. `kanban.max_in_progress_per_profile` читается диспетчером на лету, а `dispatch_interval_seconds` — только при старте gateway.
- **Параллелизм канбана = несколько `ready` карточек с выполненными зависимостями + независимые файлы в workspace.** Разветвляй цепочку после общей базы, а в конце ставь join-карточку с родителями всех веток (`link` обеих сторон) — иначе оболочка/приёмка начнётся раньше одной из веток. Для веток в общем `dir:`-workspace прописывай в карточки границы файлов и единого владельца общих файлов (например, shared-композабл создаёт только одна ветка).