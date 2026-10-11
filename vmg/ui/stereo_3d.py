from functools import partial
import logging
from typing import Iterator

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QActionGroup, QAction, QIcon
from PySide6.QtWidgets import QMenu

from vmg.interfaces import StereoDisplayMode
from vmg.resources import resource_filename

logger = logging.getLogger(__name__)


_modes = {
    StereoDisplayMode.MONO: {"object_name": "actionMono"},
    StereoDisplayMode.LEFT_EYE: {"object_name": "actionLeft_Eye"},
    StereoDisplayMode.RIGHT_EYE: {"object_name": "actionRight_Eye", "enabled": False},
    StereoDisplayMode.ANAGLYPH_RED_CYAN: {
        "object_name": "actionRed_Cyan",
        "enabled": True,
        "icon_name": "red_cyan2.png"
    },
    StereoDisplayMode.ANAGLYPH_CYAN_RED: {"object_name": "actionCyan_Red", "enabled": False},
}


class Stereo3DMenuDispatcher(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode_group = QActionGroup(self)

    def _iter_actions(self, menu: QMenu) -> Iterator[QAction]:
        for action in menu.actions():
            if isinstance(action, QAction):
                assert isinstance(action, QAction)
                yield action
            sub_menu = action.menu()
            if isinstance(sub_menu, QMenu):
                yield from self._iter_actions(sub_menu)

    def _find_action(self, menu: QMenu, object_name: str) -> QAction:
        for action in self._iter_actions(menu):
            if action.objectName() == object_name:
                return action
        return None

    def _on_display_mode_toggled(self, mode: StereoDisplayMode, checked: bool):
        if checked:
            self.display_mode_changed.emit(mode)

    def populate_menu(self, stereo_3d_menu: QMenu):
        menuDisplay_mode = stereo_3d_menu.findChild(QMenu, "menuDisplay_Mode")
        assert isinstance(menuDisplay_mode, QMenu)
        actionMono = self._find_action(menuDisplay_mode, "actionMono")
        assert isinstance(actionMono, QAction)
        # Store all existing actions
        # 1) Make sure every existing action is used
        action_dict = {action.objectName(): action for action in self._iter_actions(menuDisplay_mode)}
        used_action_names = set()
        # 2) Make sure every mode is handled
        action_name: str
        enable: bool
        icon_name: str | None
        for mode in StereoDisplayMode:  # Try all possible modes
            try:
                mode_dict = _modes[mode]
                action_name = mode_dict.get("object_name")
                enable = mode_dict.get("enabled", True)
                icon_name = mode_dict.get("icon_name", None)
            except KeyError:
                logger.error(f"Unhandled Stereo Mode {mode.name}")
                continue
            action = action_dict[action_name]
            assert isinstance(action, QAction)
            self.mode_group.addAction(action)
            used_action_names.add(action.objectName())
            action.setCheckable(True)
            action.setEnabled(enable)
            if icon_name:
                action.setIcon(QIcon(resource_filename("vmg.images", icon_name)))
            action.toggled.connect(partial(self._on_display_mode_toggled, mode))
        # 2) Make sure every menu action is handled
        for action_name in action_dict:
            if action_name not in used_action_names:
                logger.error(f"Unregistered action `{action_name}`")
        #
        assert isinstance(actionMono, QAction)
        actionMono.setChecked(True)

    display_mode_changed = Signal(StereoDisplayMode)
