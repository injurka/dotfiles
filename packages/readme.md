# Пакеты Arch Linux и CachyOS

Команды выполняются из корня репозитория от обычного пользователя. Нужны
Python 3 и pacman, для установки также sudo и интерактивный терминал.
Сторонние модули Python не требуются.

## Выбрать набор

```bash
./packages/preset.py list
./packages/preset.py plan default
./packages/preset.py plan cli dev fonts
./packages/preset.py plan default games
./packages/preset.py manual
```

`plan` без аргументов показывает `default`. Можно совмещать группы и профили,
повторяющиеся имена будут учтены один раз. План показывает прямые цели
установки по локальным базам pacman. Точный состав зависимостей, размер
загрузки и конфликты покажет сам pacman при установке.

| В [default](profiles/default.txt) | Что входит |
| --- | --- |
| [cli](groups/cli.txt) | Fish, Starship, Git, ripgrep, архиваторы и сетевые утилиты |
| [desktop](groups/desktop.txt) | Kitty, Dolphin, Ark, интеграция Qt, Flatpak, WebKitGTK для AppImage |
| [fonts](groups/fonts.txt) | Noto CJK, Emoji, Nerd Fonts и другие шрифты. Maple Mono ставится вместе с end-4 |
| [apps](groups/apps.txt) | Obsidian, Telegram, Discord, Mattermost и qBittorrent |
| [browsers](groups/browsers.txt) | Google Chrome и Zen |
| [media](groups/media.txt) | darktable, FFmpeg, ImageMagick, mpv и кодеки |
| [audio](groups/audio.txt) | EasyEffects, плагины и регуляторы громкости |
| [dev](groups/dev.txt) | Инструменты сборки, Python, JDK, SQLite, GitHub CLI и AWS CLI |
| [editors](groups/editors.txt) | VS Code и Antigravity |

[full](profiles/full.txt) объединяет все группы. В него дополнительно входят
[диагностика](groups/maintenance.txt), [виртуализация](groups/virtualization.txt),
[игры](groups/games.txt), [утилиты CachyOS](groups/cachyos.txt),
[дополнения Wayland](groups/wayland.txt), [дополнительные инструменты сборки](groups/build-extra.txt)
и [библиотеки предпросмотра](groups/preview.txt). Для обычной установки
достаточно `default`. Если нужны отдельные дополнения, можно указать
`./packages/preset.py plan default build-extra preview`.

## Что исключено из переноса

[excluded/](excluded/) хранит имена пакетов, которые остались в снимке
исходной машины, но не попадают в цели установки или подсказки `manual`.
Это не блокирует установку зависимостей через pacman.

- [Приложения](excluded/apps.txt) — Figma Linux и Яндекс Браузер.
- [Zsh и дополнительные утилиты CachyOS](excluded/legacy.txt) остаются в историческом снимке.
- [Другие окружения](excluded/desktop.txt) — компоненты XFCE, AGS, Waybar,
  Dunst и SwayNC. В end-4 панель и уведомления обслуживает Quickshell.
- [Дополнения для плееров](excluded/media.txt) — Spicetify и полный набор
  плагинов VLC. В пресете используется mpv, Spotify и VLC в него не входят.

GameMode остаётся в [игровой группе](groups/games.txt). Его запускают
по запросу игры или через `gamemoderun`. Подробности в [разделе служб](../services/readme.md).

## Установить

На новом компьютере сначала настрой базовую ОС и обнови её штатным способом.
Для pacman полное обновление выполняется командой `sudo pacman -Syu`.
Убедись, что используешь нужные репозитории, затем повтори план.

```bash
./packages/preset.py plan default
./packages/preset.py install default
```

Скрипт передаёт только отсутствующие имена в `sudo pacman -S --needed`.
Проверь предлагаемые замены и конфликты до подтверждения. При отказе
или ошибке повтори `plan`. Повторный запуск пропускает уже установленные
пакеты, включая те, что установлены как зависимости. Скрипт не выполняет
удаление лишних пакетов, откат версий, настройку служб или изменение зеркал.

На исходном ПК включены CachyOS с оптимизациями znver4, core, extra, multilib
и chaotic-aur. В частности, Chrome, VS Code и mpv-full здесь доступны через
chaotic-aur. На другом ПК набор может отличаться. Не переноси параметры
архитектуры, ключи или `pacman.conf` целиком. Если часть имён недоступна,
установка остановится до вызова sudo. Чтобы явно пропустить эти позиции,
используй `./packages/preset.py install default --available-only`.
Затем проверь остаток через `plan default`.

## Что проверять вручную

`./packages/preset.py manual` показывает отсутствующие пакеты из [manual/](manual/).
Эти списки не передаются в pacman даже в профиле `full`. На другой машине
нормально оставить часть позиций отсутствующими.

- [base](manual/base.txt), [boot](manual/boot.txt), [storage](manual/storage.txt)
  и [hardware](manual/hardware.txt) зависят от дистрибутива, дисков, загрузки,
  CPU и GPU. Наличие Limine в списке пакетов не определяет активный загрузчик.
- [network](manual/network.txt) и [sound](manual/sound.txt) сверяй с рабочими
  сетевыми службами, правилами файрвола и звуковой системой целевого ПК.
- [end4](manual/end4.txt) содержит локальные пакеты illogical-impulse.
  Используй [установщик end-4](../end4/readme.md) для переноса окружения.
  Старые списки в `end4/packages/` остаются справочными.
- [foreign](manual/foreign.txt) содержит выбранные для переноса приложения
  вне подключённых репозиториев, в том числе Docker Desktop и Codex.
  Для каждого выбери проверенный источник. При использовании AUR проверь имя,
  сопровождающего, PKGBUILD и источники до сборки. Скрипт не запускает AUR-хелпер.

## Снимок и сверка

В [inventory/pacman.tsv](inventory/pacman.tsv) записаны все 1 722 пакета
исходной системы. Версия нужна для сравнения. Поля `explicit` и `dependency`
отражают причину установки. Метка `native` означает, что имя присутствовало
в локальных базах подключённых репозиториев, `foreign` — что отсутствовало.
Она не доказывает происхождение установленного файла.

Все 286 явно установленных пакетов распределены по группам, ручным спискам и исключениям.
Из 1 436 зависимостей ещё 28 выбраны как самостоятельные инструменты для
переноса, например Kitty, Fish и ripgrep. При установке с нуля они станут
явными. Остальные зависимости подберёт pacman. Снимок не содержит архивов
пакетов и не обеспечивает побайтовое восстановление системы.

```bash
./packages/preset.py check
./packages/preset.py diff
python3 -B packages/test_preset.py
```

`check` проверяет состав списков без обращения к системе. `diff` сравнивает
снимок с текущей машиной. Недостающие пакеты разбиты на профиль `default`,
остальные группы `full`, ручные списки и исключения. Отсутствие исключённых
программ ожидаемо. Счётчик недостающих зависимостей относится ко всему снимку,
включая выбранные для установки инструменты. Не складывай его с числами по
группам. Точный план установки показывает `./packages/preset.py plan default`.
Для подробного сравнения в Bash запусти
`diff -u packages/inventory/pacman.tsv <(./packages/preset.py snapshot)`.

## Обновить пресет на исходном ПК

1. Посмотри `./packages/preset.py diff`. Убедись, что новые имена можно
   публиковать, а старый снимок сохранён в Git или резервной копии.
2. Создай кандидат отдельно и проверь изменения.

   ```bash
   candidate=$(mktemp)
   ./packages/preset.py snapshot > "$candidate" && diff -u packages/inventory/pacman.tsv "$candidate"
   ```

3. После успешного экспорта и проверки замени снимок командой
   `cp "$candidate" packages/inventory/pacman.tsv` в том же терминале.
   Распредели новые явные пакеты по файлам `groups/`, `manual/` или `excluded/`, убери
   удалённые. В каждом файле одно имя на строку, комментарии начинаются с `#`.
   Новую группу добавь в `profiles/full.txt` и при необходимости в `default.txt`.
   Свой профиль можно создать отдельным файлом в `profiles/` со списком групп.
4. Повтори `check`, `diff`, `plan full` и тесты. Проверь изменения в Git.
   Версии, программы и профили других машин могут отличаться.

Flatpak на исходном ПК не показал установленных приложений. Для повторной
проверки используй `flatpak list --app --columns=application,origin,installation,branch`.
AppImage, глобальные CLI и расширения редактора учитываются отдельно в
[инструкции end-4](../end4/readme.md) и [разделе разработки](../development/readme.md).
