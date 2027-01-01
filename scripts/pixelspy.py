"""
file pixelspy.py

Launches the PixelSpy application.
This Python script is the primary entry point for pyinstaller-based packages.

Thin entry: import only the profiler and vmg.app (PySide6-level).
Heavy imports (main window, PIL, format plugins, OpenGL hacks)
happen in vmg.app.run_main_window, after the splash screen is up.
"""

from vmg.startup_profile import enable_from_command_line, mark as _startup_mark
enable_from_command_line()
_startup_mark("python_entry")

# Start image file IO at the earliest possible moment, in a
# background thread, so it overlaps imports and window construction.
import sys as _sys
from vmg.prefetch import start_prefetch as _start_prefetch
from vmg.native_splash import start_splash as _start_splash
_start_splash()
_image_args = [a for a in _sys.argv[1:] if not a.startswith("-")]
if _image_args:
    _start_prefetch(_image_args[0])

from vmg.app import VimageApp
_startup_mark("vmg_imported")

VimageApp()
