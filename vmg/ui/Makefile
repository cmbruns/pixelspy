# Update UI class as needed using a custom Makefile and build rule,
# because PySide6/PyInstaller/pkg_resources/loadUiType combo is not working.
# This is not pythonic but you gotta do what you gotta do.

# pyside6-uic from the project venv; override with `make UIC=...` if needed.
UIC = "../../.venv/Scripts/pyside6-uic.exe"

all: ui_vimage.py ui_demosaic_dialog.py ui_log.py ui_lens_parameters.py

ui_vimage.py: vimage.ui
	$(UIC) vimage.ui > ui_vimage.py

ui_demosaic_dialog.py: demosaic_dialog.ui
	$(UIC) demosaic_dialog.ui > ui_demosaic_dialog.py

ui_lens_parameters.py: lens_parameters_dialog.ui
	$(UIC) lens_parameters_dialog.ui > ui_lens_parameters.py

ui_log.py: log.ui
	$(UIC) log.ui > ui_log.py
