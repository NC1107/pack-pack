"""The scenarios, run for real against headless servers.

Skipped unless PACKPACK_E2E=1, because each boots a server (3 GB, about 20 seconds). CI's e2e workflow sets it and
runs `python tools/e2e_run.py suite` as well; this file is how a developer runs one scenario from pytest:

    PACKPACK_E2E=1 PACK_JAVA=/path/to/java21 python3 -m pytest -q tests/e2e/test_scenarios_live.py -k launch_hover
"""

import os

import pytest

from e2e import runner, scenarios
from e2e.scenarios.context import Options

pytestmark = [pytest.mark.e2e_server,
              pytest.mark.skipif(os.environ.get("PACKPACK_E2E") != "1", reason="set PACKPACK_E2E=1 to boot servers")]

NAMES = sorted(scenarios.load())


@pytest.mark.parametrize("name", NAMES)
def test_scenario(name):
    verdict = runner.run_scenario(name, Options(java=os.environ.get("PACK_JAVA")))
    assert verdict in ("PASS", "SKIP"), f"{name} was {verdict}; its artifacts say why"
