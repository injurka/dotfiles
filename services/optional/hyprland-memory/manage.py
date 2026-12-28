#!/usr/bin/python3 -I
"""Install or verify the Hyprland MemoryLow policy for one named local user."""
import argparse
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = 'hyprland-memory-low'
LIB = Path('/usr/local/libexec') / (BASE + '.py')
UNITS = Path('/etc/systemd/system')
LOW = 1024**3


def user_id(name):
    try:
        uid = pwd.getpwnam(name).pw_uid
    except KeyError:
        raise ValueError(f'Нет пользователя {name}') from None
    if uid in (0, 65534):
        raise ValueError('Укажи учётную запись пользователя Hyprland')
    return uid


def render(uid):
    source = (HERE / (BASE + '.py.in')).read_text().replace('@UID@', str(uid))
    files = {}
    for ext in ('path', 'service'):
        unit = BASE + '.' + ext
        data = (HERE / unit).read_bytes()
        files[UNITS / unit] = data
        source = source.replace('@' + ext.upper() + '@', data.decode())
    compile(source, str(LIB), 'exec')
    files[LIB] = source.encode()
    return files


def installed(files):
    if not any(path.exists() or path.is_symlink() for path in files):
        return False
    for path, data in files.items():
        if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
            raise RuntimeError(f'Другой UID, неполная установка или местные правки в {path}. Файлы сохранены.')
    return True


def check(uid):
    for option, name in [('is-enabled', 'service'), ('is-enabled', 'path'), ('is-active', 'path')]:
        subprocess.run(['/usr/bin/systemctl', option, '--quiet', BASE + '.' + name], check=True)
    status = subprocess.check_output(['/usr/bin/python3', '-I', str(LIB), 'status'], text=True)
    print(status, end='')
    values = dict(line.split() for line in status.splitlines())
    if not any(re.fullmatch(r'session-[a-zA-Z0-9]+\.scope', key) for key in values):
        raise RuntimeError('Открой локальную сессию Hyprland выбранного пользователя')
    for key in ('user.slice', f'user-{uid}.slice', *values):
        if values.get(key) != str(LOW):
            raise RuntimeError(f'Проверь MemoryLow для {key}')


def manage(action, uid):
    files = render(uid)
    present = installed(files)
    if action == 'check' or (action == 'install' and present):
        if not present:
            raise RuntimeError('Защита ещё не установлена')
        check(uid)
        return
    if action == 'remove' and not present:
        return
    if os.geteuid() != 0:
        raise RuntimeError('Для изменения системных файлов нужны права администратора')
    # The helper reads its own bytes when installing and comparing files.
    with tempfile.TemporaryDirectory(dir='/run') as tmp:
        helper = Path(tmp) / LIB.name
        helper.write_bytes(files[LIB])
        subprocess.run(['/usr/bin/python3', '-I', str(helper), action], check=True)
    if action == 'install':
        check(uid)


def main():
    parser = argparse.ArgumentParser(description='Мягкая защита памяти локального сеанса Hyprland')
    parser.add_argument('action', choices=('check', 'install', 'remove'))
    parser.add_argument('--user', required=True, help='Имя пользователя Hyprland на этом компьютере')
    args = parser.parse_args()
    try:
        manage(args.action, user_id(args.user))
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))


if __name__ == '__main__':
    main()
