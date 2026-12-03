# MusicBrainz Server Switcher Plugin for Picard v3
# Options page registered under Options -> Plugins -> Server Switcher

import copy
from typing import Optional

from PyQt6 import QtWidgets, QtCore, QtGui
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from picard.plugin3.api import OptionsPage

try:
    from ..const import CONFIG_AUTO_PROMPT, get_config_value
    from .server_dialog import ServerDialog
except (ImportError, ValueError):
    from const import CONFIG_AUTO_PROMPT, get_config_value
    from ui.server_dialog import ServerDialog


class ServerSwitcherOptionsPage(OptionsPage):
    """Configuration page for MusicBrainz Server Switcher."""

    NAME = "server_switcher"
    TITLE = "Server Switcher"
    PARENT = "plugins"

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent=parent)
        self.server_manager = None
        self._servers_cache: list[dict] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        # Header description
        desc_label = QLabel(
            "<b>MusicBrainz Server Switcher</b><br>"
            "Configure multiple MusicBrainz servers and fast local mirrors. "
            "Use the toolbar button or this settings page to switch the active server on the fly."
        )
        desc_label.setWordWrap(True)
        layout.addWidget(desc_label)

        layout.addSpacing(6)

        # Options checkboxes
        self.auto_prompt_cb = QCheckBox("Prompt to save unknown servers entered in General settings as presets")
        layout.addWidget(self.auto_prompt_cb)

        layout.addSpacing(6)

        # Table & Actions Layout
        table_layout = QHBoxLayout()

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([
            "Status", "Preset Name", "Host", "Port", "Rate Limiting"
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(self._on_edit_server)
        self.table.itemSelectionChanged.connect(self._update_button_states)
        table_layout.addWidget(self.table, 1)

        # Action Buttons
        btn_layout = QVBoxLayout()

        self.btn_set_active = QPushButton("Set as Active")
        self.btn_set_active.setToolTip("Switch Picard to this server immediately")
        self.btn_set_active.clicked.connect(self._on_set_active)
        btn_layout.addWidget(self.btn_set_active)

        btn_layout.addSpacing(6)

        self.btn_add = QPushButton("Add...")
        self.btn_add.clicked.connect(self._on_add_server)
        btn_layout.addWidget(self.btn_add)

        self.btn_edit = QPushButton("Edit...")
        self.btn_edit.clicked.connect(self._on_edit_server)
        btn_layout.addWidget(self.btn_edit)

        self.btn_delete = QPushButton("Delete")
        self.btn_delete.clicked.connect(self._on_delete_server)
        btn_layout.addWidget(self.btn_delete)

        btn_layout.addSpacing(6)

        self.btn_up = QPushButton("Move Up")
        self.btn_up.clicked.connect(self._on_move_up)
        btn_layout.addWidget(self.btn_up)

        self.btn_down = QPushButton("Move Down")
        self.btn_down.clicked.connect(self._on_move_down)
        btn_layout.addWidget(self.btn_down)

        btn_layout.addStretch(1)
        table_layout.addLayout(btn_layout)

        layout.addLayout(table_layout)

    def set_server_manager(self, server_manager) -> None:
        self.server_manager = server_manager

    def load(self) -> None:
        """Loads settings from plugin_config into UI."""
        # Retrieve ServerManager from plugin API if not set
        if not self.server_manager and hasattr(self, "api"):
            self.server_manager = getattr(self.api, "server_manager", None)

        if not self.server_manager:
            return

        self.auto_prompt_cb.setChecked(
            bool(get_config_value(self.api.plugin_config, CONFIG_AUTO_PROMPT, True))
        )

        self._servers_cache = copy.deepcopy(self.server_manager.get_servers())
        self._refresh_table()

    def _refresh_table(self) -> None:
        self.table.setRowCount(0)
        if not self.server_manager:
            return

        active_preset = self.server_manager.get_active_server()
        active_host = active_preset.get("host")
        active_port = active_preset.get("port")

        for row, preset in enumerate(self._servers_cache):
            self.table.insertRow(row)

            is_active = (preset["host"] == active_host and preset["port"] == active_port)

            # Column 0: Status
            status_text = "● Active" if is_active else ""
            status_item = QTableWidgetItem(status_text)
            if is_active:
                status_item.setForeground(QtGui.QBrush(QtGui.QColor(0, 160, 0)))
                font = status_item.font()
                font.setBold(True)
                status_item.setFont(font)
            status_item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            status_item.setFlags(status_item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, status_item)

            # Column 1: Name
            name_text = preset["name"]
            if preset.get("builtin"):
                name_text += " (Official)"
            name_item = QTableWidgetItem(name_text)
            name_item.setFlags(name_item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, name_item)

            # Column 2: Host
            host_item = QTableWidgetItem(preset["host"])
            host_item.setFlags(host_item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 2, host_item)

            # Column 3: Port
            port_item = QTableWidgetItem(str(preset["port"]))
            port_item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            port_item.setFlags(port_item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 3, port_item)

            # Column 4: Rate Limiting
            rl_text = "Disabled (Fast)" if preset.get("disable_rate_limit") else "Standard (1s)"
            rl_item = QTableWidgetItem(rl_text)
            rl_item.setFlags(rl_item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 4, rl_item)

        self._update_button_states()

    def _get_selected_preset(self) -> Optional[tuple[int, dict]]:
        selected = self.table.selectedItems()
        if not selected:
            return None
        row = selected[0].row()
        if 0 <= row < len(self._servers_cache):
            return row, self._servers_cache[row]
        return None

    def _update_button_states(self) -> None:
        sel = self._get_selected_preset()
        if not sel:
            self.btn_set_active.setEnabled(False)
            self.btn_edit.setEnabled(False)
            self.btn_delete.setEnabled(False)
            self.btn_up.setEnabled(False)
            self.btn_down.setEnabled(False)
            return

        row, preset = sel
        self.btn_set_active.setEnabled(True)
        self.btn_edit.setEnabled(True)
        # Built-in official presets cannot be deleted
        self.btn_delete.setEnabled(not preset.get("builtin", False))
        self.btn_up.setEnabled(row > 0)
        self.btn_down.setEnabled(row < len(self._servers_cache) - 1)

    def _on_set_active(self) -> None:
        sel = self._get_selected_preset()
        if not sel or not self.server_manager:
            return
        _, preset = sel
        self.server_manager.switch_to_server(preset)
        self._refresh_table()

    def _on_add_server(self) -> None:
        dialog = ServerDialog(self)
        if dialog.exec():
            data = dialog.get_data()
            new_preset = self.server_manager.add_server(
                name=data["name"],
                host=data["host"],
                port=data["port"],
                disable_rate_limit=data["disable_rate_limit"],
                use_for_submission=data["use_for_submission"],
            )
            self._servers_cache.append(new_preset)
            self._refresh_table()

    def _on_edit_server(self) -> None:
        sel = self._get_selected_preset()
        if not sel or not self.server_manager:
            return
        row, preset = sel

        dialog = ServerDialog(self, preset=preset)
        if dialog.exec():
            updated_data = dialog.get_data()
            preset.update(updated_data)
            self.server_manager.update_server(preset["id"], updated_data)
            self._refresh_table()

    def _on_delete_server(self) -> None:
        sel = self._get_selected_preset()
        if not sel or not self.server_manager:
            return
        row, preset = sel

        if preset.get("builtin"):
            QMessageBox.information(self, "Cannot Delete", "Official MusicBrainz servers cannot be deleted.")
            return

        confirm = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to delete preset '{preset['name']}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.server_manager.delete_server(preset["id"])
            del self._servers_cache[row]
            self._refresh_table()

    def _on_move_up(self) -> None:
        sel = self._get_selected_preset()
        if not sel:
            return
        row, _ = sel
        if row > 0:
            self._servers_cache[row], self._servers_cache[row - 1] = (
                self._servers_cache[row - 1],
                self._servers_cache[row],
            )
            self._refresh_table()
            self.table.selectRow(row - 1)

    def _on_move_down(self) -> None:
        sel = self._get_selected_preset()
        if not sel:
            return
        row, _ = sel
        if row < len(self._servers_cache) - 1:
            self._servers_cache[row], self._servers_cache[row + 1] = (
                self._servers_cache[row + 1],
                self._servers_cache[row],
            )
            self._refresh_table()
            self.table.selectRow(row + 1)

    def save(self) -> None:
        """Saves settings to plugin_config."""
        if not self.server_manager:
            return

        self.api.plugin_config[CONFIG_AUTO_PROMPT] = self.auto_prompt_cb.isChecked()
        self.server_manager.save_servers(self._servers_cache)
