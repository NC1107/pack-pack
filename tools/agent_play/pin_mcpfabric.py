#!/usr/bin/env python3
"""Fetch the vetted MCPFabric jar into run/agent_play/vendor and check its sha256 and its shape.

Usage: python3 tools/agent_play/pin_mcpfabric.py [--dest DIR]

The jar is never added to the repo or to pack/. It is downloaded into a temporary name, hashed, and only then moved to
its final name, so a vendor directory never holds a jar that was not checked.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_play import bridge  # noqa: E402
from agent_play.cli_args import within  # noqa: E402
from agent_play.procs import RUN_DIR  # noqa: E402

VENDOR = RUN_DIR / "vendor"
ALLOWED_PREFIXES = ("dev/mcpfabric/", "assets/mcpfabric/", "META-INF/")


def download(url: str, target: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "pack-pack-agent-play"})
    with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as handle:
        while block := response.read(1 << 20):
            handle.write(block)


def vet(jar: Path) -> list[str]:
    """Problems with the jar's contents: nested jars, mixins, jar-in-jar, or classes outside the mod's own package."""
    problems = []
    with zipfile.ZipFile(jar) as archive:
        for name in archive.namelist():
            lower = name.lower()
            if lower.endswith(".jar") or "jarjar" in lower:
                problems.append(f"nested jar: {name}")
            if "mixin" in lower:
                problems.append(f"mixin: {name}")
            if lower.endswith((".so", ".dll", ".dylib")):
                problems.append(f"native library: {name}")
            if not name.startswith(ALLOWED_PREFIXES) and not name.endswith("/"):
                problems.append(f"outside the mod's own paths: {name}")
        manifest = archive.read("META-INF/MANIFEST.MF").decode("utf-8", "replace") if "META-INF/MANIFEST.MF" in archive.namelist() else ""
        for attribute in ("Agent-Class", "Premain-Class", "Launcher-Agent", "Class-Path", "Add-Opens"):
            if attribute in manifest:
                problems.append(f"manifest attribute {attribute}")
    return problems


def pin(dest: Path = VENDOR, url: str = bridge.JAR_URL, root: Path = RUN_DIR) -> Path:
    dest = within(dest, root)
    dest.mkdir(parents=True, exist_ok=True)
    final = dest / bridge.JAR_NAME
    if final.is_file() and bridge.sha256_of(final) == bridge.JAR_SHA256:
        return final
    partial = dest / (bridge.JAR_NAME + ".part")
    download(url, partial)
    found = bridge.sha256_of(partial)
    if found != bridge.JAR_SHA256:
        partial.unlink()
        raise SystemExit(f"sha256 of the download is {found}, not the vetted {bridge.JAR_SHA256}; nothing was kept")
    problems = vet(partial)
    if problems:
        partial.unlink()
        raise SystemExit("the jar failed the vetting:\n" + "\n".join(problems))
    partial.replace(final)
    return final


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=lambda value: within(value, RUN_DIR), default=VENDOR)
    args = parser.parse_args()
    jar = pin(args.dest)
    print(f"{jar}\nsha256 {bridge.sha256_of(jar)}\nvetting: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
