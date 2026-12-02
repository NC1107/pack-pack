"""The agent rescue is a test tool: nothing the pack ships may switch it on."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROPERTY = "packpack.agentRescue"
# Where the property may be named: the mod that reads it, the harness that sets it and its tests, and the docs.
ALLOWED = ("tools/tweaks-mod/", "tools/e2e/server.py", "tools/e2e/rescue.py", "tools/e2e/robustness_tier.py", "tests/", "docs/")


def tracked_text_files():
    names = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT, check=True,
                           capture_output=True).stdout.decode().split("\0")
    for name in filter(None, names):
        path = ROOT / name
        if path.is_file():
            try:
                yield name, path.read_text("utf-8")
            except UnicodeDecodeError:
                continue


def test_no_file_the_pack_ships_or_launches_with_names_the_property():
    offenders = [name for name, text in tracked_text_files() if PROPERTY in text and not name.startswith(ALLOWED)]
    assert offenders == []


def test_the_pack_directory_never_names_the_property_or_the_tag():
    shipped = [name for name, text in tracked_text_files()
               if name.startswith("pack/") and (PROPERTY in text or "packpack_agent" in text)]
    assert shipped == []


def test_only_the_harness_server_sets_it():
    import boot_server
    from e2e import server

    assert not any(PROPERTY in flag for flag in boot_server.SERVER_GC_FLAGS)
    assert f"-D{PROPERTY}=true" in server.jvm_args("3G").splitlines()
