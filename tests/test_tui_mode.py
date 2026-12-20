"""Tests for the framework-free Vim-style mode controller."""

from __future__ import annotations

import ast
import pathlib
import unittest

import angelus.tui.mode as mode_module
from angelus.tui.mode import KeyResult, Mode, ModeController


def _feed_keys(controller: ModeController, keys: list[str]) -> KeyResult | None:
    """Feed a sequence of keys and return the last emitted result."""

    result: KeyResult | None = None
    for key in keys:
        result = controller.feed(key)
    return result


class KeyResultTests(unittest.TestCase):
    def test_defaults(self) -> None:
        result = KeyResult("yank")
        self.assertEqual(result.action, "yank")
        self.assertEqual(result.count, 1)
        self.assertIsNone(result.argument)
        self.assertEqual(result, KeyResult("yank", 1, None))

    def test_carries_count_and_argument(self) -> None:
        result = KeyResult("window", count=3, argument="j")
        self.assertEqual(result.action, "window")
        self.assertEqual(result.count, 3)
        self.assertEqual(result.argument, "j")


class ModeValueTests(unittest.TestCase):
    def test_mode_values_match_spec(self) -> None:
        self.assertEqual(
            [mode.value for mode in Mode],
            ["normal", "insert", "visual", "command", "search", "overlay"],
        )
        self.assertEqual(Mode.NORMAL, "normal")
        self.assertEqual(Mode.INSERT, "insert")
        self.assertEqual(Mode.VISUAL, "visual")
        self.assertEqual(Mode.COMMAND, "command")
        self.assertEqual(Mode.SEARCH, "search")
        self.assertEqual(Mode.OVERLAY, "overlay")


class ModeControllerHelperTests(unittest.TestCase):
    def test_enter_helpers_switch_mode(self) -> None:
        cases = {
            "enter_normal": Mode.NORMAL,
            "enter_insert": Mode.INSERT,
            "enter_visual": Mode.VISUAL,
            "enter_command": Mode.COMMAND,
            "enter_search": Mode.SEARCH,
            "enter_overlay": Mode.OVERLAY,
        }
        for helper, expected in cases.items():
            with self.subTest(helper=helper):
                controller = ModeController()
                getattr(controller, helper)()
                self.assertEqual(controller.mode, expected)

    def test_enter_normal_clears_pending_state(self) -> None:
        controller = ModeController()
        controller.enter_visual()
        controller.enter_normal()
        self.assertEqual(controller.mode, Mode.NORMAL)
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.pending_count, 0)

    def test_enter_helpers_are_idempotent(self) -> None:
        controller = ModeController()
        controller.enter_insert()
        controller.enter_insert()
        self.assertEqual(controller.mode, Mode.INSERT)


class NormalMotionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = ModeController()

    def test_initial_state(self) -> None:
        self.assertEqual(self.controller.mode, Mode.NORMAL)
        self.assertEqual(self.controller.mode, "normal")
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.pending_count, 0)

    def test_vertical_motions(self) -> None:
        cases = {
            "j": "move_down",
            "down": "move_down",
            "k": "move_up",
            "up": "move_up",
            "ctrl+d": "half_down",
            "ctrl+u": "half_up",
            "ctrl+f": "page_down",
            "ctrl+b": "page_up",
            "G": "move_bottom",
        }
        for key, action in cases.items():
            with self.subTest(key=key):
                controller = ModeController()
                self.assertEqual(controller.feed(key), KeyResult(action))
                self.assertEqual(controller.mode, Mode.NORMAL)
                self.assertIsNone(controller.pending)
                self.assertEqual(controller.pending_count, 0)

    def test_gg_moves_to_top(self) -> None:
        self.assertIsNone(self.controller.feed("g"))
        self.assertEqual(self.controller.pending, "g")
        self.assertEqual(self.controller.feed("g"), KeyResult("move_top"))
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_count_digits_accumulate(self) -> None:
        self.assertIsNone(self.controller.feed("3"))
        self.assertEqual(self.controller.pending_count, 3)
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down", count=3))
        self.assertEqual(self.controller.pending_count, 0)

    def test_multi_digit_count(self) -> None:
        self.assertIsNone(self.controller.feed("1"))
        self.assertIsNone(self.controller.feed("0"))
        self.assertEqual(self.controller.pending_count, 10)
        self.assertEqual(self.controller.feed("ctrl+d"), KeyResult("half_down", count=10))

    def test_count_resets_after_emission(self) -> None:
        self.assertEqual(_feed_keys(self.controller, ["1", "2", "k"]), KeyResult("move_up", count=12))
        self.assertEqual(self.controller.feed("k"), KeyResult("move_up"))

    def test_count_applies_to_motions_and_simple_actions(self) -> None:
        cases = [
            (["2", "ctrl+u"], KeyResult("half_up", count=2)),
            (["5", "ctrl+b"], KeyResult("page_up", count=5)),
            (["4", "G"], KeyResult("move_bottom", count=4)),
            (["3", "g", "g"], KeyResult("move_top", count=3)),
            (["2", "y"], KeyResult("yank", count=2)),
            (["3", "n"], KeyResult("search_next", count=3)),
            (["4", "N"], KeyResult("search_prev", count=4)),
            (["2", "enter"], KeyResult("activate", count=2)),
            (["3", "f1"], KeyResult("help", count=3)),
            (["7", "v"], KeyResult("visual", count=7)),
        ]
        for keys, expected in cases:
            with self.subTest(keys=keys):
                controller = ModeController()
                self.assertEqual(_feed_keys(controller, keys), expected)
                self.assertEqual(controller.pending_count, 0)

    def test_leading_zero_is_unbound(self) -> None:
        self.assertIsNone(self.controller.feed("0"))
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down"))

    def test_zero_appends_after_digits(self) -> None:
        self.assertIsNone(self.controller.feed("1"))
        self.assertIsNone(self.controller.feed("0"))
        self.assertEqual(self.controller.pending_count, 10)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down", count=10))

    def test_count_cancelled_by_escape(self) -> None:
        self.assertIsNone(self.controller.feed("3"))
        self.assertEqual(self.controller.pending_count, 3)
        self.assertIsNone(self.controller.feed("escape"))
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down"))

    def test_count_cancelled_by_ctrl_bracket(self) -> None:
        self.assertIsNone(self.controller.feed("3"))
        self.assertIsNone(self.controller.feed("ctrl+["))
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down"))

    def test_count_cancelled_by_unbound_key(self) -> None:
        self.assertIsNone(self.controller.feed("3"))
        self.assertIsNone(self.controller.feed("q"))
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down"))


class NormalModeEntryTests(unittest.TestCase):
    def test_insert_keys(self) -> None:
        for key in ("i", "a"):
            with self.subTest(key=key):
                controller = ModeController()
                self.assertEqual(controller.feed(key), KeyResult("insert"))
                self.assertEqual(controller.mode, Mode.INSERT)

    def test_insert_key_passes_count_and_resets_it(self) -> None:
        controller = ModeController()
        self.assertEqual(_feed_keys(controller, ["3", "i"]), KeyResult("insert", count=3))
        self.assertEqual(controller.mode, Mode.INSERT)
        self.assertEqual(controller.pending_count, 0)

    def test_command_key(self) -> None:
        controller = ModeController()
        self.assertEqual(controller.feed(":"), KeyResult("command"))
        self.assertEqual(controller.mode, Mode.COMMAND)

    def test_search_keys(self) -> None:
        forward = ModeController()
        self.assertEqual(forward.feed("/"), KeyResult("search_forward"))
        self.assertEqual(forward.mode, Mode.SEARCH)
        backward = ModeController()
        self.assertEqual(backward.feed("?"), KeyResult("search_backward"))
        self.assertEqual(backward.mode, Mode.SEARCH)
        self.assertEqual(backward.feed("escape"), KeyResult("cancel"))
        self.assertEqual(backward.mode, Mode.NORMAL)

    def test_search_next_and_prev_stay_in_normal(self) -> None:
        controller = ModeController()
        self.assertEqual(controller.feed("n"), KeyResult("search_next"))
        self.assertEqual(controller.feed("N"), KeyResult("search_prev"))
        self.assertEqual(controller.mode, Mode.NORMAL)

    def test_visual_key(self) -> None:
        controller = ModeController()
        self.assertEqual(controller.feed("v"), KeyResult("visual"))
        self.assertEqual(controller.mode, Mode.VISUAL)
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.pending_count, 0)

    def test_yank_activate_help_stop(self) -> None:
        cases = {
            "y": "yank",
            "enter": "activate",
            "f1": "help",
            "ctrl+c": "stop",
        }
        for key, action in cases.items():
            with self.subTest(key=key):
                controller = ModeController()
                self.assertEqual(controller.feed(key), KeyResult(action))
                self.assertEqual(controller.mode, Mode.NORMAL)

    def test_ctrl_c_stops_even_with_pending_count(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("3"))
        self.assertEqual(controller.feed("ctrl+c"), KeyResult("stop"))
        self.assertEqual(controller.pending_count, 0)
        self.assertEqual(controller.mode, Mode.NORMAL)

    def test_ctrl_c_stops_even_with_pending_prefix(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("g"))
        self.assertEqual(controller.feed("ctrl+c"), KeyResult("stop"))
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.mode, Mode.NORMAL)


class NormalUnboundKeyTests(unittest.TestCase):
    def test_space_is_unbound(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("space"))
        self.assertEqual(controller.mode, Mode.NORMAL)
        self.assertIsNone(controller.pending)

    def test_bare_q_does_not_quit(self) -> None:
        for key in ("q", "Q"):
            with self.subTest(key=key):
                controller = ModeController()
                self.assertIsNone(controller.feed(key))
                self.assertEqual(controller.mode, Mode.NORMAL)
                self.assertEqual(controller.pending_count, 0)

    def test_tab_backspace_and_unknown_keys_are_unbound(self) -> None:
        keys = [
            "tab",
            "shift+tab",
            "backspace",
            "ctrl+x",
            "f2",
            "home",
            "x",
            "z",
            "ctrl+space",
            " ",
        ]
        for key in keys:
            with self.subTest(key=key):
                controller = ModeController()
                self.assertIsNone(controller.feed(key))
                self.assertEqual(controller.mode, Mode.NORMAL)
                self.assertIsNone(controller.pending)
                self.assertEqual(controller.pending_count, 0)

    def test_unbound_key_clears_pending_count(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("3"))
        self.assertIsNone(controller.feed("space"))
        self.assertEqual(controller.pending_count, 0)
        self.assertEqual(controller.feed("j"), KeyResult("move_down"))

    def test_escape_and_ctrl_bracket_are_noops_in_normal(self) -> None:
        for key in ("escape", "esc", "ctrl+["):
            with self.subTest(key=key):
                controller = ModeController()
                self.assertIsNone(controller.feed(key))
                self.assertEqual(controller.mode, Mode.NORMAL)

    def test_empty_key_is_ignored(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed(""))
        self.assertEqual(controller.mode, Mode.NORMAL)


class GPrefixTests(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = ModeController()

    def test_bracket_keys_switch_tabs(self) -> None:
        self.assertEqual(self.controller.feed("]"), KeyResult("tab_next"))
        self.assertEqual(self.controller.feed("["), KeyResult("tab_prev"))
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.pending_count, 0)

    def test_counted_bracket_keys_pass_count(self) -> None:
        self.assertEqual(
            _feed_keys(self.controller, ["2", "]"]),
            KeyResult("tab_next", count=2),
        )
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(
            _feed_keys(self.controller, ["3", "["]),
            KeyResult("tab_prev", count=3),
        )
        self.assertEqual(self.controller.pending_count, 0)

    def test_gt_and_gT_are_removed(self) -> None:
        self.assertIsNone(self.controller.feed("g"))
        self.assertIsNone(self.controller.feed("t"))
        self.assertIsNone(self.controller.pending)
        controller = ModeController()
        self.assertIsNone(controller.feed("g"))
        self.assertIsNone(controller.feed("T"))
        self.assertIsNone(controller.pending)

    def test_g_escape_cancels_prefix(self) -> None:
        self.assertIsNone(self.controller.feed("g"))
        self.assertEqual(self.controller.pending, "g")
        self.assertIsNone(self.controller.feed("escape"))
        self.assertIsNone(self.controller.pending)
        self.assertIsNone(self.controller.feed("t"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_g_ctrl_bracket_cancels_prefix(self) -> None:
        self.assertIsNone(self.controller.feed("g"))
        self.assertIsNone(self.controller.feed("ctrl+["))
        self.assertIsNone(self.controller.pending)
        self.assertIsNone(self.controller.feed("t"))

    def test_g_invalid_continuation_cancels_prefix_and_count(self) -> None:
        self.assertEqual(_feed_keys(self.controller, ["2", "g", "j"]), None)
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down"))

    def test_g_then_digit_cancels_prefix(self) -> None:
        self.assertEqual(_feed_keys(self.controller, ["g", "3"]), None)
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down"))

    def test_g_then_mode_key_does_not_change_mode(self) -> None:
        self.assertIsNone(self.controller.feed("g"))
        self.assertIsNone(self.controller.feed("i"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)
        self.assertIsNone(self.controller.pending)


class WindowPrefixTests(unittest.TestCase):
    def test_all_window_targets(self) -> None:
        for letter in "hjklwo":
            with self.subTest(letter=letter):
                controller = ModeController()
                self.assertIsNone(controller.feed("ctrl+w"))
                self.assertEqual(controller.pending, "ctrl+w")
                self.assertEqual(controller.feed(letter), KeyResult("window", argument=letter))
                self.assertIsNone(controller.pending)
                self.assertEqual(controller.mode, Mode.NORMAL)

    def test_window_prefix_with_count(self) -> None:
        controller = ModeController()
        self.assertEqual(
            _feed_keys(controller, ["2", "ctrl+w", "j"]),
            KeyResult("window", count=2, argument="j"),
        )
        self.assertEqual(controller.pending_count, 0)

    def test_window_prefix_escape_cancels(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("ctrl+w"))
        self.assertIsNone(controller.feed("escape"))
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.pending_count, 0)
        self.assertIsNone(controller.feed("h"))

    def test_window_prefix_ctrl_bracket_cancels(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("ctrl+w"))
        self.assertIsNone(controller.feed("ctrl+["))
        self.assertIsNone(controller.pending)
        self.assertIsNone(controller.feed("h"))

    def test_window_prefix_invalid_target_cancels(self) -> None:
        controller = ModeController()
        self.assertEqual(_feed_keys(controller, ["ctrl+w", "x"]), None)
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.feed("j"), KeyResult("move_down"))

    def test_window_prefix_does_not_repeat_itself(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("ctrl+w"))
        self.assertIsNone(controller.feed("ctrl+w"))
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.feed("j"), KeyResult("move_down"))

    def test_window_prefix_invalid_target_clears_count(self) -> None:
        controller = ModeController()
        self.assertEqual(_feed_keys(controller, ["3", "ctrl+w", "x"]), None)
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.pending_count, 0)
        self.assertEqual(controller.feed("j"), KeyResult("move_down"))


class VisualModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = ModeController()
        self.controller.enter_visual()

    def test_enter_visual_helper(self) -> None:
        self.assertEqual(self.controller.mode, Mode.VISUAL)

    def test_visual_movements_keep_mode(self) -> None:
        cases = {
            "j": "move_down",
            "down": "move_down",
            "k": "move_up",
            "up": "move_up",
            "ctrl+d": "half_down",
            "ctrl+u": "half_up",
            "ctrl+f": "page_down",
            "ctrl+b": "page_up",
            "G": "move_bottom",
        }
        for key, action in cases.items():
            with self.subTest(key=key):
                controller = ModeController()
                controller.enter_visual()
                self.assertEqual(controller.feed(key), KeyResult(action))
                self.assertEqual(controller.mode, Mode.VISUAL)

    def test_visual_gg_and_count(self) -> None:
        self.assertEqual(_feed_keys(self.controller, ["g", "g"]), KeyResult("move_top"))
        self.assertEqual(self.controller.mode, Mode.VISUAL)
        self.assertEqual(_feed_keys(self.controller, ["4", "j"]), KeyResult("move_down", count=4))
        self.assertEqual(self.controller.mode, Mode.VISUAL)
        self.assertEqual(self.controller.pending_count, 0)

    def test_visual_yank(self) -> None:
        self.assertEqual(self.controller.feed("y"), KeyResult("yank"))
        self.assertEqual(self.controller.mode, Mode.VISUAL)
        self.assertEqual(_feed_keys(self.controller, ["2", "y"]), KeyResult("yank", count=2))
        self.assertEqual(self.controller.mode, Mode.VISUAL)
        self.assertEqual(self.controller.pending_count, 0)

    def test_visual_v_exits(self) -> None:
        self.assertEqual(self.controller.feed("v"), KeyResult("exit_visual"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_visual_escape_exits(self) -> None:
        self.assertEqual(self.controller.feed("escape"), KeyResult("exit_visual"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_visual_ctrl_bracket_exits(self) -> None:
        self.assertEqual(self.controller.feed("ctrl+["), KeyResult("exit_visual"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_visual_escape_cancels_pending_prefix_before_exiting(self) -> None:
        self.assertIsNone(self.controller.feed("g"))
        self.assertIsNone(self.controller.feed("escape"))
        self.assertEqual(self.controller.mode, Mode.VISUAL)
        self.assertIsNone(self.controller.pending)
        self.assertEqual(self.controller.feed("escape"), KeyResult("exit_visual"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_visual_escape_cancels_count_before_exiting(self) -> None:
        self.assertIsNone(self.controller.feed("3"))
        self.assertIsNone(self.controller.feed("escape"))
        self.assertEqual(self.controller.mode, Mode.VISUAL)
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("v"), KeyResult("exit_visual"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_visual_unbound_keys_stay_in_visual(self) -> None:
        keys = [
            "i",
            "a",
            "enter",
            "q",
            "f1",
            "ctrl+c",
            "space",
            "tab",
            "shift+tab",
            "backspace",
            ":",
            "/",
            "?",
            "ctrl+w",
        ]
        for key in keys:
            with self.subTest(key=key):
                controller = ModeController()
                controller.enter_visual()
                self.assertIsNone(controller.feed(key))
                self.assertEqual(controller.mode, Mode.VISUAL)
                self.assertIsNone(controller.pending)
                self.assertEqual(controller.pending_count, 0)

    def test_visual_g_invalid_continuation(self) -> None:
        self.assertIsNone(self.controller.feed("g"))
        self.assertIsNone(self.controller.feed("t"))
        self.assertEqual(self.controller.mode, Mode.VISUAL)
        self.assertIsNone(self.controller.pending)

    def test_visual_leading_zero_is_unbound(self) -> None:
        self.assertIsNone(self.controller.feed("0"))
        self.assertEqual(self.controller.pending_count, 0)
        self.assertEqual(self.controller.feed("j"), KeyResult("move_down"))


class InsertModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.controller = ModeController()
        self.controller.enter_insert()

    def test_enter_insert_helper(self) -> None:
        self.assertEqual(self.controller.mode, Mode.INSERT)

    def test_escape_exits_insert(self) -> None:
        self.assertEqual(self.controller.feed("escape"), KeyResult("exit_insert"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_ctrl_bracket_exits_insert(self) -> None:
        self.assertEqual(self.controller.feed("ctrl+["), KeyResult("exit_insert"))
        self.assertEqual(self.controller.mode, Mode.NORMAL)

    def test_other_keys_are_ignored(self) -> None:
        keys = [
            "a",
            "i",
            "j",
            "q",
            ":",
            "/",
            "?",
            "中",
            "0",
            "3",
            "space",
            "enter",
            "backspace",
            "tab",
            "shift+tab",
            "ctrl+d",
            "ctrl+u",
            "ctrl+c",
            "ctrl+w",
            "f1",
        ]
        for key in keys:
            with self.subTest(key=key):
                self.assertIsNone(self.controller.feed(key))
                self.assertEqual(self.controller.mode, Mode.INSERT)
                self.assertIsNone(self.controller.pending)
                self.assertEqual(self.controller.pending_count, 0)

    def test_escape_round_trip_from_normal(self) -> None:
        controller = ModeController()
        self.assertEqual(controller.feed("i"), KeyResult("insert"))
        for key in ("h", "e", "l", "l", "o", "space"):
            self.assertIsNone(controller.feed(key))
        self.assertEqual(controller.feed("escape"), KeyResult("exit_insert"))
        self.assertEqual(controller.mode, Mode.NORMAL)
        self.assertEqual(controller.feed("j"), KeyResult("move_down"))

    def test_enter_insert_clears_pending_state(self) -> None:
        controller = ModeController()
        self.assertIsNone(controller.feed("3"))
        self.assertIsNone(controller.feed("g"))
        controller.enter_insert()
        self.assertIsNone(controller.pending)
        self.assertEqual(controller.pending_count, 0)
        self.assertEqual(controller.mode, Mode.INSERT)
        self.assertEqual(controller.feed("escape"), KeyResult("exit_insert"))
        self.assertEqual(controller.feed("j"), KeyResult("move_down"))


class CancelableModeTests(unittest.TestCase):
    MODE_CASES = (
        ("enter_command", Mode.COMMAND),
        ("enter_search", Mode.SEARCH),
        ("enter_overlay", Mode.OVERLAY),
    )

    def test_enter_helpers(self) -> None:
        for helper, expected in self.MODE_CASES:
            with self.subTest(helper=helper):
                controller = ModeController()
                getattr(controller, helper)()
                self.assertEqual(controller.mode, expected)

    def test_escape_cancels_to_normal(self) -> None:
        for helper, _expected in self.MODE_CASES:
            with self.subTest(helper=helper):
                controller = ModeController()
                getattr(controller, helper)()
                self.assertEqual(controller.feed("escape"), KeyResult("cancel"))
                self.assertEqual(controller.mode, Mode.NORMAL)

    def test_ctrl_bracket_cancels_to_normal(self) -> None:
        for helper, _expected in self.MODE_CASES:
            with self.subTest(helper=helper):
                controller = ModeController()
                getattr(controller, helper)()
                self.assertEqual(controller.feed("ctrl+["), KeyResult("cancel"))
                self.assertEqual(controller.mode, Mode.NORMAL)

    def test_other_keys_are_ignored(self) -> None:
        keys = [
            "a",
            "i",
            "j",
            "q",
            ":",
            "/",
            "?",
            "中",
            "0",
            "3",
            "space",
            "enter",
            "backspace",
            "tab",
            "shift+tab",
            "ctrl+d",
            "ctrl+c",
            "ctrl+w",
            "f1",
        ]
        for helper, expected in self.MODE_CASES:
            for key in keys:
                with self.subTest(helper=helper, key=key):
                    controller = ModeController()
                    getattr(controller, helper)()
                    self.assertIsNone(controller.feed(key))
                    self.assertEqual(controller.mode, expected)
                    self.assertIsNone(controller.pending)
                    self.assertEqual(controller.pending_count, 0)
                    self.assertEqual(controller.feed("escape"), KeyResult("cancel"))
                    self.assertEqual(controller.mode, Mode.NORMAL)

    def test_key_entry_paths_cancel_cleanly(self) -> None:
        cases = {
            ":": Mode.COMMAND,
            "/": Mode.SEARCH,
            "?": Mode.SEARCH,
        }
        for key, expected in cases.items():
            with self.subTest(key=key):
                controller = ModeController()
                self.assertIsNotNone(controller.feed(key))
                self.assertEqual(controller.mode, expected)
                self.assertEqual(controller.feed("escape"), KeyResult("cancel"))
                self.assertEqual(controller.mode, Mode.NORMAL)

    def test_enter_helpers_clear_pending_and_count(self) -> None:
        for helper, expected in self.MODE_CASES:
            with self.subTest(helper=helper):
                controller = ModeController()
                self.assertIsNone(controller.feed("3"))
                self.assertIsNone(controller.feed("g"))
                getattr(controller, helper)()
                self.assertEqual(controller.mode, expected)
                self.assertIsNone(controller.pending)
                self.assertEqual(controller.pending_count, 0)
                self.assertEqual(controller.feed("escape"), KeyResult("cancel"))
                self.assertEqual(controller.feed("j"), KeyResult("move_down"))

    def test_overlay_escape_returns_to_normal_bindings(self) -> None:
        controller = ModeController()
        controller.enter_overlay()
        self.assertEqual(controller.feed("escape"), KeyResult("cancel"))
        self.assertEqual(controller.feed("j"), KeyResult("move_down"))
        self.assertEqual(controller.feed(":"), KeyResult("command"))
        self.assertEqual(controller.mode, Mode.COMMAND)


class ModeIsolationTests(unittest.TestCase):
    def test_mode_module_is_framework_free(self) -> None:
        source = pathlib.Path(mode_module.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, "mode.py must not use relative imports")
                if node.module:
                    imported.add(node.module)
        roots = {name.split(".")[0] for name in imported}
        self.assertLessEqual(roots, {"__future__", "dataclasses", "enum", "typing"})
        for forbidden in ("textual", "rich"):
            self.assertNotIn(forbidden, roots)


if __name__ == "__main__":
    unittest.main()
