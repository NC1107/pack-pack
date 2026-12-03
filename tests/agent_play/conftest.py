import sys

# The harness is Linux only (prctl, /proc, a nested kwin session). These modules are platform neutral and keep their
# tests on every OS; everything else is left uncollected elsewhere.
PLATFORM_NEUTRAL = {"test_agent_ledger.py", "test_agent_fair.py", "test_agent_steer.py", "test_agent_cli_args.py"}

collect_ignore: list[str] = []
if not sys.platform.startswith("linux"):
    from pathlib import Path

    here = Path(__file__).parent
    collect_ignore = sorted(p.name for p in here.glob("*.py") if p.name != "conftest.py" and p.name not in PLATFORM_NEUTRAL)
