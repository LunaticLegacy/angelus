"""Pure tests for workbench spatial window navigation."""

from __future__ import annotations

import unittest

from angelus.tui.navigation import resolve_window_target

ALL_VISIBLE = frozenset({"rail", "timeline", "inspector", "composer"})


class WindowNavigationTests(unittest.TestCase):
    def test_full_layout_horizontal_neighbors(self) -> None:
        self.assertEqual(resolve_window_target("rail", "l", ALL_VISIBLE), "timeline")
        self.assertEqual(resolve_window_target("timeline", "h", ALL_VISIBLE), "rail")
        self.assertEqual(resolve_window_target("timeline", "l", ALL_VISIBLE), "inspector")
        self.assertEqual(resolve_window_target("inspector", "h", ALL_VISIBLE), "timeline")

    def test_full_layout_edges_are_noops(self) -> None:
        self.assertIsNone(resolve_window_target("rail", "h", ALL_VISIBLE))
        self.assertIsNone(resolve_window_target("inspector", "l", ALL_VISIBLE))
        self.assertIsNone(resolve_window_target("timeline", "k", ALL_VISIBLE))

    def test_full_layout_vertical_moves(self) -> None:
        for source in ("rail", "timeline", "inspector"):
            self.assertEqual(resolve_window_target(source, "j", ALL_VISIBLE), "composer")
        self.assertEqual(
            resolve_window_target("composer", "k", ALL_VISIBLE, last_main="inspector"),
            "inspector",
        )
        self.assertEqual(
            resolve_window_target("composer", "k", ALL_VISIBLE, last_main="rail"),
            "rail",
        )
        self.assertEqual(
            resolve_window_target("composer", "k", ALL_VISIBLE),
            "timeline",
        )

    def test_composer_horizontal_moves_are_noops(self) -> None:
        self.assertIsNone(resolve_window_target("composer", "h", ALL_VISIBLE))
        self.assertIsNone(resolve_window_target("composer", "l", ALL_VISIBLE))
        self.assertIsNone(resolve_window_target("composer", "j", ALL_VISIBLE))

    def test_hidden_rail_is_skipped_without_wrapping(self) -> None:
        visible = frozenset({"timeline", "inspector", "composer"})
        self.assertIsNone(resolve_window_target("timeline", "h", visible))
        self.assertEqual(resolve_window_target("timeline", "l", visible), "inspector")
        self.assertEqual(resolve_window_target("inspector", "h", visible), "timeline")

    def test_hidden_inspector_is_skipped_without_wrapping(self) -> None:
        visible = frozenset({"rail", "timeline", "composer"})
        self.assertIsNone(resolve_window_target("timeline", "l", visible))
        self.assertEqual(resolve_window_target("timeline", "h", visible), "rail")
        self.assertEqual(resolve_window_target("rail", "l", visible), "timeline")

    def test_zoomed_and_minimal_only_leave_center_and_composer(self) -> None:
        visible = frozenset({"timeline", "composer"})
        for direction in ("h", "l"):
            self.assertIsNone(resolve_window_target("timeline", direction, visible))
        self.assertEqual(resolve_window_target("timeline", "j", visible), "composer")
        self.assertEqual(
            resolve_window_target(
                "composer", "k", visible, last_main="inspector"
            ),
            "timeline",
        )

    def test_composer_fallback_prefers_center_then_any_visible_main(self) -> None:
        visible = frozenset({"rail", "timeline", "inspector", "composer"})
        self.assertEqual(
            resolve_window_target("composer", "k", visible, last_main="missing"),
            "timeline",
        )
        only_rail = frozenset({"rail", "composer"})
        self.assertEqual(
            resolve_window_target("composer", "k", only_rail),
            "rail",
        )

    def test_invalid_direction_and_current_are_noops(self) -> None:
        self.assertIsNone(resolve_window_target("timeline", "x", ALL_VISIBLE))
        self.assertIsNone(resolve_window_target("unknown", "l", ALL_VISIBLE))
