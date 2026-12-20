"""Spatial window-navigation rules for the workbench panes.

The workbench has a fixed topology (rail | center | inspector, with the
composer spanning below), but any pane may be hidden by zoom or responsive
layout.  Keeping the resolution rules pure makes them easy to test and keeps
key dispatch independent from CSS.
"""

from __future__ import annotations

MAIN_PANELS: tuple[str, ...] = ("rail", "timeline", "inspector")
ALL_PANELS: tuple[str, ...] = (*MAIN_PANELS, "composer")
DIRECTIONS: frozenset[str] = frozenset({"h", "j", "k", "l"})


def resolve_window_target(
    current: str,
    direction: str,
    visible: set[str] | frozenset[str],
    *,
    last_main: str | None = None,
) -> str | None:
    """Return the adjacent visible pane for one ``Ctrl+w`` direction.

    Horizontal moves only go to the next visible column, so leaving the rail
    to the right lands on the center pane rather than skipping to Inspector.
    Moving up from the full-width composer returns to the last focused main
    pane (or the center pane as a fallback).  Missing neighbors are a no-op.
    """
    if direction not in DIRECTIONS or current not in ALL_PANELS:
        return None
    visible_panels = set(visible)
    if direction in {"h", "l"}:
        if current not in MAIN_PANELS:
            return None
        index = MAIN_PANELS.index(current)
        step = -1 if direction == "h" else 1
        stop = -1 if step < 0 else len(MAIN_PANELS)
        for column in range(index + step, stop, step):
            target = MAIN_PANELS[column]
            if target in visible_panels:
                return target
        return None
    if direction == "j":
        if current in MAIN_PANELS and "composer" in visible_panels:
            return "composer"
        return None
    if current != "composer":
        return None
    if last_main in MAIN_PANELS and last_main in visible_panels:
        return last_main
    if "timeline" in visible_panels:
        return "timeline"
    for target in MAIN_PANELS:
        if target in visible_panels:
            return target
    return None


__all__ = ["ALL_PANELS", "DIRECTIONS", "MAIN_PANELS", "resolve_window_target"]
