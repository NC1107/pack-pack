"""The scenario registry.

A scenario is a function of a Context that makes checks. It is registered under a dotted name
(`sub.launch_hover`) with what it needs from the build, so a scenario that cannot run yet says so and skips,
and does not fail or pass by accident. `python3 tools/e2e_run.py scenario <name>` runs one, `suite` runs all.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass

MODULES = ("sub", "voyage", "dock", "chapter", "world", "contacts", "ram", "ravine", "modules", "hull_cut")

# What a scenario may require of the build, and the commands that supply it (see ship.helm_subcommands).
FEATURES = {
    "helm_set": "the helm's `/packpack helm set governor|mode|clearance|hold` command and the launch phase behind it",
}


class Skip(Exception):
    """This scenario cannot run on this build; the message says why."""


class Invalid(Exception):
    """The scenario could not set up what it claims to test, so its result proves nothing; the message says what."""


@dataclass(frozen=True)
class Spec:
    name: str
    run: Callable
    summary: str
    requires: tuple[str, ...] = ()
    moving: bool = False
    control: bool = False
    # About how long it takes on a CI runner, which is what the suite's shards are balanced by.
    minutes: float = 1.5


REGISTRY: dict[str, Spec] = {}


def scenario(name: str, summary: str, requires: tuple[str, ...] = (), moving: bool = False, control: bool = False,
             minutes: float = 1.5):
    """Register a scenario. `moving` ones fly the ship and are only trusted when the negative control saw a
    grounding in the same suite; `control` marks the negative control itself."""
    unknown = [feature for feature in requires if feature not in FEATURES]
    if unknown:
        raise ValueError(f"{name} requires unknown feature(s) {unknown}")

    def register(function: Callable) -> Callable:
        if name in REGISTRY:
            raise ValueError(f"scenario {name} is registered twice")
        REGISTRY[name] = Spec(name, function, summary, requires, moving, control, minutes)
        return function
    return register


def load() -> dict[str, Spec]:
    for module in MODULES:
        importlib.import_module(f"e2e.scenarios.{module}")
    return REGISTRY
