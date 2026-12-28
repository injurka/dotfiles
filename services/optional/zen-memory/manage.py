#!/usr/bin/env python3
"""Manage only the tab-unloading block of an existing Zen profile."""
import argparse
import configparser
import os
from pathlib import Path
import re
import stat
import tempfile

BLOCK = Path(__file__).with_name('user.js').read_bytes()
BEGIN, END = BLOCK.splitlines()[0], BLOCK.splitlines()[-1]
PREF = re.compile(rb'user_pref\s*\(\s*"([^"]+)"\s*,\s*([^);]+)\s*\)\s*;')
SETTINGS = dict(PREF.findall(BLOCK))


def xdg(variable, fallback):
    path = Path(os.environ.get(variable, ''))
    return path if path.is_absolute() else Path.home() / fallback


def select_profile(explicit):
    profiles = set()
    for root in (xdg('XDG_CONFIG_HOME', '.config') / 'zen', Path.home() / '.zen'):
        registry = root / 'profiles.ini'
        if not registry.is_file():
            continue
        config = configparser.ConfigParser(interpolation=None)
        config.read_string(registry.read_text(encoding='utf-8-sig'))
        for section in config.sections():
            if not re.fullmatch(r'Profile\d+', section):
                continue
            entry = config[section]
            path = Path(entry['Path'])
            if entry.get('IsRelative', '1') == '1':
                if path.is_absolute() or '..' in path.parts or path == Path('.'):
                    raise ValueError('Некорректный относительный путь в profiles.ini')
                path = root / path
            elif not path.is_absolute():
                raise ValueError('Ожидался абсолютный путь в profiles.ini')
            if path.is_dir():
                profiles.add(path)
    if explicit:
        profile = explicit.expanduser().absolute()
        if profile not in profiles:
            raise ValueError('Указанный каталог не зарегистрирован как профиль Zen')
    elif len(profiles) == 1:
        profile = profiles.pop()
    elif not profiles:
        raise ValueError('Нет профилей. Запустите Zen и завершите первичную настройку')
    else:
        raise ValueError('Найдено несколько профилей. Укажите каталог из about:profiles через --profile')
    if profile.resolve() != profile or profile.stat().st_uid != os.getuid():
        raise ValueError('Проверьте владельца профиля и симлинки в пути')
    return profile


def snapshot(path):
    if path.is_symlink():
        raise ValueError('Симлинк вместо ' + path.name)
    if not path.exists():
        return None, None
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
        raise ValueError('Нужен обычный файл пользователя ' + path.name)
    return path.read_bytes(), info


def has_block(data):
    if BLOCK in data:
        remaining = data.replace(BLOCK, b'', 1)
    else:
        remaining = data
    if BEGIN in remaining or END in remaining or any(key in remaining for key in SETTINGS):
        raise ValueError('В user.js есть локальная настройка выгрузки или изменённый блок. Сверьте вручную')
    return remaining != data


def write_change(path, before, info, after):
    state = xdg('XDG_STATE_HOME', '.local/state') / 'dotfiles/zen-memory'
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = Path(tempfile.mkdtemp(dir=state, prefix='change-'))
    if before is None:
        (backup / 'user.js.absent').touch(mode=0o600)
    else:
        (backup / 'user.js').write_bytes(before)
    print('Резервная копия', backup)
    staged = None
    try:
        if after is not None:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                staged = Path(f.name)
                f.write(after)
                if info:
                    os.fchmod(f.fileno(), stat.S_IMODE(info.st_mode))
                f.flush()
                os.fsync(f.fileno())
        if path.parent.resolve() != path.parent or snapshot(path) != (before, info):
            raise ValueError('Файл изменился во время подготовки')
        if staged is None:
            path.unlink()
        else:
            os.replace(staged, path)
    finally:
        if staged:
            staged.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'check', 'apply', 'rollback'])
    parser.add_argument('--profile', type=Path, help='Каталог зарегистрированного профиля')
    args = parser.parse_args()
    path = select_profile(args.profile) / 'user.js'
    before, info = snapshot(path)
    data = before or b''
    installed = has_block(data)
    if args.action == 'rollback':
        if installed:
            # A leading newline was inserted only if a file already existed.
            after = data.replace(b'\n' + BLOCK, b'', 1) if b'\n' + BLOCK in data else data.replace(BLOCK, b'', 1)
            write_change(path, before, info, None if data == BLOCK else after)
            print('Блок удалён. Сбросьте три настройки в about:config, если Zen их уже прочитал')
        else:
            print('Блока нет')
        return 0
    if installed:
        print('Блок Zen в user.js совпадает с пресетом')
        return 0
    prefs, _ = snapshot(path.parent / 'prefs.js')
    for key, value in PREF.findall(prefs or b''):
        if key in SETTINGS and value.strip() != SETTINGS[key]:
            raise ValueError('В prefs.js уже задано другое значение ' + key.decode())
    if args.action == 'apply':
        write_change(path, before, info, BLOCK if before is None else before + b'\n' + BLOCK)
        print('Блок добавлен. Настройки применятся при следующем запуске Zen')
        return 0
    print('В user.js отсутствует блок Zen. Будут добавлены три настройки')
    return int(args.action == 'check')


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, configparser.Error, KeyError) as error:
        raise SystemExit(f'Остановлено. {error}') from None
