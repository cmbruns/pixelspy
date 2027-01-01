"""
Startup waypoint profiler (issues #111 and #120).

Stdlib only, and importable without importing the rest of vmg, so the
entry script can take its first mark before any heavy import happens.

The origin (t0) should come from outside Python: the OS launcher script
that performs the "open image in PixelSpy" launch stamps t0 immediately
before launching and passes it in the environment.  A Python-side t0 is
blind to process creation, the PyInstaller bootloader, interpreter
initialization, DLL loading, and antivirus scanning.

Environment variables:
    PIXELSPY_STARTUP_PROFILE   enable profiling ("1", "true", "yes", "on")
    PIXELSPY_T0_EPOCH_MS       t0 as wall-clock epoch milliseconds,
                               stamped by the launcher script
    PIXELSPY_T0_FILE           file containing t0 epoch milliseconds
                               (PyCharm "before launch" tool; ignored
                               if stale, so a previous run cannot leak in)
    PIXELSPY_PROFILE_OUT       write the waypoint report as JSON here
    PIXELSPY_EXIT_AFTER_PROFILE
                               exit once the final waypoint is reported
                               (CI / harness runs)

Cross-process time needs a shared clock, so marks carry wall-clock epoch
time; monotonic clocks do not cross the process boundary.  When no
external t0 is provided, offsets are relative to the first mark and the
report says so, rather than pretending to cover pre-Python time.

Marks are buffered and replayed in the report, so early waypoints reach
the log window even though it is only constructed inside the main
window, after those waypoints have passed.
"""

import json
import logging
import os
import threading
import time

logger = logging.getLogger(__name__)

_TRUTHY = {"1", "true", "yes", "on"}
# A t0 file older than this is from a previous run, not this launch.
_T0_FILE_MAX_AGE_S = 60.0

_lock = threading.Lock()
_marks = []  # list of (name, epoch_ms), in mark order
_marked_once = set()
_reported = False


_enabled_by_flag = False


def enable_from_command_line(argv=None):
    """
    Consume a --startup-profile flag from argv (mutated in place),
    so a PyCharm run configuration can enable profiling with a
    program argument instead of an environment variable.
    """
    global _enabled_by_flag
    import sys
    if argv is None:
        argv = sys.argv
    if "--startup-profile" in argv:
        argv.remove("--startup-profile")
        _enabled_by_flag = True
    return _enabled_by_flag


def enabled() -> bool:
    if _enabled_by_flag:
        return True
    if os.environ.get("PIXELSPY_STARTUP_PROFILE", "").strip().lower() in _TRUTHY:
        return True
    # A harness that stamps t0 or asks for JSON output wants profiling.
    return bool(os.environ.get("PIXELSPY_T0_EPOCH_MS")
                or os.environ.get("PIXELSPY_PROFILE_OUT"))


def exit_after_profile() -> bool:
    return enabled() and os.environ.get(
        "PIXELSPY_EXIT_AFTER_PROFILE", "").strip().lower() in _TRUTHY


def _external_t0_epoch_ms():
    """t0 stamped by the launcher, or None if not provided / not fresh."""
    raw = os.environ.get("PIXELSPY_T0_EPOCH_MS", "").strip()
    if raw:
        try:
            return float(raw), "launcher environment"
        except ValueError:
            logger.warning("Ignoring unparseable PIXELSPY_T0_EPOCH_MS: %r", raw)
    t0_file = os.environ.get("PIXELSPY_T0_FILE", "").strip()
    if t0_file:
        try:
            age_s = time.time() - os.path.getmtime(t0_file)
            if age_s > _T0_FILE_MAX_AGE_S:
                logger.warning(
                    "Ignoring stale t0 file %s (%.0f s old)", t0_file, age_s)
                return None, None
            with open(t0_file, encoding="utf-8") as fh:
                return float(fh.read().strip()), "t0 file"
        except (OSError, ValueError) as exc:
            logger.warning("Ignoring unreadable t0 file %s: %s", t0_file, exc)
    return None, None


def mark(name: str) -> None:
    """Record a startup waypoint.  Cheap no-op when profiling is off."""
    if not enabled():
        return
    epoch_ms = time.time() * 1000.0
    with _lock:
        _marks.append((name, epoch_ms))


def mark_once(name: str) -> None:
    """Record a waypoint only the first time it is reached."""
    if not enabled():
        return
    with _lock:
        if name in _marked_once:
            return
        _marked_once.add(name)
    mark(name)


def report() -> dict:
    """
    Emit the waypoint report: log lines (reaching the log window) and,
    if PIXELSPY_PROFILE_OUT is set, a JSON file.  Returns the report.
    Safe to call more than once; only the first call emits.
    """
    global _reported
    with _lock:
        if _reported:
            return {}
        _reported = True
        marks = list(_marks)

    t0_ms, t0_source = _external_t0_epoch_ms()
    if t0_ms is None and marks:
        t0_ms, t0_source = marks[0][1], "first Python mark (no external t0)"

    waypoints = []
    previous_ms = t0_ms
    for name, epoch_ms in marks:
        waypoints.append({
            "name": name,
            "epoch_ms": epoch_ms,
            "offset_ms": None if t0_ms is None else epoch_ms - t0_ms,
            "delta_ms": None if previous_ms is None else epoch_ms - previous_ms,
        })
        previous_ms = epoch_ms

    result = {
        "t0_epoch_ms": t0_ms,
        "t0_source": t0_source,
        "waypoints": waypoints,
    }

    logger.info("Startup profile (t0: %s)", t0_source)
    for waypoint in waypoints:
        logger.info(
            "  %10.1f ms  (+%8.1f ms)  %s",
            waypoint["offset_ms"], waypoint["delta_ms"], waypoint["name"])

    import sys as _sys
    _heavy = [m for m in ("tifffile", "imagecodecs", "pillow_heif",
                          "pillow_minecraft_map", "exiftool", "OpenGL",
                          "PIL", "numpy", "PySide6")
              if m in _sys.modules]
    result["heavy_modules_loaded"] = _heavy
    logger.info("Heavy modules loaded by report time: %s",
                ", ".join(_heavy) or "none")

    out_path = os.environ.get("PIXELSPY_PROFILE_OUT", "").strip()
    if out_path:
        try:
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, indent=2)
                fh.write("\n")
            logger.info("Startup profile written to %s", out_path)
        except OSError as exc:
            logger.error("Could not write startup profile to %s: %s",
                         out_path, exc)
    return result


def reset_for_tests() -> None:
    global _reported, _enabled_by_flag
    _enabled_by_flag = False
    with _lock:
        _marks.clear()
        _marked_once.clear()
        _reported = False
