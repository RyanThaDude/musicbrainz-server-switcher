# MusicBrainz Server Switcher Plugin for Picard v3
# Entry point for the plugin

from typing import Optional

from picard.plugin3.api import PluginApi

try:
    from .main_refresh import RefreshFromMainServerAction
    from .server_manager import ServerManager
    from .ui.options_page import ServerSwitcherOptionsPage
    from .ui.toolbar_action import SwitchServerToolsMenuAction, ToolbarQuickSwitcher
except (ImportError, ValueError):
    from main_refresh import RefreshFromMainServerAction
    from server_manager import ServerManager
    from ui.options_page import ServerSwitcherOptionsPage
    from ui.toolbar_action import SwitchServerToolsMenuAction, ToolbarQuickSwitcher

_server_manager: Optional[ServerManager] = None
_quick_switcher: Optional[ToolbarQuickSwitcher] = None


def enable(api: PluginApi) -> None:
    """Entry point called when the plugin is enabled in Picard v3."""
    global _server_manager, _quick_switcher

    api.logger.info("Initializing MusicBrainz Server Switcher plugin...")

    # Initialize ServerManager
    _server_manager = ServerManager(api)
    setattr(api, "server_manager", _server_manager)

    # Initialize Toolbar Quick Switcher
    _quick_switcher = ToolbarQuickSwitcher(api, _server_manager)
    setattr(api, "quick_switcher", _quick_switcher)
    _quick_switcher.setup()

    # Register Options Page in Picard Settings
    api.register_options_page(ServerSwitcherOptionsPage)

    # Register Action in Tools -> Plugin Tools menu
    api.register_tools_menu_action(SwitchServerToolsMenuAction)

    # Register the right-click action for releases and tracks
    api.register_album_action(RefreshFromMainServerAction)
    api.register_track_action(RefreshFromMainServerAction)

    api.logger.info("MusicBrainz Server Switcher plugin enabled successfully.")


def disable() -> None:
    """Optional cleanup hook called when plugin is disabled or uninstalled."""
    global _server_manager, _quick_switcher

    if _quick_switcher:
        _quick_switcher.teardown()
        _quick_switcher = None

    _server_manager = None
