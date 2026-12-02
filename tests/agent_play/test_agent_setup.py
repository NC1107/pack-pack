import re
import sys
from pathlib import Path

import pytest

from agent_play import setup

REQUIREMENTS = Path(setup.REQUIREMENTS)


def pinned() -> dict[str, str]:
    return dict(re.findall(r"^([A-Za-z0-9_.\-]+)==(\S+) \\$", REQUIREMENTS.read_text("utf-8"), re.MULTILINE))


def test_the_venv_needs_nothing_from_the_system_so_numpy_and_pillow_are_pinned_with_the_sdk():
    assert {"mcp", "numpy", "pillow"} <= set(pinned())


def test_every_requirement_is_pinned_with_hashes_and_none_leaks_a_local_path():
    text = REQUIREMENTS.read_text("utf-8")
    blocks = re.split(r"\n(?=[A-Za-z0-9_.\-]+==)", text[text.index("\nannotated-types"):].lstrip("\n"))
    assert blocks and all(re.search(r"--hash=sha256:[0-9a-f]{64}", block) for block in blocks)
    assert "/tmp" not in text and "scratchpad" not in text and "-r " not in text


def test_a_venv_that_sees_the_system_packages_is_recognised_and_rebuilt(tmp_path):
    (tmp_path / "pyvenv.cfg").write_text("home = /usr/bin\ninclude-system-site-packages = true\n")
    assert setup.sees_system_packages(tmp_path)
    (tmp_path / "pyvenv.cfg").write_text("home = /usr/bin\ninclude-system-site-packages = false\n")
    assert not setup.sees_system_packages(tmp_path)


@pytest.mark.skipif(sys.version_info < setup.FLOOR, reason="needs the floor Python")
def test_the_venv_is_created_without_system_site_packages(tmp_path):
    python = setup.create_venv(tmp_path)
    assert python.is_file() and not setup.sees_system_packages(tmp_path / "venv")
