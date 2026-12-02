"""Respawn probe: a real client joins a dedicated server and dies and respawns, again and again.

The first respawn after a join killed the server JVM in a C2-compiled advancement trigger (SIGSEGV under
PlayerList.respawn), in about half of the client tier's runs (docs/testing.md, "The JVM crash on a respawn"). This runs only that
part, so a cause or a mitigation can be measured: the server's JVM flags are given on the command line
(`--server-jvm-flag`), RCON commands can be run before the first death (`--rcon-before`), and the verdict is whether
the server's JVM survived every respawn. It goes through the same steps as the client tier up to its first death,
because what the server did before the death decides whether the crash happens. Nothing here is a workaround: with
no flags it runs the server exactly as every tier does.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from e2e import client_tier
from e2e.client_tier import Options, Refused, Tier
from e2e.display import IsolationError
from e2e.result import ERROR, SKIP, Run


@dataclass
class ProbeOptions:
    java: str | None = None
    memory: str = "3G"
    deaths: int = 3
    server_jvm: tuple[str, ...] = ()
    before: tuple[str, ...] = ()
    keep: bool = False


def die_and_respawn(tier: Tier, number: int) -> None:
    before = time.monotonic()
    tier.respawn_at_the_spawn()
    alive = tier.server is not None and tier.server.proc is not None and tier.server.proc.poll() is None
    crash = tier.server.jvm_crash() if tier.server else None
    tier.run.check(f"the server survived respawn {number}", alive and not crash,
                   f"{time.monotonic() - before:.0f} s" + (f", JVM crash: {crash[1]}" if crash else ""))


def execute(tier: Tier, deaths: int, before: tuple[str, ...]) -> None:
    tier.preflight()
    tier.start_display()
    spec, _ = tier.preflight_route()
    tier.boot_server()
    tier.pregenerate_route(spec)
    tier.start_client()
    tier.check_join()
    tier.check_jit_guard()
    tier.run.notes["rcon_before_the_deaths"] = list(before)
    for command in before:
        tier.rcon(command.replace("{player}", client_tier.PLAYER))
    for number in range(1, deaths + 1):
        die_and_respawn(tier, number)


def run_probe(options: ProbeOptions) -> str:
    run = Run.start("respawn-probe")
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True,
                             server_jvm=options.server_jvm))
    try:
        try:
            execute(tier, options.deaths, options.before)
            return client_tier.finish(tier)
        except (Refused, IsolationError) as refusal:
            print(f"REFUSED: {refusal}", flush=True)
            tier.shutdown(True)
            return run.finish(SKIP if isinstance(refusal, Refused) else ERROR, f"refused to run: {refusal}")
        except Exception as error:
            import traceback
            text = traceback.format_exc()
            print(text, flush=True)
            (run.artifacts / "traceback.txt").write_text(text, encoding="utf-8")
            crashed = client_tier.server_jvm_crashed(tier)
            tier.shutdown(True)
            return run.finish() if crashed else run.finish(ERROR, f"{type(error).__name__}: {error}")
    finally:
        if tier.game and tier.game.pgid:
            tier.game.stop()
