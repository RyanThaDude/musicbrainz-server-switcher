# Unit and integration tests for MusicBrainz Server Switcher Plugin

import os
import sys
import tomllib
import unittest
from unittest.mock import MagicMock

if "/tmp/picard_repo" not in sys.path and os.path.exists("/tmp/picard_repo"):
    sys.path.insert(0, "/tmp/picard_repo")

from PyQt6 import QtWidgets, QtCore

# Initialize Qt Application for UI testing
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)

from picard.plugin3.validator import validate_manifest_dict
import const
from server_manager import ServerManager
from ui.server_dialog import ServerDialog
from ui.options_page import ServerSwitcherOptionsPage
from ui.toolbar_action import ToolbarQuickSwitcher
from main_refresh import RefreshFromMainServerAction, refresh_from_main_server
import __init__ as plugin_module


class MockSettingSection(QtCore.QObject):
    setting_changed = QtCore.pyqtSignal(str, object, object)

    def __init__(self):
        super().__init__()
        self._data = {
            "server_host": "musicbrainz.org",
            "server_port": 443,
            "use_server_for_submission": False,
        }

    def __getitem__(self, key):
        return self._data.get(key)

    def __setitem__(self, key, value):
        old = self._data.get(key)
        self._data[key] = value
        if old != value:
            self.setting_changed.emit(key, old, value)


class MockPluginConfig:
    def __init__(self):
        self._data = {}

    def register_option(self, key, default, **kwargs):
        if key not in self._data:
            self._data[key] = default

    def __getitem__(self, key):
        return self._data[key]

    def __setitem__(self, key, value):
        self._data[key] = value

    def __contains__(self, key):
        return key in self._data


import picard
import picard.ui.options
mock_tagger = MagicMock()
mock_tagger.window = QtWidgets.QMainWindow()
mock_tagger.window.toolbar = QtWidgets.QToolBar()
mock_tagger.window.addToolBar(mock_tagger.window.toolbar)
picard.tagger_instance = lambda: mock_tagger
picard.ui.options.tagger_instance = lambda: mock_tagger


class MockPluginApi:
    def __init__(self):
        self.plugin_config = MockPluginConfig()
        self.global_config = MagicMock()
        self.global_config.setting = MockSettingSection()
        self.logger = MagicMock()
        self.tagger = mock_tagger
        self.registered_options_pages = []
        self.registered_tools_actions = []
        self.registered_album_actions = []
        self.registered_track_actions = []

    def register_options_page(self, page_cls):
        self.registered_options_pages.append(page_cls)

    def register_tools_menu_action(self, action_cls):
        self.registered_tools_actions.append(action_cls)

    def register_album_action(self, action_cls):
        self.registered_album_actions.append(action_cls)

    def register_track_action(self, action_cls):
        self.registered_track_actions.append(action_cls)


class TestPluginManifest(unittest.TestCase):
    def test_manifest_validation(self):
        manifest_path = os.path.join(os.path.dirname(__file__), "MANIFEST.toml")
        with open(manifest_path, "rb") as f:
            data = tomllib.load(f)
        # Should not raise
        validate_manifest_dict(data)
        self.assertEqual(data["name"], "MusicBrainz Server Switcher")
        self.assertIn("3.0", data["api"])


class TestServerManager(unittest.TestCase):
    def setUp(self):
        self.api = MockPluginApi()
        self.manager = ServerManager(self.api)

    def test_default_servers_loaded(self):
        servers = self.manager.get_servers()
        self.assertGreaterEqual(len(servers), 2)
        hosts = [s["host"] for s in servers]
        self.assertIn("musicbrainz.org", hosts)
        self.assertIn("beta.musicbrainz.org", hosts)

    def test_add_and_delete_server(self):
        initial_count = len(self.manager.get_servers())
        new_server = self.manager.add_server(
            name="My Local Mirror",
            host="192.168.1.100",
            port=5000,
            disable_rate_limit=True,
            use_for_submission=False,
        )
        self.assertEqual(new_server["name"], "My Local Mirror")
        self.assertEqual(len(self.manager.get_servers()), initial_count + 1)

        # Builtin deletion prevented
        builtin = self.manager.get_servers()[0]
        self.assertFalse(self.manager.delete_server(builtin["id"]))

        # Custom deletion allowed
        self.assertTrue(self.manager.delete_server(new_server["id"]))
        self.assertEqual(len(self.manager.get_servers()), initial_count)

    def test_switch_server(self):
        new_server = self.manager.add_server(
            name="Test Fast Mirror",
            host="localhost",
            port=5000,
            disable_rate_limit=True,
            use_for_submission=True,
        )

        signal_received = []
        self.manager.active_server_changed.connect(lambda p: signal_received.append(p))

        self.manager.switch_to_server(new_server)

        self.assertEqual(self.api.global_config.setting["server_host"], "localhost")
        self.assertEqual(self.api.global_config.setting["server_port"], 5000)
        self.assertTrue(self.api.global_config.setting["use_server_for_submission"])
        self.assertEqual(len(signal_received), 1)
        self.assertEqual(signal_received[0]["name"], "Test Fast Mirror")

    def test_external_setting_change_detection(self):
        signal_received = []
        self.manager.active_server_changed.connect(lambda p: signal_received.append(p))

        # External change to beta.musicbrainz.org:443
        self.api.global_config.setting["server_host"] = "beta.musicbrainz.org"
        self.assertEqual(len(signal_received), 1)
        self.assertEqual(signal_received[0]["name"], "MusicBrainz Beta")


class FakeTagger:
    def __init__(self):
        self.webservice = MagicMock()
        self.mb_api = self.local_api = MagicMock()

    def refresh(self, objs):
        for obj in objs:
            obj.load(priority=True, refresh=True)


class FakeAlbum:
    """Loads like picard.album.Album: a follow-up request is made by the handler."""

    can_refresh = True

    def __init__(self, tagger):
        self.tagger = tagger

    def load(self, priority=False, refresh=False):
        self.tagger.mb_api.get_release_by_id("abc", self._loaded, priority=priority, refresh=refresh)

    def _loaded(self, document, http, error):
        self.tagger.mb_api.browse_recordings(MagicMock(), inc=("work-rels",), release="abc")


class FakeTrack:
    can_refresh = False

    def __init__(self, album):
        self.album = album


class TestRefreshFromMainServer(unittest.TestCase):
    def setUp(self):
        self.tagger = FakeTagger()
        self.album = FakeAlbum(self.tagger)

    def _requests(self):
        return [c.kwargs for c in self.tagger.webservice.get_url.call_args_list]

    def test_all_requests_use_main_server(self):
        self.assertEqual(refresh_from_main_server(self.tagger, [self.album]), 1)
        self.assertIs(self.tagger.mb_api, self.tagger.local_api)

        first = self._requests()[0]
        self.assertEqual(first["url"].toString(), "https://musicbrainz.org/ws/2/release/abc")
        self.assertTrue(first["refresh"])

        first["handler"]({}, None, None)
        self.assertEqual(self._requests()[1]["url"].toString(), "https://musicbrainz.org/ws/2/recording")
        self.assertIs(self.tagger.mb_api, self.tagger.local_api)
        self.tagger.local_api.browse_recordings.assert_not_called()

    def test_server_restored_after_error(self):
        self.album.load = MagicMock(side_effect=RuntimeError)
        with self.assertRaises(RuntimeError):
            refresh_from_main_server(self.tagger, [self.album])
        self.assertIs(self.tagger.mb_api, self.tagger.local_api)

    def test_tracks_reload_their_album_once(self):
        objs = [FakeTrack(self.album), FakeTrack(self.album), self.album, object()]
        self.assertEqual(refresh_from_main_server(self.tagger, objs), 1)
        self.assertEqual(len(self._requests()), 1)


class TestUIComponents(unittest.TestCase):
    def setUp(self):
        self.api = MockPluginApi()
        self.manager = ServerManager(self.api)

    def test_server_dialog(self):
        dialog = ServerDialog(preset={"name": "Test", "host": "mb.local", "port": 5000})
        self.assertEqual(dialog.name_edit.text(), "Test")
        self.assertEqual(dialog.host_edit.text(), "mb.local")
        self.assertEqual(dialog.port_spin.value(), 5000)
        data = dialog.get_data()
        self.assertEqual(data["name"], "Test")
        self.assertEqual(data["host"], "mb.local")

    def test_options_page(self):
        page = ServerSwitcherOptionsPage()
        page.api = self.api
        page.set_server_manager(self.manager)
        page.load()
        self.assertGreaterEqual(page.table.rowCount(), 2)

        # Verify active server row is marked
        active_found = False
        for row in range(page.table.rowCount()):
            if "Active" in page.table.item(row, 0).text():
                active_found = True
                break
        self.assertTrue(active_found)

    def test_toolbar_quick_switcher(self):
        switcher = ToolbarQuickSwitcher(self.api, self.manager)
        switcher.setup()
        self.assertIsNotNone(switcher.button)
        self.assertIn("MB:", switcher.button.text())

        # Test menu rebuild
        switcher.rebuild_menu()
        actions = switcher.menu.actions()
        action_texts = [a.text() for a in actions]
        self.assertTrue(any("MusicBrainz Main" in t for t in action_texts))
        self.assertTrue(any("Add New Server" in t for t in action_texts))
        self.assertTrue(any("Manage Servers" in t for t in action_texts))

        switcher.teardown()
        self.assertIsNone(switcher.button)

    def test_plugin_enable_disable(self):
        plugin_module.enable(self.api)
        self.assertEqual(len(self.api.registered_options_pages), 1)
        self.assertEqual(len(self.api.registered_tools_actions), 1)
        self.assertEqual(self.api.registered_album_actions, [RefreshFromMainServerAction])
        self.assertEqual(self.api.registered_track_actions, [RefreshFromMainServerAction])
        self.assertIsNotNone(self.api.quick_switcher.button)

        plugin_module.disable()
        self.assertIsNone(plugin_module._quick_switcher)
        self.assertIsNone(plugin_module._server_manager)


if __name__ == "__main__":
    unittest.main()
