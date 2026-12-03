"""Validation for the few values that reach a subprocess or a filesystem path from a command line or a file.

Each check returns the cleaned value or raises ValueError, so argparse reports it as a usage error.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

JAVA_NAME = re.compile(r"java(\.exe)?")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]-]{0,63}")
PID = re.compile(r"[1-9][0-9]{0,9}")


def java_path(value: str) -> str:
    """The shape of a java path, for an argument that may name a machine other than this one (a dry run, CI): an
    absolute path whose last part is java, so nothing can parse as an option or name another program."""
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(f"the java path must be absolute: {value!r}")
    if not JAVA_NAME.fullmatch(path.name):
        raise ValueError(f"not a java executable: {value!r}")
    return str(path)


def java_executable(value: str) -> str:
    """java_path, and the file exists here and can run: the check made right before a process is started."""
    path = Path(java_path(value))
    resolved = path.resolve()
    if not JAVA_NAME.fullmatch(resolved.name):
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


def model_name(value: str) -> str:
    """A model alias or id: letters, digits and a few separators, never something that starts like an option."""
    if not MODEL.fullmatch(value):
        raise ValueError(f"not a model name: {value!r}")
    return value


def one_of(value: str, allowed: tuple[str, ...]) -> str:
    """The allowed constant that equals the value, so what reaches a command line is one of ours."""
    for candidate in allowed:
        if candidate == value:
            return candidate
    raise ValueError(f"{value!r} is not one of {', '.join(allowed)}")
