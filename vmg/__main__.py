from vmg.startup_profile import enable_from_command_line, mark as _startup_mark
enable_from_command_line()
_startup_mark("python_entry")
from vmg import VimageApp
_startup_mark("vmg_imported")

VimageApp()
