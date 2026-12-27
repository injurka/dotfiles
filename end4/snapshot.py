"""Install only snapshot entries. Never rewrite pre-existing files outside this list."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

IGNORE = shutil.ignore_patterns('backups', '__pycache__', '*.pyc', '*.pyo', '.cache',
                                '*.bak', '*.orig', '*.swp', '*~', '.env', '.env.*')


def entries(source):
    yield source
    if source.is_symlink() or not source.is_dir():
        return
    children = list(source.iterdir())
    ignored = IGNORE(source, [child.name for child in children])
    for child in children:
        if child.name not in ignored:
            yield from entries(child)


def check(source, target):
    for item in entries(source):
        path = target/item.relative_to(source)
        if item.is_symlink():
            link = item.readlink()
            if link.is_absolute() or not item.resolve(strict=True).is_relative_to(source):
                raise SystemExit(f'Unportable symlink: {item}')
            if path.is_symlink() and path.readlink() == link:
                continue
        if path.is_symlink():
            raise SystemExit(f'Refusing to write through a symlink: {path}')
        if path.exists() and (item.is_dir() != path.is_dir() or not (path.is_dir() or path.is_file())):
            raise SystemExit(f'Unexpected file type: {path}')


def install(source, target, original_home, home):
    def adapt(src, dst):
        shutil.copy2(src, dst)
        data = Path(dst).read_bytes()
        if original_home in data and b'\0' not in data:
            Path(dst).write_bytes(data.replace(original_home, home))

    # Prepare the filtered tree before touching the destination. cp -a merges
    # directories while preserving permissions, symlinks and unrelated files.
    with tempfile.TemporaryDirectory() as tmp:
        staged = Path(tmp)/source.name
        if source.is_dir():
            shutil.copytree(source, staged, symlinks=True, ignore=IGNORE, copy_function=adapt)
        else:
            adapt(source, staged)
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['cp', '-aT', '--remove-destination', '--', staged, target], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('source', type=Path)
    parser.add_argument('home', type=Path)
    parser.add_argument('original_home')
    parser.add_argument('paths', nargs='+', type=Path)
    args = parser.parse_args()
    if not args.home.is_absolute() or not args.original_home:
        parser.error('expected an absolute destination and a non-empty original HOME')
    pairs = []
    for rel in args.paths:
        if rel.is_absolute() or '..' in rel.parts or not rel.parts:
            parser.error('expected a relative snapshot path')
        source, target = args.source/rel, args.home/rel
        if source.is_symlink() or not source.resolve().is_relative_to(args.source.resolve()):
            raise SystemExit(f'Unportable snapshot root: {source}')
        if not source.exists():
            continue
        for parent in target.parents:
            if parent.is_symlink():
                raise SystemExit(f'Refusing to write through a symlink: {parent}')
        check(source, target)
        pairs.append((source, target))
    if args.apply:
        for source, target in pairs:
            install(source, target, args.original_home.encode(), str(args.home).encode())


if __name__ == '__main__':
    main()
