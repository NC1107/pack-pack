"""Ramming: a hard collision cracks the hull at the impact point but never breaks a plate, the cracks lower her hull
limit, the dome glass it hits and the floor stay intact, and a slow landing on the floor does nothing."""

from __future__ import annotations

import re

from e2e.scenarios import scenario
from e2e.scenarios.context import Context, rebase_contacts
from e2e.scenarios.sub import launch_phase
from e2e.ship import Flight, forward_lever, reverse_lever

GLASS = "packpack_tweaks:dome_glass"
WALL_X = (60, 62)
WALL_HALF_WIDTH = 24
WALL_Y = (-40, 24)
DRIVE_S = 90
SETTLE_S = 3
LAND_S = 60
RESTED_S = 10
LAND_BELOW_FLOOR = 4
RAM_LOG = "Ram: ship"
AT_LAST = re.compile(r"(\d+) already at the last crack")
LAST_CRACK = 3
BACK_S = 12
# A ram lands a block or two higher or lower each time (131 then 135 in one run), so it takes from two to a few more
# rams before one meets a plate a ram already left at its last crack.
MAX_AGAIN = 5
HEARD = re.compile(r"Hull alarm heard: packpack_tweaks:(hull\.\w+) volume ([\d.]+) at [^,]+, ([\d.]+) m from cracked block")
ALARM = re.compile(r"Ram alarm: ship \S+ packpack_tweaks:hull\.\w+ at .*, the (.+)$")
MARKED = re.compile(r"Ram mark: ship \S+ cell (.+) shown (\d+) times")
# The sound is played at the face of the cracked block toward the cabin, half a block from its middle.
AT_THE_BLOCK_M = 0.75
# HullAlarm.MARK_TICKS and MARK_EVERY: the marks drip for 30 s, a puff every half second.
MARK_S = 30
MARK_PUFFS = 50


def hardest(window: list[dict]) -> float:
    """The fastest closing speed among the contacts the window's samples list."""
    speeds = [abs(c["impact_velocity"]) for s in rebase_contacts(window) for c in s["contacts"].get("last", [])]
    first = [abs(s["contacts"]["first"]["impact_velocity"]) for s in rebase_contacts(window) if s["contacts"].get("first")]
    return max(speeds + first, default=0.0)


def cracks(sample: dict) -> int:
    return int((sample.get("deep_seas") or {}).get("cracks") or 0)


def glass_missing(world) -> int:
    """How many cells of the wall are no longer glass: refilling only the water reports how many it filled."""
    reply = world.server.rcon(f"fill {WALL_X[0]} {WALL_Y[0]} {-WALL_HALF_WIDTH} {WALL_X[1]} {WALL_Y[1]} {WALL_HALF_WIDTH} "
                              f"{GLASS} replace minecraft:water", resend=True)
    digits = [int(word) for word in reply.replace(",", " ").split() if word.isdigit()]
    return digits[0] if "filled" in reply.lower() and "no blocks" not in reply.lower() and digits else 0


def rams_logged(world, mark: int) -> list[str]:
    return [line for line in world.server.log_since(mark).splitlines() if RAM_LOG in line]


def found(world, mark: int, pattern: re.Pattern) -> list[re.Match]:
    return [m for m in map(pattern.search, world.server.log_since(mark).splitlines()) if m]


def check_alarm(ctx: Context, world, mark: int, sound: str) -> None:
    """The ram's alarm went out as `sound`, on a cracked block, and named where on the hull it is."""
    heard = found(world, mark, HEARD)
    ctx.note(**{f"heard_{sound}": [m.group(0) for m in heard]})
    ctx.check(f"the ram sounded {sound} at a cracked block",
              any(m.group(1) == sound and float(m.group(3)) <= AT_THE_BLOCK_M for m in heard),
              "; ".join(m.group(0) for m in heard) or "no hull alarm sent")
    named = found(world, mark, ALARM)
    ctx.check("the alarm named the side of the hull", bool(named) and all(m.group(1).strip() for m in named),
              "; ".join(m.group(0) for m in named) or "no alarm logged")


def ram(flight: Flight) -> list[dict]:
    """Drive bow first until the hull touches something, push a moment, let go: the samples from just before."""
    mark = len(flight.samples)
    flight.open_contact_window()
    flight.set_lever(forward_lever(), True)
    started = flight.samples[mark - 1]["contacts"]["count"]
    flight.run(DRIVE_S, until=lambda s: s["contacts"]["count"] > started)
    flight.run(SETTLE_S)
    flight.set_lever(forward_lever(), False)
    flight.run(SETTLE_S)
    return flight.samples[mark - 1:]


def back_off(flight: Flight) -> None:
    flight.set_lever(reverse_lever(), True)
    flight.run(BACK_S)
    flight.set_lever(reverse_lever(), False)
    flight.run(SETTLE_S)


def at_last_crack(line: str) -> int:
    found = AT_LAST.search(line)
    return int(found.group(1)) if found else 0


def deep_seas(sample: dict) -> dict:
    return sample.get("deep_seas") or {}


def deepest_crack(sample: dict) -> int:
    return max((cell[3] for cell in deep_seas(sample).get("crack_cells") or []), default=0)


@scenario("sub.ram_damage", "bow first into a dome glass wall at full drive with the governor off, again and again: the hull "
          "cracks at the bow with a bang at the cracked block and a mark on it, her hull limit drops, rammed again no plate breaks "
          "past its last crack and the cabin stays sealed, the glass stays", requires=("helm_set",), moving=True)
def ram_damage(ctx: Context) -> None:
    world = ctx.boot()
    world.server.rcon(f"fill {WALL_X[0]} {WALL_Y[0]} {-WALL_HALF_WIDTH} {WALL_X[1]} {WALL_Y[1]} {WALL_HALF_WIDTH} {GLASS}",
                      resend=True)
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    flight.set_lever("GOVERNOR", False)
    flight.set_lever("FOLLOW", False)
    flight.run(2)
    before = cracks(flight.last)
    limit_before = deep_seas(flight.last).get("hull_limit")
    log_mark = world.server.mark()
    window = ram(flight)
    speed = hardest(window)
    ctx.note(hardest_impact_mps=round(speed, 3), cracks_before=before, cracks_after=cracks(flight.last))
    ctx.check("the bow hit the wall", rebase_contacts(window)[-1]["contacts"]["count"] > 0, f"hardest {speed:.2f} m/s")
    ctx.check("the ram cracked the hull", cracks(flight.last) > before, f"Deep Seas cracks {before} -> {cracks(flight.last)}")
    logged = rams_logged(world, log_mark)
    ctx.check("the mod logged one ram", len(logged) == 1, "; ".join(logged) or "no ram logged")
    check_alarm(ctx, world, log_mark, "hull.crack")
    flight.run(2)
    limit_after = deep_seas(flight.last).get("hull_limit")
    ctx.check("the cracks lowered her hull limit", isinstance(limit_after, int) and isinstance(limit_before, int)
              and 0 < limit_after < limit_before, f"hull limit {limit_before} -> {limit_after} m")
    again_mark = world.server.mark()
    for _ in range(MAX_AGAIN):
        back_off(flight)
        ram(flight)
        if sum(map(at_last_crack, rams_logged(world, again_mark))) > 0:
            break
    check_alarm(ctx, world, again_mark, "hull.last_crack")
    logged = rams_logged(world, log_mark)
    ctx.note(rams=logged)
    ctx.check(f"rammed again up to {MAX_AGAIN} times, a ram reached a plate already at its last crack",
              sum(map(at_last_crack, logged)) > 0, "; ".join(logged))
    flight.run(SETTLE_S)
    state = deep_seas(flight.last)
    ctx.check("no plate broke: the cracks stop at the last level, nothing breached, the cabin is sealed",
              deepest_crack(flight.last) == LAST_CRACK and not state.get("breached") and state.get("cabin_sealed") is True,
              f"deepest crack {deepest_crack(flight.last)}, breached {state.get('breached')}, "
              f"cabin sealed {state.get('cabin_sealed')}")
    missing = glass_missing(world)
    ctx.check("the dome glass wall is intact", missing == 0, f"{missing} cell(s) of the wall are not glass")
    flight.run(MARK_S + SETTLE_S)
    marks = found(world, log_mark, MARKED)
    ctx.note(marks=[m.group(0) for m in marks])
    ctx.check("every cracked block was marked for the whole 30 s", bool(marks) and all(int(m.group(2)) >= MARK_PUFFS for m in marks),
              "; ".join(m.group(0) for m in marks) or "no marks logged")


@scenario("sub.soft_landing", "HOLD below the floor so the ballast sets her down: resting on the floor cracks nothing",
          requires=("helm_set",), moving=True)
def soft_landing(ctx: Context) -> None:
    world = ctx.boot()
    flight: Flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    flight.set_lever("FOLLOW", False)
    flight.run(2)
    floor = flight.last["keel_min_y"] - (flight.last.get("clearance_below") or 0.0)
    before = cracks(flight.last)
    mark = len(flight.samples)
    log_mark = world.server.mark()
    flight.open_contact_window()
    flight.hold_keel(floor - LAND_BELOW_FLOOR)
    started = flight.samples[mark - 1]["contacts"]["count"]
    flight.run(LAND_S, until=lambda s: s["contacts"]["count"] > started)
    flight.run(RESTED_S)
    window = flight.samples[mark - 1:]
    speed = hardest(window)
    ctx.note(hardest_impact_mps=round(speed, 3), floor=floor, keel=flight.last["keel_min_y"])
    ctx.check("she came down onto the floor", rebase_contacts(window)[-1]["contacts"]["count"] > 0,
              f"keel {flight.last['keel_min_y']:.2f}, floor {floor:.2f}, hardest {speed:.2f} m/s")
    ctx.check("the landing cracked nothing", cracks(flight.last) == before, f"Deep Seas cracks {before} -> {cracks(flight.last)}")
    logged = rams_logged(world, log_mark)
    ctx.check("the mod logged no ram", not logged, "; ".join(logged))
