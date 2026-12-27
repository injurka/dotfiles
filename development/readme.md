# Рабочее окружение

Сначала посмотри `./packages/preset.py plan dev editors` из корня репозитория.
Туда входят GitHub CLI, JDK, сборочные инструменты, Python, pyenv, uv, VS Code
и Antigravity. Ниже собраны дополнения из домашнего каталога. Устанавливай их
от обычного пользователя. Учётные записи, токены, реестры npm, SSH-ключи и
настройки рабочих проектов остаются отдельно.

## Git

Объедини [gitconfig](gitconfig) с `~/.gitconfig`.
Пути профилей Git привязаны к каталогам проектов. Имена, почту и авторизацию
настрой локально.

## Node.js и Bun

На исходном ПК NVM лежит в `~/.config/nvm`. Основная версия Node.js — 24
(в снимке 24.14.1). Для старых проектов есть 14.21.3. После установки NVM
в Bash можно повторить выбор версий.

```bash
nvm install 24
nvm alias default 24
nvm use 24
node --version
npm --version
```

Для проекта на Node 14 выполни `nvm install 14.21.3` внутри его окружения,
затем вернись через `nvm use default`. Для pnpm и Yarn на исходной машине
используется Corepack. Проверь `corepack --version` и поле `packageManager`
в проекте. Если Corepack уже установлен, его команды включает `corepack enable`.

В [npm.txt](npm.txt) — подборка глобальных CLI для Node 24. Устанавливай
только нужные, например `npm install -g @antfu/ni npm-check-updates`.
Внутренние инструменты поставь из соответствующего рабочего проекта.

Bun установлен отдельно в `~/.bun/bin` (в снимке 1.4.5). После установки
проверь `bun --version` и `command -v bun` в той оболочке, где будешь работать.

## Rust, Python и контейнеры

- Для Rust используется rustup с каналом stable. Проверь `rustup show`,
  `cargo --version` и `rustc --version`. Если уже есть системный Rust, проверь
  порядок каталогов в `PATH` перед установкой второго набора инструментов.
- В pyenv был Python 3.11.9, в uv — 3.11 и 3.12. Сверь версии через
  `pyenv versions` и `uv python list --only-installed`. В проектах с
  `uv.lock` восстанови окружение командой `uv sync --frozen` из каталога проекта.
- Docker Desktop учтён в [ручном списке](../packages/manual/foreign.txt).
  После установки проверь `docker context ls` и `docker version`. Образы,
  тома, базы и авторизацию восстанови отдельно.

## VS Code

[Основной список](vscode/default.txt) содержит ID расширений профиля по
умолчанию. [Дополнительные расширения](vscode/extra.txt) можно установить
по выбору. Настройки и сочетания клавиш лежат в [settings.json](vscode/settings.json)
и [keybindings.json](vscode/keybindings.json). На новом ПК скопируй их
в `~/.config/Code/User/`, существующие файлы объедини вручную.
Локальные схемы, доверенные домены и разрешения агентов исключены.

Из корня репозитория `bun --no-env-file development/check-vscode.mjs`
сверяет существующие JSONC-файлы. Выводятся имена изменённых сохранённых
ключей и факт расхождения сочетаний клавиш. Дополнительные локальные ключи
остаются за рамками проверки. Отсутствующие файлы показывает `./check.sh`.

Проверь список перед установкой. Пример для основного профиля в Bash из корня
репозитория, без принудительного обновления уже установленных расширений.

```bash
code --list-extensions
while IFS= read -r extension; do
    code --install-extension "$extension" || break
done < development/vscode/default.txt
```

Перед обновлением списка сравни вывод `code --list-extensions | sort -u`
с сохранёнными ID и добавь только нужные расширения.
