"""Install the engineering skills without personal dotfiles utilities."""
import sys

sys.dont_write_bytecode = True

from backend import NAMES as BACKEND
from frontend import NAMES as FRONTEND
from skill_bundle import run

NAMES = FRONTEND + BACKEND + ("fullstack-change",)

if __name__ == "__main__":
    run("fullstack", NAMES)
