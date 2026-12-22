# MusicBrainz Server Switcher Plugin for Picard v3
# Refresh selected releases from the main MusicBrainz server

from contextlib import contextmanager
from typing import Any

from PyQt6.QtCore import QUrl

from picard.plugin3.api import BaseAction
from picard.webservice.api_helpers import MBAPIHelper

try:
    from .const import MAIN_SERVER_HOST
except (ImportError, ValueError):
    from const import MAIN_SERVER_HOST


@contextmanager
def _use_mb_api(tagger: Any, mb_api: MBAPIHelper):
    """Makes Picard's own lookups go through mb_api for the duration of the block."""
    previous = tagger.mb_api
    tagger.mb_api = mb_api
    try:
        yield
    finally:
        tagger.mb_api = previous


class MainServerAPIHelper(MBAPIHelper):
    """MusicBrainz API helper that always reads from the main server.

    Loading a release can take several requests: for large releases Picard asks
    for the recording relationships from within the response handler of the first
    request. Handlers therefore run with this helper active as well, so that all
    data of a release comes from the same server.
    """

    def __init__(self, tagger: Any):
        super().__init__(tagger.webservice)
        self._tagger = tagger

    @property
    def base_url(self) -> QUrl:
        return QUrl(f"https://{MAIN_SERVER_HOST}/ws/2")

    def get(self, path, handler, **kwargs):
        def main_server_handler(*args):
            with _use_mb_api(self._tagger, self):
                return handler(*args)

        return super().get(path, main_server_handler, **kwargs)


def refreshable_objects(objs) -> list:
    """Returns the releases and standalone recordings to reload for a selection.

    Tracks cannot be reloaded on their own, so they stand for their release.
    """
    result = []
    for obj in objs:
        if not getattr(obj, "can_refresh", False):
            obj = getattr(obj, "album", None)
            if not getattr(obj, "can_refresh", False):
                continue
        if obj not in result:
            result.append(obj)
    return result


def refresh_from_main_server(tagger: Any, objs) -> int:
    """Reloads the selection from the main server, keeping the active server as is."""
    targets = refreshable_objects(objs)
    if targets:
        with _use_mb_api(tagger, MainServerAPIHelper(tagger)):
            tagger.refresh(targets)
    return len(targets)


class RefreshFromMainServerAction(BaseAction):
    """Context menu action for releases and tracks."""

    TITLE = "Refresh from MusicBrainz Main"

    def callback(self, objs):
        count = refresh_from_main_server(self.tagger, objs)
        self.api.logger.info(f"Refreshing {count} item(s) from {MAIN_SERVER_HOST}")
