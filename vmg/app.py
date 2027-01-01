import logging
import os
import platform
import sys

from PySide6 import QtWidgets, QtCore
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap, QSurfaceFormat

from .except_hook import ExceptHook
from vmg.resources import resource_filename
from vmg import startup_profile


logger = logging.getLogger(__name__)


class VimageApplication(QtWidgets.QApplication):
    def event(self, event):
        if event.type() == QEvent.FileOpen:
            file_name = event.file()
            if file_name.endswith("Contents/plugins/python-ce/helpers/pydev/pydevd.py"):
                pass  # Elide strange signal when debugging in PyCharm on Mac
            else:
                self.on_file_open_event.emit(event.file())  # noqa
        return super().event(event)

    on_file_open_event = QtCore.Signal(str)


class VimageApp(object):
    def __init__(self):
        # import vmg.except_hook
        # Top level logger must be created before this point (see vmg.__init__.py)
        # with StdIoRedirector():
        with ExceptHook():
            logger.info("Launching PixelSpy app")
            app = self.init_app()
            splash = self.show_splash(app)
            self.run_main_window(app, splash)

    @staticmethod
    def show_splash(app):
        # Evidence clock: paint something before the heavy imports
        # (main window, PIL, format plugins, OpenGL) are paid for.
        # Pixmap is drawn, not loaded, to keep this path thin.
        pixmap = QPixmap(480, 300)
        pixmap.fill(QColor(32, 36, 42))
        # No text: first QFont use initializes the font database,
        # which measured ~1 s on the CI runner -- the opposite of
        # evidence.  A plain panel now; artwork can come from a
        # pre-rendered image file later if wanted.
        splash = QtWidgets.QSplashScreen(pixmap)
        startup_profile.mark("splash_created")
        splash.show()
        startup_profile.mark("splash_show_called")
        app.processEvents()
        startup_profile.mark("splash_shown")
        return splash

    @staticmethod
    def run_main_window(app, splash=None):
        # Heavy imports live here, after the splash is on screen.
        try:
            from OpenGL.platform import win32  # noqa: F401  (PyInstaller)
        except AttributeError:
            pass
        try:
            from OpenGL.arrays import (  # noqa: F401  (PyInstaller)
                numpymodule, ctypesarrays, strings,
            )
        except AttributeError:
            pass
        startup_profile.mark("opengl_hacks_imported")
        from vmg.ui.main_window import VimageMainWindow
        startup_profile.mark("main_window_imported")
        with VimageMainWindow() as window:
            startup_profile.mark("main_window_constructed")
            image_list = app.arguments()[1:]
            if len(image_list) == 1:
                window.load_main_image(image_list[0])
            else:
                window.set_image_list(app.arguments()[1:], 0)
            window.show()
            startup_profile.mark("window_shown")
            if splash is not None:
                splash.finish(window)
            if not image_list and startup_profile.exit_after_profile():
                # Harness run with no image: window_shown is the last
                # waypoint there is; report once the event loop turns.
                def _report_and_quit():
                    startup_profile.mark("event_loop_idle")
                    startup_profile.report()
                    app.quit()
                QtCore.QTimer.singleShot(0, _report_and_quit)
            icon_file = resource_filename("vmg", "images/vimage2.ico")
            icon = QIcon(icon_file)
            app.setWindowIcon(icon)
            window.setWindowIcon(icon)
            app.on_file_open_event.connect(window.file_open_event)
            sys.exit(app.exec())

    @staticmethod
    def init_app():
        QtWidgets.QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
        f = QSurfaceFormat()
        f.setProfile(QSurfaceFormat.CoreProfile)
        f.setVersion(4, 1)  # Limit to OpenGL 4.1 for macOS compatibility
        QSurfaceFormat.setDefaultFormat(f)
        # Respect dark mode setting on Windows
        if platform.system() == "Windows":
            sys.argv += ['-platform', 'windows:darkmode=2']
        app = VimageApplication(sys.argv)
        startup_profile.mark("qapplication_created")
        app.setStyle("fusion")  # Maybe looks better than default Vista style?
        app.setAttribute(Qt.AA_EnableHighDpiScaling)  # No effect on custom cursor size
        app.setOrganizationName("rotatingpenguin.com")
        app.setApplicationName("vimage")
        app.setApplicationDisplayName("PixelSpy")
        if os.environ.get("PIXELSPY_FRESH_SETTINGS"):
            QtCore.QSettings().clear()
        return app


__all__ = [
    "VimageApp"
]
