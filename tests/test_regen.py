import argparse
import gzip
import json
import subprocess
from pathlib import Path

import pytest

import bootstrap_worktree
import regen

REPO = Path(__file__).resolve().parents[1]


def generated_patterns() -> list[str]:
    lines = (REPO / ".gitattributes").read_text().splitlines()
    return [line.split()[0] for line in lines if "linguist-generated" in line]


def test_every_file_marked_generated_is_one_regen_watches_and_restores():
    watched = set(regen.watched_files())
    for pattern in generated_patterns():
        matches = [p for p in REPO.glob(pattern.lstrip("/")) if p.is_file()]
        assert matches, f"{pattern} matches nothing"
        assert set(matches) <= watched, f"{pattern} has files --check would neither compare nor restore"


def test_generated_text_files_are_never_merged_line_by_line():
    files = ["pack/index.toml", "pack/datapacks/pack-pack-worldgen/pack.mcmeta", "pack/config/ftbquests/quests/data.snbt",
             "tools/patched_jars.json"]
    out = subprocess.run(["git", "check-attr", "merge", "linguist-generated", "--", *files], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout
    assert out.count(": merge: unset") == len(files) and out.count(": linguist-generated: set") == len(files)
    hand_edited = subprocess.run(["git", "check-attr", "merge", "--", "pack/pack.toml"], cwd=REPO,
                                 capture_output=True, text=True, check=True).stdout
    assert "unspecified" in hand_edited, "pack.toml holds versions people edit, so it merges normally"


def test_a_gzipped_template_counts_by_what_it_holds(tmp_path):
    a, b = tmp_path / "a.nbt", tmp_path / "b.nbt"
    a.write_bytes(gzip.compress(b"wreck", mtime=0, compresslevel=1))
    b.write_bytes(gzip.compress(b"wreck", mtime=0, compresslevel=9))
    assert a.read_bytes() != b.read_bytes() and regen.content_key(a) == regen.content_key(b)


def test_equivalent_templates_keep_their_committed_bytes(tmp_path):
    nbt = tmp_path / "w.nbt"
    original = gzip.compress(b"wreck", mtime=0, compresslevel=9)
    nbt.write_bytes(original)
    before = {nbt: regen.content_key(nbt)}
    nbt.write_bytes(gzip.compress(b"wreck", mtime=0, compresslevel=1))
    regen.keep_equivalent_nbt(before, {nbt: original})
    assert nbt.read_bytes() == original


def test_changes_lists_added_removed_and_rewritten_files():
    a, b, c = REPO / "x", REPO / "y", REPO / "z"
    assert regen.changes({a: "1", b: "2"}, {a: "1", b: "3", c: "4"}) == ["y", "z"]
    assert regen.changes({a: "1"}, {}) == ["x"]


def patched_spec(tmp_path: Path, monkeypatch) -> regen.Patched:
    monkeypatch.setattr(regen, "REPO", tmp_path)
    (tmp_path / "fix.patch").write_text("patch")
    (tmp_path / "mod.jar").write_bytes(b"jar")
    return regen.Patched("mod", "https://example.invalid/mod.git", "abc", ("fix.patch",), {}, "build/mod.jar", "mod.jar")


def test_a_patched_jar_is_stale_when_its_patch_or_the_jar_changes(tmp_path, monkeypatch):
    spec = patched_spec(tmp_path, monkeypatch)
    stamps = {"mod": regen.stamp_of(spec)}
    assert regen.patched_staleness(spec, stamps) is None
    assert "no record" in regen.patched_staleness(spec, {})
    (tmp_path / "fix.patch").write_text("patch v2")
    assert "inputs changed" in regen.patched_staleness(spec, stamps)
    stamps = {"mod": regen.stamp_of(spec)}
    (tmp_path / "mod.jar").write_bytes(b"swapped by hand")
    assert "not the jar" in regen.patched_staleness(spec, stamps)


def test_the_committed_patched_jars_are_the_ones_their_patches_built():
    stamps = json.loads(regen.PATCHED_STAMP.read_text())
    for spec in regen.PATCHED:
        assert regen.patched_staleness(spec, stamps) is None, spec.name


def test_check_reports_a_stale_patched_jar_without_building_it(tmp_path, monkeypatch):
    spec = patched_spec(tmp_path, monkeypatch)
    monkeypatch.setattr(regen, "PATCHED", (spec,))
    monkeypatch.setattr(regen, "PATCHED_STAMP", tmp_path / "stamps.json")
    monkeypatch.setattr(regen, "build_patched", lambda spec, ctx: pytest.fail("--check must not build"))
    ctx = regen.Context(check=True, java_home=None)
    regen.patched(ctx)
    assert ctx.stale and "no record" in ctx.stale[0]


def test_steps_are_named_and_unknown_ones_refused():
    assert regen.step_list("worldgen, quests") == {"worldgen", "quests"}
    with pytest.raises(argparse.ArgumentTypeError, match="unknown"):
        regen.step_list("worldgen,bogus")
    assert regen.STEP_NAMES.index("worldgen") < regen.STEP_NAMES.index("tweaks"), "worldgen writes into the mod's resources"
    assert regen.STEP_NAMES.index("quests") < regen.STEP_NAMES.index("tweaks")
    assert regen.STEP_NAMES[-1] == "packwiz"


def make_checkouts(tmp_path: Path) -> tuple[Path, Path]:
    main, worktree = tmp_path / "main", tmp_path / "wt"
    for link in bootstrap_worktree.LINKS:
        (main / link.path).mkdir(parents=True)
    worktree.mkdir()
    return main, worktree


def test_bootstrap_links_the_main_checkouts_installs_and_a_second_run_changes_nothing(tmp_path, capsys):
    main, worktree = make_checkouts(tmp_path)
    assert bootstrap_worktree.bootstrap(worktree, main, check=True) == 1
    assert bootstrap_worktree.bootstrap(worktree, main, check=False) == 0
    for link in bootstrap_worktree.LINKS:
        assert (worktree / link.path).resolve() == (main / link.path).resolve()
    capsys.readouterr()
    assert bootstrap_worktree.bootstrap(worktree, main, check=False) == 0
    assert "linked now" not in capsys.readouterr().out


def test_bootstrap_never_replaces_a_real_directory(tmp_path):
    main, worktree = make_checkouts(tmp_path)
    (worktree / "run" / "server").mkdir(parents=True)
    (worktree / "run" / "server" / "keep").write_text("mine")
    assert bootstrap_worktree.bootstrap(worktree, main, check=False) == 0
    assert not (worktree / "run" / "server").is_symlink() and (worktree / "run" / "server" / "keep").is_file()
