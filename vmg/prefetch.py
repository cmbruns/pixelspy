"""Earliest-possible image file IO.

The entry script starts a background thread reading the image file
into memory before importing anything heavy, so disk latency overlaps
imports, splash, and window construction.  The loader later consumes
the bytes instead of opening the file itself.

Stdlib only: this module must stay importable on the thin path.
"""
import io
import logging
import os
import threading

from vmg import startup_profile

logger = logging.getLogger(__name__)

# Do not slurp enormous files into RAM on spec; the normal load path
# handles those.  256 MiB covers ordinary photos many times over.
_MAX_PREFETCH_BYTES = 256 * 1024 * 1024

_lock = threading.Lock()
_thread = None
_path = None
_data = None
_error = None


def start_prefetch(path):
    """Begin reading `path` in a daemon thread.  No-op if unsuitable."""
    global _thread, _path
    if not path:
        return
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    if size > _MAX_PREFETCH_BYTES:
        logger.info(f"prefetch skipped, {size} bytes: {path}")
        return
    with _lock:
        if _thread is not None:
            return
        _path = os.path.abspath(path)
        _thread = threading.Thread(
            target=_read, args=(_path,), name="image-prefetch", daemon=True)
        startup_profile.mark("image_prefetch_started")
        _thread.start()


def _read(path):
    global _data, _error
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        with _lock:
            _data = data
        startup_profile.mark("image_prefetch_finished")
    except OSError as exc:
        with _lock:
            _error = exc
        logger.warning(f"prefetch failed for {path}: {exc}")


def take_prefetched(path):
    """Return a BytesIO of prefetched bytes for `path`, or None.

    Waits for the read to finish if it is still in flight -- by the
    time the loader asks, imports have usually given it ample time.
    """
    with _lock:
        thread, prefetched_path = _thread, _path
    if thread is None or prefetched_path != os.path.abspath(path):
        return None
    thread.join()
    with _lock:
        data = _data
    if data is None:
        return None
    startup_profile.mark("image_prefetch_used")
    return io.BytesIO(data)
