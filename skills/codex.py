"""Install the portable Codex skills as one set. The default action is read-only."""
import sys

sys.dont_write_bytecode = True

from fullstack import NAMES as FULLSTACK
from skill_bundle import run

DOTFILES = ("dotfiles-apply-active", "dotfiles-menu")
NAMES = DOTFILES + FULLSTACK

if __name__ == "__main__":
    run("codex", NAMES)
