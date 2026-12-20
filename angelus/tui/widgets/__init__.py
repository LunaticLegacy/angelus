"""Textual widgets for the Angelus terminal workbench.

Every widget renders from :class:`angelus.tui.state.store.AppStore` and
never talks to the transport directly; only :class:`angelus.tui.app.AngelusTui`
owns the backend client.
"""

from __future__ import annotations

__all__ = [
    "approval",
    "bottom_bar",
    "chat",
    "composer",
    "confirm",
    "formatting",
    "help",
    "inspector",
    "new_session",
    "palette",
    "session_rail",
    "timeline",
    "top_bar",
]
