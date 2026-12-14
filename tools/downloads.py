"""Pinned downloads shared by the tools, cached in .cache/ and verified by sha256."""

from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CACHE = REPO / ".cache"
USER_AGENT = "pack-pack-tools"

# Pinned rather than "latest" so a run means the same thing on every machine.
PACKWIZ_INSTALLER_URL = "https://github.com/packwiz/packwiz-installer/releases/download/v0.5.14/packwiz-installer.jar"
PACKWIZ_INSTALLER_SHA256 = "c9f646908d340d84773948a9a7d98bc1dae250d35e1016dc6e2b8459760b5598"
PACKWIZ_BOOTSTRAP_URL = "https://github.com/packwiz/packwiz-installer-bootstrap/releases/download/v0.0.3/packwiz-installer-bootstrap.jar"
PACKWIZ_BOOTSTRAP_SHA256 = "a8fbb24dc604278e97f4688e82d3d91a318b98efc08d5dbfcbcbcab6443d116c"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def cached_download(url: str, digest: str, hash_format: str = "sha256", name: str | None = None) -> Path:
    target = CACHE / digest[:16] / (name or url.rsplit("/", 1)[-1])
    if target.is_file() and hashlib.new(hash_format, target.read_bytes()).hexdigest() == digest:
        return target
    print(f"downloading {url}", flush=True)
    data = fetch(url)
    actual = hashlib.new(hash_format, data).hexdigest()
    if actual != digest:
        raise SystemExit(f"checksum mismatch for {url}: expected {hash_format} {digest}, got {actual}")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + f".{os.getpid()}.partial")
    partial.write_bytes(data)
    os.replace(partial, target)
    return target


CURSEFORGE_CDN = "https://edge.forgecdn.net/files/{head}/{tail}/{filename}"


def mod_url(meta: dict) -> str | None:
    """Where a packwiz mod's jar can be downloaded without an API key: its url, or for a metadata:curseforge mod the
    CurseForge CDN path its file id gives (the same bytes packwiz-installer fetches, checked against the hash anyway)."""
    table = meta.get("download", {})
    if "url" in table:
        return table["url"]
    file_id = meta.get("update", {}).get("curseforge", {}).get("file-id")
    if table.get("mode") != "metadata:curseforge" or file_id is None:
        return None
    return CURSEFORGE_CDN.format(head=file_id // 1000, tail=file_id % 1000, filename=meta["filename"])


def pack_mod(meta: dict) -> Path:
    """A mod the pack lists, from its parsed packwiz .pw.toml, downloaded once into the cache."""
    table = meta["download"]
    return cached_download(mod_url(meta), table["hash"], table["hash-format"], meta["filename"])


def packwiz_installer() -> Path:
    return cached_download(PACKWIZ_INSTALLER_URL, PACKWIZ_INSTALLER_SHA256)


def packwiz_bootstrap() -> Path:
    return cached_download(PACKWIZ_BOOTSTRAP_URL, PACKWIZ_BOOTSTRAP_SHA256)
