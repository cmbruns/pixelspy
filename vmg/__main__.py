from vmg.startup_profile import mark as _startup_mark
_startup_mark("python_entry")
from vmg import VimageApp
_startup_mark("vmg_imported")

VimageApp()
