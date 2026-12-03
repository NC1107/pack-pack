"""Validation for the few values that reach a subprocess or a filesystem path from a command line or a file.

Each check returns the cleaned value or raises ValueError, so argparse reports it as a usage error.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

JAVA_NAME = re.compile(r"java(\.exe)?")
PID = re.compile(r"[1-9][0-9]{0,9}")


def java_executable(value: str) -> str:
    """An absolute path to an existing executable file named java: nothing that can parse as an option or run a shell."""
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(f"the java path must be absolute: {value!r}")
    resolved = path.resolve()
    if not JAVA_NAME.fullmatch(resolved.name) and not JAVA_NAME.fullmatch(path.name):
        raise ValueError(f"not a java executable: {value!r}")
    if not (resolved.is_file() and os.access(resolved, os.X_OK)):
        raise ValueError(f"no executable file at {value!r}")
    return str(path)


def within(value: str | Path, root: Path) -> Path:
    """The resolved path, which must be the root or live under it, so a `..` or a link cannot leave it."""
    resolved = Path(value).resolve()
    base = root.resolve()
    if resolved != base and base not in resolved.parents:
        raise ValueError(f"{value!s} is outside {base}")
    return resolved


def pid_number(value: object) -> int:
    """A process id, read strictly as a positive decimal integer so it cannot carry a path."""
    text = str(value)
    if isinstance(value, bool) or not PID.fullmatch(text):
        raise ValueError(f"not a process id: {value!r}")
    return int(text)
