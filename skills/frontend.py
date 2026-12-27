"""Manage the portable frontend skills for Codex."""
import sys

sys.dont_write_bytecode = True

from skill_bundle import run

NAMES = ("frontend-architecture", "frontend-components", "frontend-data-flow",
         "frontend-refactoring", "frontend-testing", "ui-engineering", "vue-nuxt-expert")

if __name__ == "__main__":
    run("frontend", NAMES)
