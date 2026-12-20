"""Small mixin shared by the store-driven widgets."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, cast

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..app import AngelusTui


class TuiAware:
    """Give a widget typed access to the app store and its subscription."""

    _unsub: Callable[[], None] | None = None

    @property
    def tui(self) -> "AngelusTui":
        """The running :class:`AngelusTui` application."""
        return cast("AngelusTui", self.app)

    def _subscribe_store(self) -> None:
        """Subscribe :meth:`refresh_from_store` and render once immediately."""
        self._unsub = self.tui.store.subscribe(self.refresh_from_store)
        self.refresh_from_store()

    def _unsubscribe_store(self) -> None:
        """Drop the store subscription (safe to call twice)."""
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    def refresh_from_store(self) -> None:  # pragma: no cover - overridden
        """Re-render from the current store snapshot."""
