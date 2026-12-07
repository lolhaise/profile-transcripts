"""A file written whole or not at all, readable by its owner alone; lifted from Yerk AI's config.write_private."""
from __future__ import annotations

import contextlib
import os
from pathlib import Path

_COUNT = 0


def write_private(path: Path, text: str | bytes, mode: int = 0o600) -> Path:
    """Write `text` (or bytes) to `path` through a private temp file of this writer's own, then rename."""
    global _COUNT
    _COUNT += 1
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{_COUNT}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode)
    try:
        with os.fdopen(fd, "wb" if isinstance(text, bytes) else "w") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return path
