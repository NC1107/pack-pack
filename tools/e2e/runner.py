"""Run scenarios under the result contract, the flake policy and the suite's negative-control rule.

One announced run per command: `RUN <id>` first, `RESULT <id> <verdict> ...` last, result.json and an artifacts
directory with samples.jsonl (and terrain_track.png when a flight failed). Inside it:

- an infrastructure failure (the server died, RCON or the clock misbehaved) is retried once with the same options,
  and a pass after a retry is FLAKY; an assertion failure is never retried;
- `--repeat N` runs the scenario N times as child runs and reports the worst verdict, for confirming a physics result;
- the suite runs the negative control first and calls every moving-ship PASS INVALID if the control did not see
  its grounding, because then nothing proves the terrain sources can see one.
"""

from __future__ import annotations

import shutil
import traceback

from e2e import scenarios
from e2e.clock import ClockError
from e2e.rcon import RconError
from e2e.result import ERROR, FAIL, FLAKY, INVALID, PASS, SKIP, Run
from e2e.scenarios import Invalid, Skip, Spec
from e2e.scenarios.context import Context, Options
from e2e.server import ServerDied
from e2e.ship import LaunchRefused
from e2e.telemetry import TelemetryError

# Faults of the harness or the machine, which a rerun can clear. Everything else a scenario raises is its own bug:
# OSError is left out on purpose, since a FileNotFoundError or PermissionError is a wrong path in the scenario and
# only its ConnectionError and TimeoutError subclasses say the machine or the server went away.
INFRA = (ServerDied, RconError, ClockError, TelemetryError, TimeoutError, ConnectionError)
NEGATIVE_CONTROL = "sub.negative_control"
ATTEMPTS = 2


def worst(verdicts: list[str]) -> str:
    """The verdict of a group: the most serious one, and PASS only when nothing but passes and skips are in it."""
    for verdict in (ERROR, FAIL, INVALID, FLAKY):
        if verdict in verdicts:
            return verdict
    return SKIP if verdicts and all(v == SKIP for v in verdicts) else PASS


def record_traceback(run: Run) -> None:
    """Print the exception being handled and keep it with the run's artifacts."""
    text = traceback.format_exc()
    print(text, end="", flush=True)
    (run.artifacts / "traceback.txt").write_text(text, encoding="utf-8")


def attempt(spec: Spec, run: Run, options: Options, number: int) -> tuple[str, str, Exception | None]:
    """One try at a scenario: its verdict, the reason, and the exception that was infrastructure, if any."""
    ctx = Context(run, options, number, spec.requires)
    ctx.samples_path.touch()
    failed = True
    try:
        try:
            ctx.require(*spec.requires)
            spec.run(ctx)
            ctx.finish_flights()
            failed = run.verdict() != PASS
            return run.verdict(), "", None
        except Skip as skip:
            failed = False
            return SKIP, str(skip), None
        except LaunchRefused as refused:
            run.check("the helm launched the ship", False, str(refused))
            return FAIL, str(refused), None
        except Invalid as invalid:
            run.check("the scenario started from the state it claims to test", False, str(invalid))
            return INVALID, str(invalid), None
        except INFRA as error:
            record_traceback(run)
            return ERROR, f"{type(error).__name__}: {error}", error
        except Exception as error:
            record_traceback(run)
            return ERROR, f"{type(error).__name__}: {error}", None
    finally:
        ctx.close(failed)


def stash_attempt(run: Run, number: int, error: str) -> None:
    """Keep a failed first attempt's checks and files out of the way of the second."""
    run.notes.setdefault("attempts", []).append({"attempt": number, "error": error,
                                                 "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail}
                                                            for c in run.checks]})
    folder = run.artifacts / f"attempt-{number}"
    folder.mkdir(exist_ok=True)
    for entry in run.artifacts.iterdir():
        if entry.name.startswith(("attempt-", "result.json")) or entry.name.startswith("repeat-"):
            continue
        shutil.move(entry, folder / entry.name)
    run.checks.clear()
    run.skipped.clear()


def execute(spec: Spec, run: Run, options: Options) -> tuple[str, str]:
    """Run a scenario in `run`, with the flake policy. Returns the verdict and the reason for it."""
    verdict, reason, error = attempt(spec, run, options, 1)
    if error is None:
        return verdict, reason
    stash_attempt(run, 1, reason)
    print(f"infrastructure error, trying once more: {reason}", flush=True)
    retried, retry_reason, retry_error = attempt(spec, run, options, 2)
    if retried == PASS:
        run.notes["flaky"] = f"passed on the second attempt after: {reason}"
        return FLAKY, run.notes["flaky"]
    return retried, retry_reason or reason


def guarded_execute(spec: Spec, run: Run, options: Options) -> tuple[str, str]:
    """`execute`, with anything the runner itself trips over turned into this scenario's ERROR, so the rest of a
    suite still runs."""
    try:
        return execute(spec, run, options)
    except Exception as error:
        record_traceback(run)
        return ERROR, f"{type(error).__name__}: {error}"


def run_scenario(name: str, options: Options, repeat: int = 1, control_first: bool = False) -> str:
    registry = scenarios.load()
    spec = registry[name]
    run = Run.start(name)
    run.notes["summary"] = spec.summary
    try:
        if control_first and name != NEGATIVE_CONTROL:
            return run_with_control(spec, run, options, repeat)
        return finish_group(spec, run, options, repeat)
    except Exception as error:
        traceback.print_exc()
        return run.finish(ERROR, f"{type(error).__name__}: {error}")


def finish_group(spec: Spec, run: Run, options: Options, repeat: int) -> str:
    if repeat == 1:
        verdict, reason = execute(spec, run, options)
        return run.finish(verdict, reason)
    verdicts = []
    for i in range(1, repeat + 1):
        child = Run.child(spec.name, run.artifacts / f"repeat-{i}")
        verdict, reason = execute(spec, child, options)
        verdict = child.finish(verdict, reason)
        verdicts.append(verdict)
        run.check(f"repeat {i}/{repeat}", verdict in (PASS, SKIP), f"{verdict} {reason}".strip())
    run.notes["repeats"] = verdicts
    return run.finish(worst(verdicts), "")


def run_with_control(spec: Spec, run: Run, options: Options, repeat: int) -> str:
    control = scenarios.REGISTRY[NEGATIVE_CONTROL]
    child = Run.child(NEGATIVE_CONTROL, run.artifacts / "negative-control")
    control_verdict, control_reason = execute(control, child, options)
    child.finish(control_verdict, control_reason)
    run.notes["negative_control"] = control_verdict
    if control_verdict not in (PASS, SKIP):
        run.check("the negative control saw its grounding", False, f"{control_verdict} {control_reason}")
    verdict = finish_group(spec, run, options, repeat)
    return verdict


def invalidated(spec: Spec, verdict: str, control: str | None) -> str:
    """A moving-ship pass means nothing unless the same suite's negative control grounded the ship."""
    if spec.moving and verdict in (PASS, FLAKY) and control not in (PASS,):
        return INVALID
    return verdict


def parse_shard(text: str) -> tuple[int, int]:
    number, count = (int(part) for part in text.split("/"))
    if not 1 <= number <= count:
        raise ValueError(f"shard {text}: the first number is 1 to the second")
    return number, count


def suite_names(registry: dict[str, Spec], only: list[str] | None = None, shard: tuple[int, int] = (1, 1)) -> list[str]:
    """The scenarios of one shard of the suite. Every shard starts with the negative control, which its moving passes need."""
    names = [n for n in registry if (only is None or n in only) and n != NEGATIVE_CONTROL]
    number, count = shard
    bins: list[list[str]] = [[] for _ in range(count)]
    for name in sorted(names, key=lambda n: -registry[n].minutes):
        min(bins, key=lambda b: sum(registry[n].minutes for n in b)).append(name)
    mine = [n for n in names if n in bins[number - 1]]
    controlled = NEGATIVE_CONTROL in registry and (only is None or NEGATIVE_CONTROL in only)
    return [NEGATIVE_CONTROL, *mine] if controlled else mine


def run_suite(options: Options, only: list[str] | None = None, shard: tuple[int, int] = (1, 1)) -> str:
    registry = scenarios.load()
    names = suite_names(registry, only, shard)
    run = Run.start("suite")
    results: dict[str, str] = {}
    control: str | None = None
    try:
        for name in names:
            spec = registry[name]
            child = Run.child(name, run.artifacts / name)
            verdict, reason = guarded_execute(spec, child, options)
            if name == NEGATIVE_CONTROL:
                control = verdict
            final = invalidated(spec, verdict, control)
            if final != verdict:
                reason = f"{verdict}, but the negative control {control or 'did not run'}: {reason}".strip()
            final = child.finish(final, reason)
            results[name] = final
            if final == SKIP:
                run.skip_check(name, reason)
            else:
                run.check(name, final in (PASS, FLAKY), f"{final} {reason}".strip())
            print(f"== {name}: {final}", flush=True)
    except Exception as error:
        traceback.print_exc()
        run.notes["results"] = results
        return run.finish(ERROR, f"{type(error).__name__}: {error}")
    run.notes["results"] = results
    run.notes["negative_control"] = control
    return run.finish(worst(list(results.values())), "")

