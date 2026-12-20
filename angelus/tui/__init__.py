"""Angelus terminal workbench (TUI).

The TUI is an HTTP/SSE client of the same API the browser workbench uses.
This package is importable without Textual installed; the Textual app and its
widgets live in ``angelus.tui.app`` and are imported lazily by the CLI.
"""

from __future__ import annotations

import os

__all__ = ["__version__"]

__version__ = "0.1.0"


def _host_ime_requires_legacy_keys() -> bool:
    """Return whether the host terminal needs legacy key reporting for IME.

    Textual's Linux driver requests Kitty keyboard reporting (including
    ``REPORT_ALL_KEYS``) by default.  Windows Terminal / WSL and VS Code's
    integrated terminal then deliver ``Ctrl+Space`` as a key event to the
    application, so the Windows IME never sees its language-switch shortcut.
    Falling back to the legacy terminal protocol keeps IME toggling working.
    """

    environ = os.environ
    return bool(
        environ.get("WT_SESSION")
        or environ.get("WSL_DISTRO_NAME")
        or environ.get("TERM_PROGRAM") == "vscode"
    )


# Must run before Textual is imported: ``textual.constants`` reads this switch
# at import time.
if _host_ime_requires_legacy_keys():
    os.environ.setdefault("TEXTUAL_DISABLE_KITTY_KEY", "1")
