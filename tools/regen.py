#!/usr/bin/env python3
"""Rebuild every generated file in the repo, in the order they depend on each other.

    python3 tools/regen.py                  # rewrite whatever is stale
    python3 tools/regen.py --check          # exit 1 if anything is stale; the tree is left as it was
    python3 tools/regen.py --skip tweaks    # leave steps out (comma separated); --only runs just those

The steps:

- harpoonable: the harpoon's entity tag, from Hybrid Aquatic's jar (tools/harpoonable.py);
- wrecks: the crushed wreck templates (tools/wreck_templates/generate.py);
- layers: the files generated from tools/world_layers.py (the Layers.java of both patched mods, the tweaks mod's
  WorldLayers.java, the depth keys of helm_constants.json and submarine_hull.json, the README's layers block);
- worldgen: the datapack, the start sub's functions, Lost Cities profiles and In Control rules (tools/build_worldgen.py,
  which reads tools/start_sub.py);
- quests: the quest book (tools/build_quests.py);
- backpacks: Sophisticated Backpacks' recipes on the pack's tiers, from the mod's jar (tools/backpack_tiers.py);
- jei: the items JEI hides while the Nether and End are shut, from tests/fixtures/jei_hidden.json (tools/jei_hidden.py);
- tweaks: the tweaks mod's jar, built with Gradle and copied into pack/mods (after worldgen and quests, which write into
  its resources);
- patched: the Lost Cities and Lost Worlds jars, rebuilt from upstream only when their patches changed
  (tools/patched_jars.json records what each jar was built from);
- packwiz: `packwiz refresh`, or in --check the index check of tools/check_repo.py.

The generators read mod jars from an installed server.
They get a view of the shared install (run/server here or in the main checkout) whose mods are this checkout's server
set, so a stale install cannot change what they write.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import check_repo
import world_layers
from e2e.server import default_base, link_tree, sync_server_mods

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
PACK = REPO / "pack"
TWEAKS = TOOLS / "tweaks-mod"
TWEAKS_JAR = "packpack-tweaks-1.0.0.jar"
PATCHED_STAMP = TOOLS / "patched_jars.json"
# Everything a step may write, as (folder, glob). --check compares and restores these, so no step may write elsewhere.
WATCHED = ((PACK, "**/*"), (TWEAKS / "src" / "main" / "resources", "**/*"), (TOOLS / "wreck_templates", "*.nbt"),
           (TOOLS, PATCHED_STAMP.name), (REPO, "README.md"), (TOOLS / "lostworlds", "Layers.java"),
           (TOOLS / "lostcities", "Layers.java"), (TWEAKS / "src" / "main" / "java" / "dev" / "nc1107" / "packpack", "WorldLayers.java"))
PACKWIZ_CANDIDATES = ("packwiz", str(Path.home() / "go" / "bin" / "packwiz"))
JDK21_CANDIDATES = (Path.home() / ".jdk21",)
OUTPUT_TAIL = 30


@dataclass(frozen=True)
class Patched:
    """A mod jar the pack builds from an upstream commit with its own patch."""
    name: str
    url: str
    commit: str
    patches: tuple[str, ...]
    # Repo file -> where it goes in the upstream tree, copied in before the patches are applied.
    copies: dict[str, str]
    built: str
    shipped: str

    def inputs(self) -> list[Path]:
        return [REPO / p for p in (*self.copies, *self.patches)]

    def inputs_hash(self) -> str:
        digest = hashlib.sha256(f"{self.url}@{self.commit}\n".encode())
        for path in self.inputs():
            digest.update(path.relative_to(REPO).as_posix().encode() + b"\n" + path.read_bytes())
        return digest.hexdigest()


PATCHED = (
    Patched("lostcities", "https://github.com/McJtyMods/LostCities.git", "f51134688e33157c59ac5e8bf534c85c73ffb80d",
            ("tools/lostcities/lostcities.patch",),
            {"tools/lostcities/Layers.java": "src/main/java/mcjty/lostcities/worldgen/lost/Layers.java"}, "build/libs/lostcities-1.21-8.4.8.jar",
            "pack/mods/lostcities-1.21-8.4.8-packpack.jar"),
    Patched("lostworlds", "https://github.com/McJtyMods/LostWorlds.git", "29599061f17cb663591ccfef3b6e7404d2247547",
            ("tools/lostworlds/LWChunkGenerator.patch",),
            {"tools/lostworlds/SeaFloor.java": "src/main/java/mcjty/lostworlds/worldgen/SeaFloor.java",
             "tools/lostworlds/Layers.java": "src/main/java/mcjty/lostworlds/worldgen/Layers.java"},
            "build/libs/lostworlds-1.21-2.0.0.jar", "pack/mods/lostworlds-1.21-2.0.0-packpack.jar"),
)


class StepFailed(RuntimeError):
    pass


@dataclass
class Context:
    check: bool
    java_home: Path | None
    server: Path | None = None
    rebuild: set[str] = field(default_factory=set)
    # Stale findings a step can only report (in --check nothing is built).
    stale: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Step:
    name: str
    run: Callable[[Context], None]
    needs_server: bool = False


# ---- snapshots ------------------------------------------------------------------------------------------------------

def watched_files() -> list[Path]:
    return sorted({path for root, pattern in WATCHED for path in root.glob(pattern) if path.is_file()})


def content_key(path: Path) -> str:
    """A file's content; a gzipped NBT counts by what it holds, since the gzip bytes depend on the zlib build."""
    data = path.read_bytes()
    if path.suffix == ".nbt":
        try:
            data = gzip.decompress(data)
        except OSError:
            pass
    return hashlib.sha256(data).hexdigest()


def snapshot() -> dict[Path, str]:
    return {path: content_key(path) for path in watched_files()}


def changes(before: dict[Path, str], after: dict[Path, str]) -> list[str]:
    paths = set(before) | set(after)
    return sorted(p.relative_to(REPO).as_posix() for p in paths if before.get(p) != after.get(p))


@contextmanager
def backup() -> Iterator[Callable[[], None]]:
    """Copy the watched files aside; the yielded function puts them back exactly and removes files that were not there."""
    with tempfile.TemporaryDirectory(prefix="regen-backup-") as tmp:
        saved = {}
        for path in watched_files():
            copy = Path(tmp) / path.relative_to(REPO)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy)
            saved[path] = copy

        def restore() -> None:
            for path in watched_files():
                if path not in saved:
                    path.unlink()
            for path, copy in saved.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(copy, path)

        yield restore


def keep_equivalent_nbt(before: dict[Path, str], originals: dict[Path, bytes]) -> None:
    for path, raw in originals.items():
        if path.is_file() and content_key(path) == before.get(path) and path.read_bytes() != raw:
            path.write_bytes(raw)


# ---- processes ------------------------------------------------------------------------------------------------------

def run(command: list[str], cwd: Path = REPO, env: dict[str, str] | None = None) -> str:
    proc = subprocess.run(command, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True,
                          check=False)
    output = proc.stdout + proc.stderr
    if proc.returncode != 0:
        tail = "\n".join(output.splitlines()[-OUTPUT_TAIL:])
        raise StepFailed(f"{' '.join(command)} exited {proc.returncode}:\n{tail}")
    return output


def python(script: str, *args: str, env: dict[str, str] | None = None) -> str:
    return run([sys.executable, str(TOOLS / script), *args], env=env)


def java_major(java_home: Path) -> int | None:
    java = java_home / "bin" / ("java.exe" if os.name == "nt" else "java")
    if not java.is_file():
        return None
    out = subprocess.run([str(java), "-version"], capture_output=True, text=True, check=False).stderr
    digits = out.split('"')[1].split(".")[0] if '"' in out else ""
    return int(digits) if digits.isdigit() else None


def find_java_home(explicit: str | None) -> Path | None:
    """Gradle needs Java 21 (it fails on 25): --java-home, else $JAVA_HOME, ~/.jdk21 or $PACK_JAVA's JDK if one is 21."""
    if explicit:
        return Path(explicit)
    candidates = [Path(os.environ["JAVA_HOME"])] if os.environ.get("JAVA_HOME") else []
    candidates += list(JDK21_CANDIDATES)
    if os.environ.get("PACK_JAVA"):
        candidates.append(Path(os.environ["PACK_JAVA"]).resolve().parent.parent)
    return next((home for home in candidates if java_major(home) == 21), None)


def gradle(project: Path, ctx: Context, *tasks: str) -> None:
    if ctx.java_home is None:
        raise StepFailed("no Java 21 found for Gradle: pass --java-home or set JAVA_HOME")
    wrapper = project / ("gradlew.bat" if os.name == "nt" else "gradlew")
    run([str(wrapper), *tasks, "--no-daemon", "-q"], cwd=project, env={"JAVA_HOME": str(ctx.java_home)})


def packwiz() -> str | None:
    return next((found for c in PACKWIZ_CANDIDATES if (found := shutil.which(c))), None)


@contextmanager
def server_view() -> Iterator[Path]:
    """The shared server install as the generators should see it: everything linked, and a mods folder of hardlinks
    that is the pack's server set (missing mods fetched into .cache, mods the pack dropped left out)."""
    try:
        base = default_base()
    except FileNotFoundError as missing:
        raise StepFailed(f"{missing} (a worktree gets the main checkout's from tools/bootstrap_worktree.py)") from None
    view = Path(tempfile.mkdtemp(prefix="regen-server-", dir=REPO / "run" if (REPO / "run").is_dir() else None))
    try:
        for entry in base.iterdir():
            if entry.name != "mods":
                (view / entry.name).symlink_to(entry.resolve(), target_is_directory=entry.is_dir())
        link_tree(base / "mods", view / "mods")
        sync_server_mods(PACK, view)
        yield view
    finally:
        shutil.rmtree(view, ignore_errors=True)


# ---- steps ----------------------------------------------------------------------------------------------------------

def harpoonable(ctx: Context) -> None:
    assert ctx.server
    jar = next(iter(sorted((ctx.server / "mods").glob("hybrid_aquatic-*.jar"))), None)
    if jar is None:
        raise StepFailed("the pack's server mods have no hybrid_aquatic jar")
    python("harpoonable.py", str(jar))


def wrecks(ctx: Context) -> None:
    python("wreck_templates/generate.py")


def layers(ctx: Context) -> None:
    world_layers.write()


def worldgen(ctx: Context) -> None:
    assert ctx.server
    python("build_worldgen.py", env={"PACKPACK_SERVER": str(ctx.server)})


def quests(ctx: Context) -> None:
    python("build_quests.py")


def backpacks(ctx: Context) -> None:
    assert ctx.server
    jar = next(iter(sorted((ctx.server / "mods").glob("sophisticatedbackpacks-*.jar"))), None)
    if jar is None:
        raise StepFailed("the pack's server mods have no sophisticatedbackpacks jar")
    python("backpack_tiers.py", "--update", "--jar", str(jar))


def jei(ctx: Context) -> None:
    python("jei_hidden.py", "--write")


def tweaks(ctx: Context) -> None:
    gradle(TWEAKS, ctx, "assemble")
    shutil.copy2(TWEAKS / "build" / "libs" / TWEAKS_JAR, PACK / "mods" / TWEAKS_JAR)


def read_stamps() -> dict[str, dict]:
    return json.loads(PATCHED_STAMP.read_text("utf-8")) if PATCHED_STAMP.is_file() else {}


def write_stamps(stamps: dict[str, dict]) -> None:
    PATCHED_STAMP.write_text(json.dumps(stamps, indent=2, sort_keys=True) + "\n", "utf-8")


def stamp_of(spec: Patched) -> dict[str, str]:
    return {"inputs_sha256": spec.inputs_hash(),
            "jar_sha256": hashlib.sha256((REPO / spec.shipped).read_bytes()).hexdigest()}


def patched_staleness(spec: Patched, stamps: dict[str, dict]) -> str | None:
    recorded = stamps.get(spec.name)
    if recorded is None:
        return "no record of what it was built from"
    now = stamp_of(spec)
    if recorded["inputs_sha256"] != now["inputs_sha256"]:
        return f"its inputs changed ({', '.join(p.relative_to(REPO).as_posix() for p in spec.inputs())})"
    if recorded["jar_sha256"] != now["jar_sha256"]:
        return f"{spec.shipped} is not the jar that was built from them"
    return None


def build_patched(spec: Patched, ctx: Context) -> None:
    """Clone upstream once into the shared cache, then build in a throwaway clone of it, so builds never share a tree."""
    mirror = REPO / ".cache" / "upstream" / f"{spec.name}.git"
    if not mirror.is_dir():
        run(["git", "clone", "--quiet", "--mirror", spec.url, str(mirror)])
    elif run(["git", "-C", str(mirror), "cat-file", "-t", spec.commit]).strip() != "commit":
        run(["git", "-C", str(mirror), "fetch", "--quiet", "origin"])
    with tempfile.TemporaryDirectory(prefix=f"regen-{spec.name}-") as tmp:
        tree = Path(tmp) / spec.name
        run(["git", "clone", "--quiet", "--shared", str(mirror), str(tree)])
        run(["git", "-C", str(tree), "checkout", "--quiet", spec.commit])
        for source, target in spec.copies.items():
            shutil.copy2(REPO / source, tree / target)
        for patch in spec.patches:
            run(["git", "-C", str(tree), "apply", str(REPO / patch)])
        gradle(tree, ctx, "build", "-x", "test")
        shutil.copy2(tree / spec.built, REPO / spec.shipped)


def patched(ctx: Context) -> None:
    stamps = read_stamps()
    for spec in PATCHED:
        reason = "asked to rebuild" if spec.name in ctx.rebuild else patched_staleness(spec, stamps)
        if reason is None:
            continue
        if ctx.check:
            ctx.stale.append(f"{spec.shipped}: {reason}; run tools/regen.py to rebuild it")
            continue
        print(f"  building {spec.name}: {reason}", flush=True)
        build_patched(spec, ctx)
        stamps[spec.name] = stamp_of(spec)
        write_stamps(stamps)


def refresh_packwiz(ctx: Context) -> None:
    if ctx.check:
        ctx.stale.extend(f"{p.path}: {p.message}" for p in check_repo.check_packwiz_index())
        return
    binary = packwiz()
    if binary is None:
        raise StepFailed("packwiz not found on PATH or in ~/go/bin; go install github.com/packwiz/packwiz@latest")
    run([binary, "refresh"], cwd=PACK)


STEPS = (
    Step("harpoonable", harpoonable, needs_server=True),
    Step("wrecks", wrecks),
    Step("layers", layers),
    Step("worldgen", worldgen, needs_server=True),
    Step("quests", quests),
    Step("backpacks", backpacks, needs_server=True),
    Step("jei", jei),
    Step("tweaks", tweaks),
    Step("patched", patched),
    Step("packwiz", refresh_packwiz),
)
STEP_NAMES = tuple(step.name for step in STEPS)


def step_list(value: str) -> set[str]:
    names = {n.strip() for n in value.split(",") if n.strip()}
    unknown = names - set(STEP_NAMES)
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown step(s) {sorted(unknown)}; the steps are {', '.join(STEP_NAMES)}")
    return names


def unmerged_generated() -> list[str]:
    """Generated files a merge left conflicted (.gitattributes keeps git from merging them), which a run rewrote."""
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=REPO, capture_output=True, text=True,
                         check=False).stdout.split()
    watched = set(watched_files())
    return [p for p in out if REPO / p in watched]


def regenerate(steps: list[Step], ctx: Context) -> dict[str, list[str]]:
    """Run the steps in order and return the files each one changed."""
    changed: dict[str, list[str]] = {}
    current = snapshot()
    view = server_view() if any(step.needs_server for step in steps) else None
    with view if view is not None else _no_server() as server:
        ctx.server = server
        for step in steps:
            started = time.monotonic()
            # A template whose gzip bytes differ only by the zlib build keeps its committed bytes, so neither git nor
            # the packwiz index sees a change.
            originals = {p: p.read_bytes() for p in current if p.suffix == ".nbt"}
            step.run(ctx)
            if originals:
                keep_equivalent_nbt(current, originals)
            after = snapshot()
            changed[step.name] = changes(current, after)
            current = after
            print(f"{step.name:12} {time.monotonic() - started:6.1f}s  "
                  f"{len(changed[step.name])} file(s) changed" + (f": {summarise(changed[step.name])}"
                                                                    if changed[step.name] else ""), flush=True)
    return changed


@contextmanager
def _no_server() -> Iterator[None]:
    yield None


def summarise(paths: list[str], limit: int = 6) -> str:
    shown = ", ".join(paths[:limit])
    return shown + (f" and {len(paths) - limit} more" if len(paths) > limit else "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     epilog=f"steps, in order: {', '.join(STEP_NAMES)}")
    parser.add_argument("--check", action="store_true",
                        help="fail if any generated file is stale, and put every file back as it was")
    parser.add_argument("--only", type=step_list, help="run only these steps (comma separated)")
    parser.add_argument("--skip", type=step_list, default=set(), help="leave these steps out (comma separated)")
    parser.add_argument("--rebuild", type=lambda v: {n for n in v.split(",") if n}, default=set(), help="rebuild these patched jars even if their patches did not change "
                                            f"({', '.join(p.name for p in PATCHED)})")
    parser.add_argument("--java-home", help="the Java 21 JDK for Gradle (default: $JAVA_HOME, ~/.jdk21 or $PACK_JAVA's)")
    args = parser.parse_args()
    unknown = args.rebuild - {p.name for p in PATCHED}
    if unknown:
        parser.error(f"--rebuild takes {', '.join(p.name for p in PATCHED)}, not {sorted(unknown)}")

    steps = [s for s in STEPS if (args.only is None or s.name in args.only) and s.name not in args.skip]
    ctx = Context(check=args.check, java_home=find_java_home(args.java_home), rebuild=args.rebuild)
    try:
        if args.check:
            with backup() as restore:
                try:
                    changed = regenerate(steps, ctx)
                finally:
                    restore()
        else:
            changed = regenerate(steps, ctx)
    except StepFailed as failure:
        print(f"FAILED: {failure}", file=sys.stderr)
        return 2

    stale = [f"{path} (from {name})" for name, paths in changed.items() for path in paths] + ctx.stale
    if args.check:
        for line in stale:
            print(f"STALE: {line}")
        print("generated files are current" if not stale else f"{len(stale)} stale; run python3 tools/regen.py")
        return 1 if stale else 0
    all_changed = {p for paths in changed.values() for p in paths}
    conflicted = unmerged_generated()
    if conflicted:
        print(f"regenerated {len(conflicted)} conflicted file(s); stage them: git add {' '.join(conflicted)}")
    print(f"{len(all_changed)} file(s) regenerated" if all_changed else "nothing was stale")
    return 0


if __name__ == "__main__":
    sys.exit(main())
