# MusicBrainz Server Switcher Plugin for Picard v3
# Main toolbar button and menu actions

from typing import Any, Optional

from PyQt6 import QtCore, QtGui, QtWidgets, sip
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QMenu, QToolButton

from picard.plugin3.api import BaseAction

try:
    from .server_dialog import ServerDialog
except (ImportError, ValueError):
    from ui.server_dialog import ServerDialog


# Picard ships its icons at fixed sizes (":/images/<size>/<name>.png"); there is no
# unsized ":/images/lookup-musicbrainz.png", which is why the button had no icon.
_ICON_SIZES = ("16x16", "22x22", "24x24", "32x32", "48x48")


def _make_button_icon(button: QToolButton) -> QtGui.QIcon:
    icon = QtGui.QIcon.fromTheme("network-server")
    if not icon.isNull():
        return icon
    icon = QtGui.QIcon()
    for size in _ICON_SIZES:
        for suffix in ("", "@2x"):
            path = f":/images/{size}/lookup-musicbrainz{suffix}.png"
            if QtCore.QFile.exists(path):
                icon.addFile(path)
    if icon.isNull():
        icon = button.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DriveNetIcon)
    return icon


class _MainWindowWatcher(QtCore.QObject):
    """Notices when Picard replaces its Action Toolbar.

    Picard rebuilds the Action Toolbar from its configured layout whenever the
    Options dialog is saved (MainWindow.create_action_toolbar): the old toolbar
    is cleared, which deletes widgets added by plugins, and a new QToolBar is
    inserted into the main window. Watch for that new toolbar and re-attach.
    """

    def __init__(self, callback, parent: QtCore.QObject):
        super().__init__(parent)
        self._callback = callback

    def eventFilter(self, obj, event):
        if (
            event.type() == QtCore.QEvent.Type.ChildAdded
            and isinstance(event.child(), QtWidgets.QToolBar)
        ):
            # The new toolbar is still empty here: attach once Picard has filled it.
            QTimer.singleShot(0, self._callback)
        return False


class ToolbarQuickSwitcher:
    """Injects and manages a server switching QToolButton on Picard's main toolbar."""

    def __init__(self, api: Any, server_manager: Any):
        self.api = api
        self.server_manager = server_manager
        self.button: Optional[QToolButton] = None
        self.menu: Optional[QMenu] = None
        self.toolbar_action: Optional[QtGui.QAction] = None
        self._toolbar: Optional[QtWidgets.QToolBar] = None
        self._watcher: Optional[_MainWindowWatcher] = None
        self._signals_connected = False
        self._active = False
        self._retry_count = 0

    def _main_window(self):
        return getattr(self.api.tagger, "window", None)

    def setup(self) -> None:
        """Attaches the switcher button to Picard's toolbar and keeps it there."""
        self._active = True
        window = self._main_window()
        toolbar = getattr(window, "toolbar", None) if window else None

        if not window or not toolbar:
            # Main window / toolbar might still be initializing during early plugin load
            if self._retry_count < 20:
                self._retry_count += 1
                QTimer.singleShot(250, self.setup)
            else:
                self.api.logger.warning("Could not find Picard main toolbar to add Server Switcher button.")
            return

        self._retry_count = 0

        if self._watcher is None:
            self._watcher = _MainWindowWatcher(self._ensure_attached, window)
            window.installEventFilter(self._watcher)

        if not self._signals_connected:
            self.server_manager.servers_changed.connect(self.update_button_label)
            self.server_manager.active_server_changed.connect(self.update_button_label)
            self._signals_connected = True

        self._ensure_attached()

    def _button_alive(self) -> bool:
        return self.button is not None and not sip.isdeleted(self.button)

    def _ensure_attached(self) -> None:
        """Adds the button to the current Action Toolbar unless it is already there."""
        if not self._active:
            return
        window = self._main_window()
        toolbar = getattr(window, "toolbar", None) if window else None
        if toolbar is None or sip.isdeleted(toolbar):
            return
        if toolbar is self._toolbar and self._button_alive():
            return

        self._remove_button()
        self._create_button(toolbar)
        self.api.logger.debug("Server Switcher toolbar button attached.")

    def _create_button(self, toolbar: QtWidgets.QToolBar) -> None:
        self.button = QToolButton(toolbar)
        self.button.setObjectName("mb_server_switcher_button")
        self.button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.button.setToolTip("Switch MusicBrainz Server and Port")
        self.button.setAutoRaise(True)
        self.button.setIcon(_make_button_icon(self.button))
        self.button.setIconSize(toolbar.iconSize())
        toolbar.iconSizeChanged.connect(self.button.setIconSize)

        self.menu = QMenu(self.button)
        self.menu.aboutToShow.connect(lambda: self.rebuild_menu())
        self.button.setMenu(self.menu)

        self.toolbar_action = toolbar.addWidget(self.button)
        self._toolbar = toolbar
        self.update_button_label()

    def _remove_button(self) -> None:
        toolbar = self._toolbar
        if (
            toolbar is not None and not sip.isdeleted(toolbar)
            and self.toolbar_action is not None and not sip.isdeleted(self.toolbar_action)
        ):
            toolbar.removeAction(self.toolbar_action)
        if self._button_alive():
            self.button.deleteLater()
        self.button = None
        self.menu = None
        self.toolbar_action = None
        self._toolbar = None

    def teardown(self) -> None:
        """Removes the button from the toolbar when plugin is disabled."""
        self._active = False
        window = self._main_window()
        if self._watcher is not None:
            if window is not None and not sip.isdeleted(window):
                window.removeEventFilter(self._watcher)
            if not sip.isdeleted(self._watcher):
                self._watcher.deleteLater()
            self._watcher = None

        if self._signals_connected:
            for signal in (self.server_manager.servers_changed, self.server_manager.active_server_changed):
                try:
                    signal.disconnect(self.update_button_label)
                except (TypeError, RuntimeError):
                    pass
            self._signals_connected = False

        self._remove_button()

    def update_button_label(self, *args) -> None:
        """Updates the text on the toolbar button to show active server."""
        if not self._button_alive():
            return

        active = self.server_manager.get_active_server()
        name = active.get("name", "Unknown")

        # Keep toolbar text concise
        if len(name) > 24:
            display_name = name[:22] + "…"
        else:
            display_name = name

        if active.get("disable_rate_limit"):
            self.button.setText(f"MB: {display_name} ⚡")
        else:
            self.button.setText(f"MB: {display_name}")

        tooltip = (
            f"Active MusicBrainz Server: {active.get('name')}\n"
            f"Host: {active.get('host')}:{active.get('port')}\n"
            f"Rate Limit: {'Disabled (Fast)' if active.get('disable_rate_limit') else 'Standard (1s)'}\n\n"
            f"Click to switch servers."
        )
        self.button.setToolTip(tooltip)

    def rebuild_menu(self, menu: Optional[QMenu] = None) -> None:
        """Populates the server switcher dropdown menu (the button's, or the given one)."""
        if menu is None:
            menu = self.menu
        if menu is None or sip.isdeleted(menu):
            return

        menu.clear()

        # Section Header
        header = menu.addAction("MusicBrainz Servers")
        header.setEnabled(False)
        menu.addSeparator()

        active = self.server_manager.get_active_server()
        active_host = active.get("host")
        active_port = active.get("port")
        has_active_match = False

        servers = self.server_manager.get_servers()
        for preset in servers:
            is_active = (preset["host"] == active_host and preset["port"] == active_port)
            if is_active:
                has_active_match = True

            speed_tag = "  ⚡ Fast" if preset.get("disable_rate_limit") else ""
            label = f"{preset['name']}  ({preset['host']}:{preset['port']}){speed_tag}"

            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(is_active)
            action.triggered.connect(self._create_switch_handler(preset))

        # If current server is not in presets list, show it as custom unsaved
        if not has_active_match:
            menu.addSeparator()
            unsaved_label = f"● Custom ({active_host}:{active_port}) [Unsaved]"
            unsaved_act = menu.addAction(unsaved_label)
            unsaved_act.setCheckable(True)
            unsaved_act.setChecked(True)

            save_act = menu.addAction("➕ Save Current Server as Preset...")
            save_act.triggered.connect(self._on_save_current_as_preset)

        menu.addSeparator()

        # Quick Add Server Action
        add_act = menu.addAction("➕ Add New Server...")
        add_act.triggered.connect(self._on_add_new_server)

        # Manage Servers (Opens Picard Options -> Server Switcher)
        manage_act = menu.addAction("⚙ Manage Servers...")
        manage_act.triggered.connect(self._on_open_options)

    def _create_switch_handler(self, preset: dict):
        return lambda checked=False: self.server_manager.switch_to_server(preset)

    def _on_save_current_as_preset(self) -> None:
        window = getattr(self.api.tagger, "window", None)
        active = self.server_manager.get_active_server()
        dialog = ServerDialog(
            parent=window,
            preset={
                "name": "Custom Server",
                "host": active.get("host", "localhost"),
                "port": active.get("port", 443),
                "disable_rate_limit": False,
                "use_for_submission": False,
            }
        )
        if dialog.exec():
            data = dialog.get_data()
            new_preset = self.server_manager.add_server(
                name=data["name"],
                host=data["host"],
                port=data["port"],
                disable_rate_limit=data["disable_rate_limit"],
                use_for_submission=data["use_for_submission"],
            )
            self.server_manager.switch_to_server(new_preset)

    def _on_add_new_server(self) -> None:
        window = getattr(self.api.tagger, "window", None)
        dialog = ServerDialog(parent=window)
        if dialog.exec():
            data = dialog.get_data()
            new_preset = self.server_manager.add_server(
                name=data["name"],
                host=data["host"],
                port=data["port"],
                disable_rate_limit=data["disable_rate_limit"],
                use_for_submission=data["use_for_submission"],
            )
            # Ask if user wants to switch to it right away
            reply = QtWidgets.QMessageBox.question(
                window,
                "Switch Server?",
                f"Preset '{new_preset['name']}' was added.\nWould you like to switch to it now?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.Yes,
            )
            if reply == QtWidgets.QMessageBox.StandardButton.Yes:
                self.server_manager.switch_to_server(new_preset)

    def _on_open_options(self) -> None:
        window = getattr(self.api.tagger, "window", None)
        if window and hasattr(window, "show_options"):
            window.show_options(page="server_switcher")


class SwitchServerToolsMenuAction(BaseAction):
    """Action in Picard's Tools -> Plugin Tools menu to switch server."""

    TITLE = "Switch MusicBrainz Server..."

    def callback(self, objs):
        # Open quick popup menu at current cursor location
        window = getattr(self.api.tagger, "window", None)
        if not window:
            return

        quick_switcher = getattr(self.api, "quick_switcher", None)
        if quick_switcher:
            # Use a fresh popup: works even when the toolbar button is hidden or absent.
            menu = QMenu(window)
            quick_switcher.rebuild_menu(menu)
            menu.exec(QtGui.QCursor.pos())
            menu.deleteLater()
        else:
            window.show_options(page="server_switcher")
