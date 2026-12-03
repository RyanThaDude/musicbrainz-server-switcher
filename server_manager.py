# MusicBrainz Server Switcher Plugin for Picard v3
# Server management and switching logic

import copy
import socket
import uuid
from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

try:
    from .const import CONFIG_AUTO_PROMPT, CONFIG_SERVERS, DEFAULT_SERVERS, get_config_value
except (ImportError, ValueError):
    from const import CONFIG_AUTO_PROMPT, CONFIG_SERVERS, DEFAULT_SERVERS, get_config_value


class ServerManager(QObject):
    """Manages saved server presets and switching active server in Picard."""

    servers_changed = pyqtSignal()
    active_server_changed = pyqtSignal(dict)

    def __init__(self, api: Any):
        super().__init__()
        self.api = api
        self._is_internal_switch = False
        self._dismissed_prompts: set[tuple[str, int]] = set()

        # Register plugin options
        self.api.plugin_config.register_option(CONFIG_SERVERS, DEFAULT_SERVERS)
        self.api.plugin_config.register_option(CONFIG_AUTO_PROMPT, True)

        # Connect to global config changes to catch external server adjustments
        self.api.global_config.setting.setting_changed.connect(
            self._on_global_setting_changed
        )

        # Apply initial rate limiting for the currently configured server if needed
        self._apply_initial_server_settings()

    def _apply_initial_server_settings(self) -> None:
        """Applies rate limiting for the currently active server on startup."""
        active = self.get_active_server()
        if active and active.get("disable_rate_limit"):
            self._apply_rate_limiting(active["host"], active["port"], True)

    def get_servers(self) -> list[dict]:
        """Returns a list of all saved server presets."""
        raw_servers = get_config_value(self.api.plugin_config, CONFIG_SERVERS, None)
        if not raw_servers:
            servers = copy.deepcopy(DEFAULT_SERVERS)
            self.save_servers(servers)
            return servers

        # Ensure all required keys exist in each preset
        servers = []
        for s in raw_servers:
            item = {
                "id": s.get("id", str(uuid.uuid4())[:8]),
                "name": s.get("name", "Custom Server"),
                "host": s.get("host", "localhost").strip(),
                "port": int(s.get("port", 443)),
                "disable_rate_limit": bool(s.get("disable_rate_limit", False)),
                "use_for_submission": bool(s.get("use_for_submission", False)),
                "builtin": bool(s.get("builtin", False)),
            }
            servers.append(item)
        return servers

    def save_servers(self, servers: list[dict]) -> None:
        """Persists the server list into plugin configuration."""
        self.api.plugin_config[CONFIG_SERVERS] = servers
        self.servers_changed.emit()

    def add_server(
        self,
        name: str,
        host: str,
        port: int,
        disable_rate_limit: bool = False,
        use_for_submission: bool = False,
    ) -> dict:
        """Adds a new server preset."""
        servers = self.get_servers()
        new_preset = {
            "id": str(uuid.uuid4())[:8],
            "name": name.strip(),
            "host": host.strip(),
            "port": int(port),
            "disable_rate_limit": bool(disable_rate_limit),
            "use_for_submission": bool(use_for_submission),
            "builtin": False,
        }
        servers.append(new_preset)
        self.save_servers(servers)
        self.api.logger.info(f"Added new server preset: {name} ({host}:{port})")
        return new_preset

    def update_server(self, server_id: str, updated_data: dict) -> bool:
        """Updates an existing server preset."""
        servers = self.get_servers()
        for i, s in enumerate(servers):
            if s.get("id") == server_id:
                servers[i].update(updated_data)
                # Keep ID consistent
                servers[i]["id"] = server_id
                self.save_servers(servers)
                self.api.logger.info(f"Updated server preset: {servers[i]['name']}")
                return True
        return False

    def delete_server(self, server_id: str) -> bool:
        """Deletes a custom server preset (built-ins cannot be deleted)."""
        servers = self.get_servers()
        new_list = [s for s in servers if s.get("id") != server_id or s.get("builtin")]
        if len(new_list) != len(servers):
            self.save_servers(new_list)
            self.api.logger.info(f"Deleted server preset id: {server_id}")
            return True
        return False

    def get_active_server(self) -> dict:
        """Returns the currently active server preset or an unregistered pseudo-preset."""
        current_host = self.api.global_config.setting["server_host"]
        current_port = int(self.api.global_config.setting["server_port"])

        for preset in self.get_servers():
            if preset["host"] == current_host and preset["port"] == current_port:
                return preset

        # Unregistered / custom server currently set in Picard
        return {
            "id": "custom-unregistered",
            "name": f"Custom ({current_host}:{current_port})",
            "host": current_host,
            "port": current_port,
            "disable_rate_limit": False,
            "use_for_submission": self.api.global_config.setting[
                "use_server_for_submission"
            ],
            "builtin": False,
            "is_unregistered": True,
        }

    def switch_to_server(self, preset: dict) -> None:
        """Switches Picard to the specified server preset."""
        host = preset["host"].strip()
        port = int(preset["port"])
        disable_rate_limit = bool(preset.get("disable_rate_limit", False))
        use_for_sub = bool(preset.get("use_for_submission", False))

        self.api.logger.info(
            f"Switching MusicBrainz server to '{preset['name']}' ({host}:{port})"
        )

        self._is_internal_switch = True
        try:
            # 1. Update Picard's global settings
            self.api.global_config.setting["server_host"] = host
            self.api.global_config.setting["server_port"] = port
            self.api.global_config.setting["use_server_for_submission"] = use_for_sub

            # 2. Adjust rate limiting
            self._apply_rate_limiting(host, port, disable_rate_limit)

            # 3. Notify user via status bar if window is available
            window = getattr(self.api.tagger, "window", None)
            if window and hasattr(window, "statusBar"):
                msg = f"Switched MusicBrainz Server to: {preset['name']} ({host}:{port})"
                if disable_rate_limit:
                    msg += " [Rate Limit Disabled]"
                window.statusBar().showMessage(msg, 5000)

            self.active_server_changed.emit(preset)
        finally:
            self._is_internal_switch = False

    def _apply_rate_limiting(
        self, host: str, port: int, disable_rate_limit: bool
    ) -> None:
        """Adjusts Picard's ratecontrol module for the target host & port."""
        try:
            from picard.webservice import ratecontrol

            delay = 0 if disable_rate_limit else 1000
            ratecontrol.set_minimum_delay((host, port), delay)
            if hasattr(ratecontrol, "REQUEST_DELAY"):
                ratecontrol.REQUEST_DELAY[(host, port)] = delay
            self.api.logger.info(
                f"Rate limit for ({host}, {port}) configured to {delay}ms"
            )
        except Exception as e:
            self.api.logger.debug(f"Could not adjust ratecontrol: {e}")

    def _on_global_setting_changed(
        self, name: str, old_value: Any, new_value: Any
    ) -> None:
        """Detects changes to server_host or server_port from outside the plugin."""
        if self._is_internal_switch:
            return

        if name in ("server_host", "server_port"):
            current_host = self.api.global_config.setting["server_host"]
            current_port = int(self.api.global_config.setting["server_port"])

            # Check if this matches a known preset
            for preset in self.get_servers():
                if preset["host"] == current_host and preset["port"] == current_port:
                    self.active_server_changed.emit(preset)
                    return

            # Active server changed to an unknown server
            self.active_server_changed.emit(self.get_active_server())

            # Check if prompt enabled and not already asked for this session
            key = (current_host, current_port)
            if key in self._dismissed_prompts:
                return

            if not get_config_value(self.api.plugin_config, CONFIG_AUTO_PROMPT, True):
                return

            self._prompt_save_unknown_server(current_host, current_port)

    def _prompt_save_unknown_server(self, host: str, port: int) -> None:
        """Prompts user whether to save an unregistered server as a preset."""
        key = (host, port)
        self._dismissed_prompts.add(key)

        window = getattr(self.api.tagger, "window", None)
        if not window or not window.isVisible():
            return

        reply = QMessageBox.question(
            window,
            "Save Server Preset?",
            f"Picard was configured to use a new MusicBrainz server:\n\n"
            f"Host: {host}\nPort: {port}\n\n"
            f"Would you like to save this server as a preset for easy switching?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )

        if reply == QMessageBox.StandardButton.Yes:
            default_name = "Local Mirror" if "localhost" in host or "127.0.0.1" in host else f"Server {host}"
            name, ok = QInputDialog.getText(
                window,
                "Server Preset Name",
                "Enter a display name for this preset:",
                QLineEdit.EchoMode.Normal,
                default_name,
            )
            if ok and name.strip():
                is_local = "localhost" in host or "127.0.0.1" in host or host.startswith("192.168.") or host.startswith("10.")
                self.add_server(
                    name=name.strip(),
                    host=host,
                    port=port,
                    disable_rate_limit=is_local,
                    use_for_submission=False,
                )
                self.api.logger.info(f"Saved new preset from external change: {name} ({host}:{port})")

    @staticmethod
    def test_connection(host: str, port: int, timeout_sec: float = 3.0) -> tuple[bool, str]:
        """Tests basic TCP reachability to the server."""
        try:
            with socket.create_connection((host, int(port)), timeout=timeout_sec):
                return True, f"Successfully connected to {host}:{port}!"
        except socket.timeout:
            return False, f"Connection to {host}:{port} timed out after {timeout_sec}s."
        except ConnectionRefusedError:
            return False, f"Connection refused by {host}:{port}. Is the server running?"
        except Exception as e:
            return False, f"Failed to connect to {host}:{port}: {e}"
