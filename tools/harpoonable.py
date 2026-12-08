#!/usr/bin/env python3
"""Write the entity type tag of what the harpoon gun may hook, from Hybrid Aquatic's jar.

    python3 tools/harpoonable.py [path/to/hybrid_aquatic.jar]

Hybrid Aquatic's animals do not extend WaterAnimal, so the gun cannot tell a fish by its class: the tag lists the
vanilla fish and squid and every Hybrid Aquatic fish, small cephalopod, critter and crustacean. The gun still refuses
anything over its health limit and anything tagged packpack:enlarged, so the list may be generous; sharks, mammals,
jellyfish (they sting) and minibosses are left out for good.
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAG = ROOT / "tools/tweaks-mod/src/main/resources/data/packpack_tweaks/tags/entity_type/harpoonable.json"
ENTITY_PACKAGE = re.compile(r"^dev/hybridlabs/aquatic/entity/(fish|cephalopod|critter|crustacean)/(\w+)Entity\.class$")
VANILLA = ("cod", "salmon", "tropical_fish", "pufferfish", "squid", "glow_squid")
# Too big to be a catch (the health limit would refuse them as well, and the manta and the sunfish are enlarged).
LEFT_OUT = {"manta_ray", "ocean_sunfish", "colossal_squid", "giant_squid"}


def snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def hybrid_aquatic_ids(jar: Path) -> list[str]:
    with zipfile.ZipFile(jar) as archive:
        found = {snake(m[2]) for m in map(ENTITY_PACKAGE.match, archive.namelist()) if m}
        registered = {k.rsplit(".", 1)[1] for k in json.loads(archive.read("assets/hybrid_aquatic/lang/en_us.json"))
                      if k.startswith("entity.hybrid_aquatic.")}
    return sorted((found & registered) - LEFT_OUT)


def tag_values(jar: Path) -> list[str]:
    return [f"minecraft:{name}" for name in VANILLA] + [f"hybrid_aquatic:{name}" for name in hybrid_aquatic_ids(jar)]


def render(values: list[str]) -> str:
    entries = [{"id": v, "required": False} if v.startswith("hybrid_aquatic:") else v for v in values]
    return json.dumps({"replace": False, "values": entries}, indent=2) + "\n"


def default_jar() -> Path:
    for base in (ROOT, *ROOT.parents):
        for jar in sorted((base / "run/server/mods").glob("hybrid_aquatic-*.jar")):
            return jar
    raise SystemExit("no hybrid_aquatic jar found under run/server/mods; pass one")


if __name__ == "__main__":
    TAG.parent.mkdir(parents=True, exist_ok=True)
    TAG.write_text(render(tag_values(Path(sys.argv[1]) if len(sys.argv) > 1 else default_jar())))
    print(f"wrote {TAG}")
