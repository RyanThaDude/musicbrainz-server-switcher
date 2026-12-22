# MusicBrainz Server Switcher Plugin for Picard v3

A plugin for **MusicBrainz Picard v3** that enables users to effortlessly save, manage, and switch between multiple MusicBrainz server addresses and ports on the fly.

---

## Background & Problem Solved

In standard MusicBrainz Picard:
- The server dropdown only includes official servers (`musicbrainz.org` and `beta.musicbrainz.org`), both locked to port 443.
- While users can enter custom mirror servers and ports (e.g. local Docker containers or private mirrors), Picard does not remember previous custom addresses when switching back and forth, requiring manual re-entry every time.
- Official MusicBrainz servers require strict rate limiting (1 request per second). Local mirrors do not need this throttling, but Picard throttles all servers by default unless a separate rate-limit plugin or modification is used.

**MusicBrainz Server Switcher** solves these problems:
1. **Persistent Server Presets**: Retains custom hostnames, ports, and preferences in settings.
2. **One-Click Toolbar Switcher**: A main toolbar button (`MB: <Active Server> ▾`) with an instant dropdown menu to switch servers immediately.
3. **Built-in Fast Mode (Rate Limiting Toggle)**: Allows disabling artificial rate limiting (0ms delay) on local mirrors without needing any additional plugins.
4. **Test Connection Utility**: Quickly verify server reachability before saving a preset.
5. **Refresh from Main**: Reload a release from musicbrainz.org via the right-click menu, without switching servers. Handy for new releases your mirror has not replicated yet.
6. **External Change Detection**: Detects if a server was changed manually in Picard's built-in *Options > General* and prompts to save it as a preset.

---

## Installation in Picard v3

### Method 1: Install from GitHub (recommended, supports updates)
1. In Picard, go to **Options** > **Plugins**.
2. Choose to install a plugin from a URL and enter:
   `https://github.com/RyanThaDude/musicbrainz-server-switcher`
3. Enable **MusicBrainz Server Switcher**.

Picard can then update the plugin in place from the Plugins page, without uninstalling.

Or with the CLI:
```bash
picard-cli plugins install https://github.com/RyanThaDude/musicbrainz-server-switcher
```

### Method 2: Local Plugin Directory (Development)
1. In Picard, go to **Options** > **Plugins**.
2. Click **Install from directory...** (or copy this folder to your Picard plugins directory).
3. Check the box next to **MusicBrainz Server Switcher** to enable it.

### Method 3: Picard CLI (local folder)
```bash
picard-cli plugins install /path/to/musicbrainz-server-switcher
```

---

## Usage

### 1. Switching Servers on the Fly
- Look for the **`MB: <Server Name> ▾`** button on Picard's top toolbar.
- Click the button to reveal a dropdown menu listing all configured servers.
- Select any server to switch Picard's active lookup server instantly. A brief confirmation appears in Picard's bottom status bar.
- If a server has Fast Mode enabled, it displays with a `⚡ Fast` badge.

### 2. Refreshing from the Main Server
- Right-click one or more releases (or tracks) and choose **Plugins** > **Refresh from MusicBrainz Main**.
- The selected releases are reloaded from `musicbrainz.org`; choosing a track reloads its whole release. The active server does not change.
- This also works for a release that failed to load because your mirror does not have it yet.
- Picard's regular **Refresh** still uses the active server.

### 3. Managing Presets
- Go to **Options** > **Options...** > **Plugins** > **Server Switcher** (or choose **⚙ Manage Servers...** from the toolbar dropdown).
- **Add...**: Enter a display name, hostname/IP, port, and options (Fast Mode, Submissions).
- **Test Connection**: Pings the target server to verify that the host and port are open and reachable.
- **Set as Active**: Switches Picard to the selected preset immediately.
- **Move Up / Down**: Customize the ordering of presets in your dropdown menu.

---

## Architecture & Picard 3 Compatibility

- Designed specifically for **Picard v3 API** (`MANIFEST.toml`, `picard.plugin3.api`, PyQt6).
- Interacts with Picard's core configuration (`api.global_config.setting`) so all lookup requests, searches, and browser integration immediately target the selected server.
- Uses `api.plugin_config` for isolated and persistent preset storage.
- Cleans up all injected UI widgets when disabled.

---

## License

GPL-2.0-or-later.
