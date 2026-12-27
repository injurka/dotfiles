"""Manage the portable backend skills for Codex."""
import sys

sys.dont_write_bytecode = True

from skill_bundle import run

NAMES = (
    "backend-architecture", "backend-api-contracts", "backend-access-control",
    "backend-persistence", "backend-integrations", "backend-jobs",
    "backend-observability", "backend-refactoring", "backend-testing",
)

if __name__ == "__main__":
    run("backend", NAMES)
