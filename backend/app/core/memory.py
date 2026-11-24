"""
Keep the API inside a small memory limit (Render's free instance has 512 MB).

Parsing a resume or running an analysis builds large temporary objects. Python frees them, but glibc keeps the
freed pages, so the process grows after every heavy request until the host kills it. `release()` runs a garbage
collection and asks glibc to hand free pages back to the OS. It is a no-op on Windows/macOS.
"""
from __future__ import annotations

import ctypes
import gc
import logging
import sys

log = logging.getLogger("app.memory")

_libc = None
if sys.platform.startswith("linux"):
    try:
        _libc = ctypes.CDLL("libc.so.6")
    except OSError:  # musl or another libc without malloc_trim
        _libc = None

# Requests that parse documents, run models or call the LLM; GETs and small writes are left alone.
HEAVY_PREFIXES = ("/api/resumes", "/api/analysis", "/api/jobs", "/api/optimizer", "/api/pro")


def is_heavy(method: str, path: str) -> bool:
    return method in ("POST", "PUT", "PATCH") and path.startswith(HEAVY_PREFIXES)


def release() -> None:
    gc.collect()
    if _libc is not None:
        try:
            _libc.malloc_trim(0)
        except Exception:  # pragma: no cover - best effort only
            log.debug("malloc_trim failed", exc_info=True)
