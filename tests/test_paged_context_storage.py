"""Regression tests for bounded context checkpoint persistence."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from llmfetcher.context_handlers import is_sqlite_context_pointer
from llmfetcher.context_handlers.linear import ContextHandlerLinear, read_persisted_context_page


class _NoopCompactor:
    """Minimal compactor placeholder because this test does not compact."""


class PagedContextStorageTests(unittest.TestCase):
    """Verify the durable reader returns bounded newest-first windows."""

    def test_save_load_and_page_without_full_context(self) -> None:
        """Restore all active entries for model continuity, but page at most 200.

        Returns:
            ``None`` after asserting chronological pages and a SQLite pointer.
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "context.json"
            writer = ContextHandlerLinear(_NoopCompactor())
            for number in range(205):
                writer.add_user_message(f"message-{number}")
            self.assertTrue(writer.save(path))
            pointer = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(is_sqlite_context_pointer(pointer))
            reader = ContextHandlerLinear(_NoopCompactor())
            self.assertTrue(reader.load(path))
            self.assertEqual(205, len(reader.messages))
            newest, cursor, total = read_persisted_context_page(path)
            self.assertEqual(205, total)
            self.assertEqual(200, len(newest))
            self.assertEqual(6, newest[0].timeline)
            self.assertEqual(205, newest[-1].timeline)
            self.assertEqual(6, cursor)
            oldest, cursor, total = read_persisted_context_page(path, before_timeline=cursor)
            self.assertEqual(205, total)
            self.assertEqual([1, 2, 3, 4, 5], [entry.timeline for entry in oldest])
            self.assertIsNone(cursor)

    def test_history_page_includes_compacted_archive_but_agent_load_does_not(self) -> None:
        """Archived rounds remain pageable without becoming active context."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "context.json"
            writer = ContextHandlerLinear(_NoopCompactor())
            for number in range(205):
                writer.add_user_message(f"message-{number}")
            self.assertTrue(writer.save(path))

            writer.archive.extend(writer.messages)
            writer.messages.clear()
            self.assertTrue(writer.save(path))

            active, cursor, total = read_persisted_context_page(path)
            self.assertEqual(([], None, 0), (active, cursor, total))
            newest, cursor, total = read_persisted_context_page(path, include_archive=True)
            self.assertEqual(205, total)
            self.assertEqual(200, len(newest))
            self.assertEqual(6, newest[0].timeline)
            self.assertEqual(205, newest[-1].timeline)
            oldest, cursor, total = read_persisted_context_page(
                path, before_timeline=cursor, include_archive=True,
            )
            self.assertEqual(205, total)
            self.assertEqual([1, 2, 3, 4, 5], [entry.timeline for entry in oldest])
            self.assertIsNone(cursor)

            reader = ContextHandlerLinear(_NoopCompactor())
            self.assertTrue(reader.load(path))
            self.assertEqual([], reader.messages)
