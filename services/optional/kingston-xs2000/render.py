#!/usr/bin/env python3
"""Check or render one local XS2000 rule. Never change udev, disks or filesystems."""
import argparse
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
NAME = '99-local-kingston-xs2000.rules'
INSTALLED = Path('/etc/udev/rules.d') / NAME


def read(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def render(properties, template):
    expected = {'ID_USB_VENDOR_ID': '0951', 'ID_USB_MODEL_ID': '176b', 'ID_USB_MODEL': 'XS2000'}
    serial = properties.get('ID_USB_SERIAL_SHORT', '')
    if any(properties.get(k) != v for k, v in expected.items()) or not re.fullmatch('[A-Za-z0-9._-]{6,64}', serial):
        raise SystemExit('Модель или идентификатор USB отличаются от ожидаемых.')
    if template.count('@SERIAL@') != 1:
        raise SystemExit('Проверьте шаблон правила.')
    return template.replace('@SERIAL@', serial)


def root_queue():
    source = read('findmnt', '-n', '-o', 'SOURCE', '-t', 'btrfs', '/').split('[')[0]
    if not re.fullmatch(r'/dev/sd[a-z]+1', source):
        raise SystemExit('Ожидался первый раздел системного USB SSD.')
    devices = list(Path('/sys/fs/btrfs').glob('*/devices/' + Path(source).name))
    if len(devices) != 1 or len(list(devices[0].parent.iterdir())) != 1:
        raise SystemExit('Этот шаблон рассчитан на однодисковый корневой Btrfs.')
    disk = Path('/sys/block') / Path(source[:-1]).name
    if (disk/'device/vendor').read_text().strip() != 'Kingston' or (disk/'device/model').read_text().strip() != 'XS2000':
        raise SystemExit('Системный диск отличается от Kingston XS2000.')
    props = read('udevadm', 'info', '-q', 'property', '-n', source[:-1])
    rule = render(dict(s.split('=', 1) for s in props.splitlines() if '=' in s),
                  (HERE / (NAME + '.in')).read_text())
    return disk/'queue', rule


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Новый локальный файл правил вне checkout')
    args = parser.parse_args()
    queue, rule = root_queue()
    scheduler = (queue/'scheduler').read_text()
    if 'mq-deadline' not in scheduler.split() and '[mq-deadline]' not in scheduler.split():
        raise SystemExit('В ядре нет mq-deadline.')
    if args.output:
        dest = args.output.resolve()
        if dest.is_relative_to(HERE.parents[2]) or dest.is_relative_to('/etc') or dest.suffix != '.rules':
            raise SystemExit('Выберите локальный файл .rules вне /etc и репозитория.')
        if args.output.is_symlink() or os.geteuid() == 0:
            raise SystemExit('Запускайте без sudo и укажите обычный файл.')
        with dest.open('x') as out:
            os.fchmod(out.fileno(), 0o600)
            out.write(rule)
        print('Шаблон заполнен локально. Правила системы не менялись.')
        return
    if INSTALLED.is_symlink() or not INSTALLED.is_file() or INSTALLED.read_text() != rule:
        raise SystemExit('Установленное правило отсутствует или отличается.')
    if ((queue/'rotational').read_text().strip() != '0' or '[mq-deadline]' not in scheduler or
            (queue/'discard_max_bytes').read_text().strip() != '0'):
        raise SystemExit('Параметры активной очереди отличаются от правила.')
    print('XS2000 совпадает с правилом. SSD, mq-deadline, DISCARD отключён.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
