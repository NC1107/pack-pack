"""The world spawn on a dedicated server: nothing but the pack, an operator or the player's own bed moves it.

The patched Lost Cities used to remember its own spawn (0, ground + 1, 0) when it created the world and put the
world spawn, and the first player with it, back there on the first join, three blocks below the spawn the pack's
build sets. The pack worked around it by setting the spawn again for each new player and on every load, which also
overrode any spawn an operator set on every restart. This checks the cause is gone, with a real client and no help:

1. a server that boots before anyone joins keeps the build's spawn after the first join, with place_new_player not
   setting it again (the checkout's own function does, so this run's copy of the datapack has that line taken out);
2. an operator's /setworldspawn survives a restart of the server (the load function no longer resets it).

The join comes first because the move only happens in the session that created the world: a restart before it
forgets what Lost Cities remembered and hides the bug.

`--lost-cities-jar` and `--load-resets-spawn` put the old behaviour back for a negative control: with both, the same
run must fail both checks.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from e2e import client_tier
from e2e.client_tier import Options, Refused, Tier
from e2e.display import IsolationError
from e2e.result import ERROR, SKIP, Run
from e2e.server import PACK_DIR

OPERATOR_SPAWN = (12, -9, 12)
KEEP_SPAWN = "function packpack:keep_spawn with storage packpack:start"
LOAD_RESETS_SPAWN = "execute if data storage packpack:start built run function packpack:keep_spawn with storage packpack:start"


@dataclass
class SpawnOptions:
    java: str | None = None
    memory: str = "3G"
    keep: bool = False
    lost_cities_jar: Path | None = None
    load_resets_spawn: bool = False


def variant_pack(target: Path, options: SpawnOptions) -> Path:
    """This checkout's pack with place_new_player not setting the spawn, and, for a control, the old pieces put back."""
    target.mkdir(parents=True)
    for folder in ("config", "kubejs"):
        (target / folder).symlink_to(PACK_DIR / folder)
    shutil.copytree(PACK_DIR / "datapacks", target / "datapacks")
    functions = target / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    placed = functions / "place_new_player.mcfunction"
    placed.write_text("".join(line + "\n" for line in placed.read_text().splitlines() if line != KEEP_SPAWN))
    if options.load_resets_spawn:
        load = functions / "start.mcfunction"
        load.write_text(load.read_text() + LOAD_RESETS_SPAWN + "\n")
    (target / "mods").mkdir()
    for jar in (PACK_DIR / "mods").glob("*.jar"):
        if options.lost_cities_jar and jar.name.startswith("lostcities-"):
            continue
        (target / "mods" / jar.name).symlink_to(jar)
    if options.lost_cities_jar:
        shutil.copy2(options.lost_cities_jar, target / "mods" / options.lost_cities_jar.name)
    return target


def spawn_of(tier: Tier) -> list[int]:
    assert tier.world
    return tier.world.helm_status()["world_spawn"]


def operator_spawn_survives_a_restart(tier: Tier) -> None:
    assert tier.server and tier.world
    built = spawn_of(tier)
    tier.rcon("setworldspawn " + " ".join(str(v) for v in OPERATOR_SPAWN))
    set_to = spawn_of(tier)
    tier.server.restart()
    tier.world.wait_built()
    after = spawn_of(tier)
    tier.run.check("a spawn set with /setworldspawn survives a restart of the server",
                   set_to == list(OPERATOR_SPAWN) and after == set_to,
                   f"the build had {built}, the operator set {set_to}, after the restart {after}")
    tier.rcon("setworldspawn " + " ".join(str(v) for v in built))


def first_join_keeps_the_spawn(tier: Tier) -> None:
    assert tier.world
    before = spawn_of(tier)
    origin = tier.world.helm_status().get("origin")
    tier.run.check("the server booted before anyone joined has the build's spawn", before == origin, f"spawn {before}, origin {origin}")
    tier.start_client()
    deadline = time.monotonic() + 30
    while "packpack_started" not in tier.entity("Tags") and time.monotonic() < deadline:
        time.sleep(0.5)
    time.sleep(3.0)
    after = spawn_of(tier)
    tier.run.check("the first join leaves the world spawn where the build put it", after == before, f"{before} before the join, {after} after")


def execute(tier: Tier) -> None:
    tier.preflight()
    tier.start_display()
    tier.boot_server()
    first_join_keeps_the_spawn(tier)
    operator_spawn_survives_a_restart(tier)


def run_spawn_check(options: SpawnOptions) -> str:
    run = Run.start("spawn-check")
    overlay = variant_pack(Path(tempfile.mkdtemp(prefix="spawn-check-")) / "pack", options)
    run.notes.update({"lost_cities_jar": str(options.lost_cities_jar or "the checkout's"),
                      "load_resets_spawn": options.load_resets_spawn, "overlay": str(overlay)})
    tier = Tier(run, Options(java=options.java, memory=options.memory, keep=options.keep, skip_voyage=True, overlay=overlay))
    try:
        try:
            execute(tier)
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
            tier.shutdown(True)
            return run.finish(ERROR, f"{type(error).__name__}: {error}")
    finally:
        if tier.game and tier.game.pgid:
            tier.game.stop()
        shutil.rmtree(overlay.parent, ignore_errors=True)
