#!/usr/bin/env python3
"""Add the Vicinae template to the installed Matugen config."""

import os
from pathlib import Path
import sys
import tempfile
import tomllib

FRAGMENT = """
[templates.vicinae]
input_path = '~/.config/matugen/templates/vicinae.toml'
output_path = '~/.local/share/vicinae/themes/end4.tmp'
post_hook = 'mv -f "$HOME/.local/share/vicinae/themes/end4.tmp" "$HOME/.local/share/vicinae/themes/end4.toml"'
"""


def main():
    config = Path(sys.argv[1])
    if not config.is_file():
        return
    original = config.read_text()
    if "vicinae" in tomllib.loads(original).get("templates", {}):
        return
    with tempfile.NamedTemporaryFile(mode="w", dir=config.parent, delete=False) as copy:
        temporary = Path(copy.name)
        try:
            copy.write(original + "\n" + FRAGMENT)
            copy.close()
            temporary.chmod(config.stat().st_mode & 0o777)
            os.replace(temporary, config)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
