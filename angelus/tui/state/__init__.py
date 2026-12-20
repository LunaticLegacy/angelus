"""TUI state layer: event normalization and the observable app store."""

from __future__ import annotations

from .events import FrameResult, normalize_frame, message_to_events
from .store import AppStore, SessionBuffer

__all__ = [
    "AppStore",
    "FrameResult",
    "SessionBuffer",
    "message_to_events",
    "normalize_frame",
]
