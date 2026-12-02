"""MCPFabric is a test-client tool: nothing under pack/ may carry it, and the repo check says so."""

import re
import subprocess
import sys
from pathlib import PurePosixPath
from pathlib import Path

import check_repo

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ROOT / "tools" / "agent_play" / "requirements.txt"


def pack_files():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT, check=True,
                         capture_output=True).stdout.decode()
    return [name for name in out.split("\0") if name.startswith("pack/") and (ROOT / name).is_file()]


def test_no_file_under_pack_is_or_mentions_mcpfabric():
    offenders = []
    for name in pack_files():
        path = ROOT / name
        if "mcpfabric" in name.lower() or (path.stat().st_size < 2_000_000 and b"mcpfabric" in path.read_bytes().lower()):
            offenders.append(name)
    assert offenders == []


def test_the_repo_check_flags_a_jar_a_config_and_a_mention(tmp_path, monkeypatch):
    pack = tmp_path / "pack"
    (pack / "mods").mkdir(parents=True)
    (pack / "config").mkdir()
    (pack / "mods" / "mcpfabric-neoforge-1.1.0+1.21.1.jar").write_bytes(b"jar")
    (pack / "config" / "mcpfabric.config.json").write_text("{}")
    (pack / "config" / "other.json").write_text('{"note": "uses McpFabric"}')
    (pack / "config" / "clean.json").write_text("{}")
    monkeypatch.setattr(check_repo, "REPO", tmp_path)
    files = [PurePosixPath(p.relative_to(tmp_path).as_posix()) for p in pack.rglob("*") if p.is_file()]
    flagged = {p.path for p in check_repo.check_no_test_only_mods(files)}
    assert flagged == {"pack/mods/mcpfabric-neoforge-1.1.0+1.21.1.jar", "pack/config/mcpfabric.config.json", "pack/config/other.json"}


def test_the_repo_check_passes_on_this_repo():
    assert check_repo.check_no_test_only_mods(check_repo.repo_files()) == []


def test_the_agent_play_files_do_not_name_the_rescue_property_that_only_the_harness_may_name():
    offenders = [p.name for p in (ROOT / "tools" / "agent_play").rglob("*.py") if "packpack.agentRescue" in p.read_text("utf-8")]
    assert offenders == []


def test_the_sdk_pin_is_one_version_with_hashes_for_every_requirement():
    text = REQUIREMENTS.read_text("utf-8")
    blocks = re.split(r"\n(?=[A-Za-z0-9_.-]+==)", "\n" + text.strip())
    requirements = [b for b in blocks if "==" in b.split("\n", 1)[0]]
    assert any(b.startswith("mcp==") for b in (r.strip() for r in requirements))
    for block in requirements:
        assert re.search(r"--hash=sha256:[0-9a-f]{64}", block), block.splitlines()[0]
        assert re.match(r"^\s*[A-Za-z0-9_.-]+==[0-9][^\s]*", block)


def test_the_launcher_scripts_run_with_a_clean_interpreter_path():
    for script in ("run_agent.py", "setup.py", "pin_mcpfabric.py"):
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "agent_play" / script), "--help"], capture_output=True, text=True,
                                check=False, timeout=60)
        assert result.returncode == 0, (script, result.stderr[-300:])
