"""
file pixelspy.py

Launches the PixelSpy application.
This Python script is the primary entry point for pyinstaller-based packages.
"""

# First startup waypoint, before any heavy import.  The measurement
# origin (t0) itself comes from the OS launcher script, not from here;
# see vmg/startup_profile.py.
from vmg.startup_profile import mark as _startup_mark
_startup_mark("python_entry")


# Hack to make it work with pyinstaller
try:
    from OpenGL.platform import win32  # required
except AttributeError:
    pass

try:
    from OpenGL.arrays import (
        numpymodule,  # required
        ctypesarrays,  # required
        strings,  # required
    )
except AttributeError:
    pass

_startup_mark("opengl_hacks_imported")
from vmg import VimageApp
_startup_mark("vmg_imported")

VimageApp()
