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

from vmg.app import VimageApp
_startup_mark("vmg_imported")

VimageApp()
