"""Vim-style modal key handling for the Angelus TUI.

The controller is deliberately framework-free: it imports nothing from
Textual, the app, the store or any widget.  The Textual layer feeds key
names (as reported by ``textual.events.Key``) into
:meth:`ModeController.feed` and dispatches the returned :class:`KeyResult`
to the workbench::

    result = controller.feed(event.key)
    if result is not None:
        workbench.dispatch(result)

Modes
-----
``normal``
    Default mode: motions, counts, prefixes and mode entry keys.  There is
    no leader key and Space is unbound.
``insert``
    Composer text entry.  Only Escape / ``ctrl+[`` are interpreted
    (``exit_insert``); printable text and editing keys are left to the
    focused input widget.
``visual``
    Item-level selection: the normal vertical motions plus ``y`` (yank)
    and ``v`` / Escape (``exit_visual``).
``command``, ``search``, ``overlay``
    Prompt / modal states whose text buffer is owned by the widget.  Only
    Escape / ``ctrl+[`` are interpreted (``cancel`` back to ``normal``).

A key press either emits exactly one :class:`KeyResult` or returns ``None``
while it is still pending (count digits, the ``g`` prefix or the ``ctrl+w``
window prefix).  Counts are consumed and reset on emission.  Escape cancels
a pending prefix or count before it leaves a mode; an invalid continuation
of a pending prefix cancels the prefix silently.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Mode(StrEnum):
    """The modal states tracked by :class:`ModeController`."""

    NORMAL = "normal"
    INSERT = "insert"
    VISUAL = "visual"
    COMMAND = "command"
    SEARCH = "search"
    OVERLAY = "overlay"


#: String mode constants for UI layers that compare against ``Mode`` values.
MODE_NORMAL = Mode.NORMAL.value
MODE_INSERT = Mode.INSERT.value
MODE_VISUAL = Mode.VISUAL.value
MODE_COMMAND = Mode.COMMAND.value
MODE_SEARCH = Mode.SEARCH.value
MODE_OVERLAY = Mode.OVERLAY.value


@dataclass(frozen=True)
class KeyResult:
    """One resolved key press.

    ``action`` names what the workbench should do, ``count`` is the Vim
    count prefix (``1`` when none was typed), and ``argument`` carries the
    extra payload for parameterized actions: the target letter for
    ``window`` and the 1-based tab number for ``tab_select``.
    """

    action: str
    count: int = 1
    argument: object | None = None


# Keys that cancel a pending prefix / count or leave a non-normal mode.
_ESCAPE_KEYS: frozenset[str] = frozenset({"escape", "esc", "ctrl+["})
# Second key accepted after the ``ctrl+w`` window prefix.
_WINDOW_TARGETS: frozenset[str] = frozenset({"h", "j", "k", "l", "w", "o"})
_DIGITS: frozenset[str] = frozenset("0123456789")


class ModeController:
    """Track the active mode plus Vim count and prefix state.

    The object is pure Python and single-threaded: every :meth:`feed` call
    returns a :class:`KeyResult` or ``None`` and never touches a UI.
    """

    def __init__(self) -> None:
        self._mode: Mode = Mode.NORMAL
        self._pending: str | None = None
        self._count_digits: str = ""

    # -- observable state -------------------------------------------------

    @property
    def mode(self) -> Mode:
        """The current modal state."""

        return self._mode

    @property
    def pending(self) -> str | None:
        """The pending prefix (``"g"`` or ``"ctrl+w"``), if any."""

        return self._pending

    @property
    def pending_count(self) -> int:
        """The typed count digits as an int, or ``0`` when none were typed."""

        return int(self._count_digits) if self._count_digits else 0

    # -- programmatic mode switches --------------------------------------

    def enter_normal(self) -> None:
        self._switch(Mode.NORMAL)

    def enter_insert(self) -> None:
        self._switch(Mode.INSERT)

    def enter_visual(self) -> None:
        self._switch(Mode.VISUAL)

    def enter_command(self) -> None:
        self._switch(Mode.COMMAND)

    def enter_search(self) -> None:
        self._switch(Mode.SEARCH)

    def enter_overlay(self) -> None:
        self._switch(Mode.OVERLAY)

    def _switch(self, mode: Mode) -> None:
        self._mode = mode
        self._clear_pending()

    # -- key feed ---------------------------------------------------------

    def feed(self, key: str) -> KeyResult | None:
        """Feed one Textual key name and return the emitted result, if any."""

        if not isinstance(key, str) or not key:
            return None
        if self._mode is Mode.NORMAL:
            return self._feed_normal(key)
        if self._mode is Mode.VISUAL:
            return self._feed_visual(key)
        if self._mode is Mode.INSERT:
            return self._feed_insert(key)
        return self._feed_cancelable(key)

    # -- normal mode ------------------------------------------------------

    def _feed_normal(self, key: str) -> KeyResult | None:
        if key == "ctrl+c":
            # Stop is never swallowed by a pending prefix or count.
            self._clear_pending()
            return KeyResult("stop")
        if self._pending == "g":
            return self._feed_g(key)
        if self._pending == "ctrl+w":
            return self._feed_window(key)
        if key in _ESCAPE_KEYS:
            self._clear_pending()
            return None
        if self._is_digit(key):
            if key == "0" and not self._count_digits:
                # A leading zero is not a count; reject it without starting one.
                self._clear_pending()
                return None
            self._count_digits += key
            return None
        if key == "g":
            self._pending = "g"
            return None
        if key == "ctrl+w":
            self._pending = "ctrl+w"
            return None

        count, _ = self._take_count()
        if key in ("j", "down"):
            return KeyResult("move_down", count)
        if key in ("k", "up"):
            return KeyResult("move_up", count)
        if key == "ctrl+d":
            return KeyResult("half_down", count)
        if key == "ctrl+u":
            return KeyResult("half_up", count)
        if key == "ctrl+f":
            return KeyResult("page_down", count)
        if key == "ctrl+b":
            return KeyResult("page_up", count)
        if key == "G":
            return KeyResult("move_bottom", count)
        if key == "[":
            return KeyResult("tab_prev", count)
        if key == "]":
            return KeyResult("tab_next", count)
        if key == "i" or key == "a":
            self._mode = Mode.INSERT
            return KeyResult("insert", count)
        if key == ":":
            self._mode = Mode.COMMAND
            return KeyResult("command", count)
        if key == "/":
            self._mode = Mode.SEARCH
            return KeyResult("search_forward", count)
        if key == "?":
            self._mode = Mode.SEARCH
            return KeyResult("search_backward", count)
        if key == "n":
            return KeyResult("search_next", count)
        if key == "N":
            return KeyResult("search_prev", count)
        if key == "v":
            self._mode = Mode.VISUAL
            return KeyResult("visual", count)
        if key == "y":
            return KeyResult("yank", count)
        if key == "enter":
            return KeyResult("activate", count)
        if key == "f1":
            return KeyResult("help", count)
        # Unbound keys (including Space and bare q) never emit an action.
        return None

    def _feed_g(self, key: str) -> KeyResult | None:
        self._pending = None
        count, explicit = self._take_count()
        if key == "g":
            return KeyResult("move_top", count)
        return None

    def _feed_window(self, key: str) -> KeyResult | None:
        self._pending = None
        count, _ = self._take_count()
        if key in _WINDOW_TARGETS:
            return KeyResult("window", count, key)
        return None

    # -- visual mode ------------------------------------------------------

    def _feed_visual(self, key: str) -> KeyResult | None:
        if self._pending == "g":
            self._pending = None
            count, _ = self._take_count()
            if key == "g":
                return KeyResult("move_top", count)
            return None
        if key in _ESCAPE_KEYS:
            if self._count_digits:
                self._count_digits = ""
                return None
            self._clear_pending()
            self._mode = Mode.NORMAL
            return KeyResult("exit_visual")
        if self._is_digit(key):
            if key == "0" and not self._count_digits:
                self._clear_pending()
                return None
            self._count_digits += key
            return None
        if key == "g":
            self._pending = "g"
            return None

        count, _ = self._take_count()
        if key in ("j", "down"):
            return KeyResult("move_down", count)
        if key in ("k", "up"):
            return KeyResult("move_up", count)
        if key == "ctrl+d":
            return KeyResult("half_down", count)
        if key == "ctrl+u":
            return KeyResult("half_up", count)
        if key == "ctrl+f":
            return KeyResult("page_down", count)
        if key == "ctrl+b":
            return KeyResult("page_up", count)
        if key == "G":
            return KeyResult("move_bottom", count)
        if key == "y":
            return KeyResult("yank", count)
        if key == "v":
            self._mode = Mode.NORMAL
            return KeyResult("exit_visual", count)
        return None

    # -- insert / command / search / overlay -----------------------------

    def _feed_insert(self, key: str) -> KeyResult | None:
        if key in _ESCAPE_KEYS:
            self._clear_pending()
            self._mode = Mode.NORMAL
            return KeyResult("exit_insert")
        return None

    def _feed_cancelable(self, key: str) -> KeyResult | None:
        if key in _ESCAPE_KEYS:
            self._clear_pending()
            self._mode = Mode.NORMAL
            return KeyResult("cancel")
        return None

    # -- helpers ----------------------------------------------------------

    @staticmethod
    def _is_digit(key: str) -> bool:
        return len(key) == 1 and key in _DIGITS

    def _take_count(self) -> tuple[int, bool]:
        """Consume the typed count digits, returning ``(value, explicit)``."""

        digits = self._count_digits
        self._count_digits = ""
        if not digits:
            return 1, False
        return int(digits), True

    def _clear_pending(self) -> None:
        self._pending = None
        self._count_digits = ""
