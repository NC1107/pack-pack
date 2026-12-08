#!/usr/bin/env python3
"""Get a fresh git worktree of this repo ready for generators and e2e runs, by linking the main checkout's installs.

    python3 tools/bootstrap_worktree.py [--check]

Safe to run again: a link that is already right is left alone, and a real directory is never replaced.
`--check` only reports what is missing and exits 1 if anything is.
In the main checkout it does nothing.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Link:
    path: str
    why: str


# Each is big, slow to rebuild or only builds from a person's install, and none is written per branch:
# a run copies or overlays what it changes.
LINKS = (
    Link(".cache", "downloads, NeoForge installers and the client's Minecraft install (tools/downloads.py)"),
    Link("run/server", "the installed server build_worldgen.py and harpoonable.py read jars and Lost Cities profiles from"),
    Link("run/e2e/cache", "floor heightfields keyed by their inputs (tools/e2e/terrain.py)"),
    Link("run/e2e/client-base", "the client mods copied out of the Prism instance (tools/e2e/client.py)"),
    Link("run/e2e/client-assets", "hardlinks to Prism's assets for the client tier"),
)


def main_checkout(repo: Path = REPO) -> Path:
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=repo,
                            capture_output=True, text=True, check=True).stdout.strip()
    return Path(common).parent


def link_state(worktree: Path, main: Path, link: Link) -> str:
    target, source = worktree / link.path, main / link.path
    if not source.exists():
        return "absent in the main checkout"
    if target.is_symlink():
        return "linked" if target.resolve() == source.resolve() else f"links elsewhere ({os.readlink(target)})"
    if target.exists():
        return "a real directory here, kept"
    return "missing"


def bootstrap(worktree: Path, main: Path, check: bool) -> int:
    missing = 0
    for link in LINKS:
        state = link_state(worktree, main, link)
        if state == "missing" and not check:
            target = worktree / link.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(main / link.path, target_is_directory=True)
            state = "linked now"
        missing += state == "missing"
        print(f"{link.path:24} {state:32} {link.why}")
    return 1 if missing else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="report only, exit 1 if a link is missing")
    args = parser.parse_args()
    main = main_checkout()
    if main.resolve() == REPO.resolve():
        print("this is the main checkout: nothing to link")
        return 0
    return bootstrap(REPO, main, args.check)


if __name__ == "__main__":
    sys.exit(main())
