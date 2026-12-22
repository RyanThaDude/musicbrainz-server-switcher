# MusicBrainz Server Switcher Plugin for Picard v3
# Constants and default configuration

PLUGIN_ID = "musicbrainz-server-switcher"
PLUGIN_NAME = "MusicBrainz Server Switcher"

# Configuration keys stored in plugin_config
CONFIG_SERVERS = "saved_servers"
CONFIG_AUTO_PROMPT = "auto_prompt_unknown_servers"

# Server used by "Refresh from MusicBrainz Main"
MAIN_SERVER_HOST = "musicbrainz.org"

# Default official MusicBrainz servers
DEFAULT_SERVERS = [
    {
        "id": "official-main",
        "name": "MusicBrainz Main",
        "host": MAIN_SERVER_HOST,
        "port": 443,
        "disable_rate_limit": False,
        "use_for_submission": False,
        "builtin": True,
    },
    {
        "id": "official-beta",
        "name": "MusicBrainz Beta",
        "host": "beta.musicbrainz.org",
        "port": 443,
        "disable_rate_limit": False,
        "use_for_submission": False,
        "builtin": True,
    },
]


def get_config_value(config_section, key: str, default=None):
    """Safely retrieves an option from Picard's ProfileConfigSection or dict.
    
    Picard's ProfileConfigSection does not provide a .get() method and must be
    indexed via __getitem__ (e.g. section[key]).
    """
    if config_section is None:
        return default
    if hasattr(config_section, "get"):
        val = config_section.get(key, default)
        return val if val is not None else default
    try:
        val = config_section[key]
        return val if val is not None else default
    except (KeyError, TypeError, IndexError):
        return default

