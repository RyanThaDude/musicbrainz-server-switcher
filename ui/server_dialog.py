# MusicBrainz Server Switcher Plugin for Picard v3
# Dialog for adding and editing server presets

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

try:
    from ..server_manager import ServerManager
except (ImportError, ValueError):
    from server_manager import ServerManager


class ServerDialog(QDialog):
    """Dialog for creating or editing a MusicBrainz server preset."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        preset: Optional[dict] = None,
    ):
        super().__init__(parent)
        self.preset = preset or {}
        self.is_edit = bool(preset)

        title = "Edit Server Preset" if self.is_edit else "Add Server Preset"
        self.setWindowTitle(title)
        self.setMinimumWidth(440)

        self._setup_ui()
        self._load_data()

    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)

        form_layout = QFormLayout()
        form_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        # Name
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Local Docker Mirror, Official MB")
        form_layout.addRow("Display Name:", self.name_edit)

        # Host
        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("e.g. localhost, musicbrainz.org, 192.168.1.100")
        form_layout.addRow("Server Host / IP:", self.host_edit)

        # Port
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(443)
        form_layout.addRow("Port:", self.port_spin)

        # Disable Rate Limit
        self.rate_limit_cb = QCheckBox("Disable Rate Limiting (Fast Mode)")
        self.rate_limit_cb.setToolTip(
            "Check this for local mirrors to remove the default 1 request/sec delay.\n"
            "Keep unchecked for official MusicBrainz servers."
        )
        form_layout.addRow("", self.rate_limit_cb)

        # Submission Checkbox
        self.submission_cb = QCheckBox("Use for Submissions")
        self.submission_cb.setToolTip(
            "Send release/tag submissions to this server.\n"
            "Uncheck if this is a read-only mirror (submissions will go to musicbrainz.org)."
        )
        form_layout.addRow("", self.submission_cb)

        main_layout.addLayout(form_layout)

        # Test Connection Section
        test_layout = QHBoxLayout()
        self.test_btn = QPushButton("Test Connection")
        self.test_btn.clicked.connect(self._on_test_connection)
        self.test_status_label = QLabel("")
        self.test_status_label.setWordWrap(True)
        test_layout.addWidget(self.test_btn)
        test_layout.addWidget(self.test_status_label, 1)
        main_layout.addLayout(test_layout)

        main_layout.addSpacing(10)

        # Buttons
        self.button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.button_box.accepted.connect(self._validate_and_accept)
        self.button_box.rejected.connect(self.reject)
        main_layout.addWidget(self.button_box)

    def _load_data(self) -> None:
        if not self.is_edit:
            return

        self.name_edit.setText(self.preset.get("name", ""))
        self.host_edit.setText(self.preset.get("host", ""))
        self.port_spin.setValue(int(self.preset.get("port", 443)))
        self.rate_limit_cb.setChecked(bool(self.preset.get("disable_rate_limit", False)))
        self.submission_cb.setChecked(bool(self.preset.get("use_for_submission", False)))

        if self.preset.get("builtin"):
            # Don't allow changing host/port on built-ins to avoid breaking them
            self.host_edit.setEnabled(False)
            self.port_spin.setEnabled(False)

    def _on_test_connection(self) -> None:
        host = self.host_edit.text().strip()
        port = self.port_spin.value()
        if not host:
            self.test_status_label.setStyleSheet("color: red;")
            self.test_status_label.setText("Please enter a host to test.")
            return

        self.test_btn.setEnabled(False)
        self.test_status_label.setStyleSheet("color: gray;")
        self.test_status_label.setText("Connecting...")

        success, message = ServerManager.test_connection(host, port)
        self.test_btn.setEnabled(True)

        if success:
            self.test_status_label.setStyleSheet("color: green; font-weight: bold;")
            self.test_status_label.setText("✓ Connected successfully!")
        else:
            self.test_status_label.setStyleSheet("color: red;")
            self.test_status_label.setText(f"✗ {message}")

    def _validate_and_accept(self) -> None:
        name = self.name_edit.text().strip()
        host = self.host_edit.text().strip()

        if not name:
            QMessageBox.warning(self, "Validation Error", "Please provide a display name.")
            self.name_edit.setFocus()
            return

        if not host:
            QMessageBox.warning(self, "Validation Error", "Please provide a valid hostname or IP address.")
            self.host_edit.setFocus()
            return

        self.accept()

    def get_data(self) -> dict:
        """Returns the configured preset dictionary."""
        return {
            "name": self.name_edit.text().strip(),
            "host": self.host_edit.text().strip(),
            "port": self.port_spin.value(),
            "disable_rate_limit": self.rate_limit_cb.isChecked(),
            "use_for_submission": self.submission_cb.isChecked(),
        }
