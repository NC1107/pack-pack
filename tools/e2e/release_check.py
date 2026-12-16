"""The client runs to make before a release, one after the other, with one verdict.

CI has no graphics card for them, and as single commands nobody remembered to run them, so two of them were broken for
weeks: one by a bug it would have caught, the other by a fault of its own.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable

from e2e.result import ERROR, FAIL, FLAKY, PASS, SKIP, Run
from e2e.runner import worst

# Command lines of tools/e2e_run.py: a fresh world alone and on a server, the pregeneration, the voyage, the docking and
# the quest line.
CHECKS = (
    ("singleplayer-check",),
    ("spawn-check",),
    ("start-pregen",),
    ("client-tier",),
    ("dock-views",),
    ("milestones",),
)


# The workflows that only run on a schedule. Nothing waits for them, and both were red for over a week before anybody looked.
SCHEDULED = ("e2e.yml", "soak.yml")


def last_scheduled_run(workflow: str) -> dict | None:
    """The newest finished run of a workflow on main, as the gh command reports it."""
    out = subprocess.run(["gh", "run", "list", "--workflow", workflow, "--branch", "main", "--status", "completed", "--limit", "1",
                          "--json", "conclusion,createdAt,url"], capture_output=True, text=True, check=True, timeout=60).stdout
    return next(iter(json.loads(out)), None)


def check_scheduled_runs(run: Run, last_run: Callable[[str], dict | None] = last_scheduled_run) -> None:
    for workflow in SCHEDULED:
        name = f"the last {workflow} run on main passed"
        try:
            last = last_run(workflow)
        except (OSError, subprocess.SubprocessError) as error:
            run.skip_check(name, f"gh could not say: {error}")
            continue
        run.check(name, bool(last) and last["conclusion"] == "success",
                  f"{last['conclusion']} on {last['createdAt']}, {last['url']}" if last else "it never ran")


def run_release_check(run_command: Callable[[list[str]], str], java: str | None, only: list[str] | None = None) -> str:
    run = Run.start("release-check")
    if not only:
        check_scheduled_runs(run)
    verdicts = [] if run.verdict() == PASS else [FAIL]
    for command in CHECKS:
        if only and command[0] not in only:
            continue
        try:
            verdict = run_command([*command, *(["--java", java] if java else [])])
        except Exception as error:
            verdict = ERROR
            print(f"{command[0]} raised {type(error).__name__}: {error}", flush=True)
        verdicts.append(verdict)
        if verdict == SKIP:
            run.skip_check(command[0], "refused to run, see its own output")
        else:
            run.check(command[0], verdict in (PASS, FLAKY), verdict)
    run.notes["verdicts"] = verdicts
    # A check that could not run has checked nothing, so a release check with a skip in it is not a pass.
    return run.finish(SKIP if SKIP in verdicts and worst(verdicts) in (PASS, FLAKY) else worst(verdicts))
