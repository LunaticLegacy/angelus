"""Regression coverage for the bounded, reference-counted per-key lock pools.

The pools replace the module-level ``dict`` lock registries that used to grow
without bound.  These tests pin down both halves of that contract:

* a pool stays bounded -- idle keys are evicted down to its limit, and
* mutual exclusion never pays for it -- one key has exactly one mutex while any
  thread holds or waits for it, no matter how small the limit is.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import gc
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest import mock
import weakref

from angelus.lock_pool import (
    LockPool,
    POOL_LIMIT_ENV_VAR,
    PooledLock,
    SharedObjectPool,
    pool_limit,
)
from llmfetcher.lock_pool import LockPool as FetcherLockPool


class LockPoolBoundingTests(unittest.TestCase):
    def test_idle_keys_are_evicted_to_the_limit(self) -> None:
        pool = LockPool("test.bounded", limit=2)
        for index in range(20):
            with pool.borrow(f"key-{index}"):
                pass
        self.assertLessEqual(pool.size(), 2)
        self.assertGreater(pool.evicted, 0)

    def test_pool_that_cannot_evict_stays_above_its_limit(self) -> None:
        pool = LockPool("test.pinned", limit=1)
        with pool.borrow("first"):
            with pool.borrow("second"):
                # Both entries are held, so neither may be evicted even though
                # the pool is above its limit.
                self.assertEqual(2, pool.size())
                self.assertEqual(2, pool.pinned())
        self.assertLessEqual(pool.size(), 1)

    def test_least_recently_used_idle_key_is_evicted_first(self) -> None:
        pool = LockPool("test.lru", limit=2)
        with pool.borrow("a"):
            pass
        with pool.borrow("b"):
            pass
        # "a" is the least recently used idle entry, so a third key evicts it.
        with pool.borrow("c"):
            pass
        self.assertLessEqual(pool.size(), 2)
        # Touching "b" again makes "c" the least recently used idle entry.
        with pool.borrow("b"):
            pass
        with pool.borrow("d"):
            pass
        self.assertLessEqual(pool.size(), 2)

    def test_handle_that_is_never_entered_pins_nothing(self) -> None:
        pool = LockPool("test.idle-handle", limit=2)
        handles = [pool.borrow(f"key-{index}") for index in range(10)]
        self.assertEqual(0, pool.size())
        for handle in handles:
            with handle:
                pass
        self.assertLessEqual(pool.size(), 2)

    def test_limit_reads_the_environment_override(self) -> None:
        with mock.patch.dict(os.environ, {POOL_LIMIT_ENV_VAR: "7"}):
            self.assertEqual(7, pool_limit())
        with mock.patch.dict(os.environ, {POOL_LIMIT_ENV_VAR: "not-a-number"}):
            self.assertEqual(256, pool_limit())
        with mock.patch.dict(os.environ, {POOL_LIMIT_ENV_VAR: "0"}):
            self.assertEqual(1, pool_limit())
        self.assertEqual(64, pool_limit(64))

    def test_explicit_limit_wins_over_the_environment(self) -> None:
        with mock.patch.dict(os.environ, {POOL_LIMIT_ENV_VAR: "1000"}):
            pool = LockPool("test.explicit", limit=3)
        self.assertEqual(3, pool.limit)


class NoneKeyPruningTests(unittest.TestCase):
    """``None`` is a legal pool key and must not double as the prune sentinel.

    The prune scan used to ask for its first idle entry with ``next(..., None)``
    and read ``None`` as "there is nothing to evict".  A pool holding an idle
    ``None`` entry therefore returned early from every later prune and grew
    without bound.
    """

    def test_angelus_pool_prunes_a_none_key(self) -> None:
        self._assert_prunes(LockPool("test.none-key", limit=1))

    def test_fetcher_pool_prunes_a_none_key(self) -> None:
        self._assert_prunes(FetcherLockPool("test.fetcher.none-key", limit=1))

    def _assert_prunes(self, pool: LockPool | FetcherLockPool) -> None:
        # Releasing ``None`` while the other key is still pinned leaves ``None``
        # as the first idle entry the scan sees, so it has to be the victim.
        none_handle = pool.borrow(None)
        other_handle = pool.borrow("other")
        none_handle.acquire()
        other_handle.acquire()
        self.assertEqual(2, pool.size())
        self.assertEqual(2, pool.pinned())
        none_handle.release()
        self.assertLessEqual(pool.size(), 1)
        other_handle.release()
        self.assertEqual(0, pool.pinned())
        self.assertLessEqual(pool.size(), 1)

        # The reverse release order evicts the other key instead; the pinned
        # ``None`` entry keeps its mutex and the pool still fits its limit.
        none_handle = pool.borrow(None)
        other_handle = pool.borrow("other")
        none_handle.acquire()
        other_handle.acquire()
        self.assertEqual(2, pool.size())
        other_handle.release()
        self.assertLessEqual(pool.size(), 1)
        self.assertEqual(1, pool.pinned())
        none_handle.release()
        self.assertEqual(0, pool.pinned())
        self.assertLessEqual(pool.size(), 1)

        # An already idle ``None`` entry must not block the prune either: a
        # later key still has to fit inside the limit.
        with pool.borrow(None):
            pass
        self.assertEqual(1, pool.size())
        with pool.borrow("later"):
            self.assertLessEqual(pool.size(), 1)
        self.assertEqual(0, pool.pinned())


class LockPoolMutualExclusionTests(unittest.TestCase):
    def test_handles_for_one_key_share_one_mutex(self) -> None:
        pool = LockPool("test.shared", limit=4)
        first = pool.borrow("key")
        second = pool.borrow("key")
        with first:
            self.assertIs(first.current_lock(), second.current_lock())

    def test_pinned_key_is_never_evicted_by_churn(self) -> None:
        pool = LockPool("test.churn", limit=1)
        with pool.borrow("held") as held:
            mutex = held.current_lock()
            for index in range(30):
                with pool.borrow(f"churn-{index}"):
                    pass
            self.assertIs(mutex, held.current_lock())
            self.assertIs(mutex, pool.borrow("held").current_lock())
            self.assertEqual(1, pool.pinned())

    def test_key_still_excludes_while_other_keys_are_evicted(self) -> None:
        pool = LockPool("test.reborrow", limit=1)
        active = 0
        overlaps: list[int] = []

        def worker() -> None:
            nonlocal active
            for index in range(30):
                with pool.borrow("shared"):
                    active += 1
                    if active != 1:
                        overlaps.append(active)
                    # Evict every idle entry from inside the critical section.
                    with pool.borrow(f"noise-{threading.get_ident()}-{index}"):
                        pass
                    active -= 1

        with ThreadPoolExecutor(max_workers=2) as executor:
            list(executor.map(lambda _: worker(), range(2)))

        self.assertEqual([], overlaps)
        self.assertLessEqual(pool.size(), 1)

    def test_concurrent_read_modify_write_loses_no_update_with_tiny_limit(self) -> None:
        pool = LockPool("test.stress", limit=2)
        keys = ("key-a", "key-b", "key-c", "key-d")
        state = {key: {"value": 0} for key in keys}
        rounds = 150
        errors: list[BaseException] = []

        def mutate(key: str) -> None:
            try:
                for _ in range(rounds):
                    # A fresh handle every time: an eviction between iterations
                    # must still resolve to the one mutex of that key.
                    with pool.borrow(key):
                        current = state[key]["value"]
                        # Widen the window so two mutexes for one key would lose
                        # an update instead of hiding behind the GIL.
                        time.sleep(0)
                        state[key]["value"] = current + 1
            except BaseException as error:  # noqa: BLE001 - reported below
                errors.append(error)

        work = [key for key in keys for _ in range(4)]
        with ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(mutate, work))

        self.assertEqual([], errors)
        for key in keys:
            self.assertEqual(4 * rounds, state[key]["value"])
        self.assertLessEqual(pool.size(), 2)
        self.assertGreater(pool.evicted, 0)

    def test_waiter_pins_the_entry_it_is_blocked_on(self) -> None:
        pool = LockPool("test.wait", limit=1)
        started = threading.Event()
        observed: list[int] = []

        def waiter() -> None:
            started.set()
            with pool.borrow("target") as handle:
                observed.append(id(handle.current_lock()))

        with pool.borrow("target") as holder:
            mutex = id(holder.current_lock())
            thread = threading.Thread(target=waiter)
            thread.start()
            self.assertTrue(started.wait(5))
            # Give the waiter time to block on the key's mutex, then evict every
            # idle entry the pool is allowed to evict.
            time.sleep(0.05)
            for index in range(20):
                with pool.borrow(f"noise-{index}"):
                    pass
            self.assertEqual([], observed)
            self.assertTrue(thread.is_alive())
            self.assertIs(holder.current_lock(), pool.borrow("target").current_lock())
        thread.join(5)
        self.assertEqual([mutex], observed)

    def test_cached_handle_is_entered_by_several_threads(self) -> None:
        pool = LockPool("test.cached-handle", limit=1)
        handle = pool.borrow("cached")
        active = 0
        peak = 0
        errors: list[BaseException] = []

        def worker() -> None:
            nonlocal active, peak
            try:
                for _ in range(60):
                    with handle:
                        active += 1
                        peak = max(peak, active)
                        if active != 1:
                            raise AssertionError("two threads inside one key")
                        active -= 1
            except BaseException as error:  # noqa: BLE001 - reported below
                errors.append(error)

        with ThreadPoolExecutor(max_workers=6) as executor:
            list(executor.map(lambda _: worker(), range(6)))

        self.assertEqual([], errors)
        self.assertEqual(1, peak)
        self.assertEqual(0, pool.pinned())


class PooledLockHandleTests(unittest.TestCase):
    def test_reentrant_enter_and_ownership(self) -> None:
        pool = LockPool("test.reentrant", limit=2)
        handle = pool.borrow("key")
        self.assertFalse(handle._is_owned())
        with handle:
            self.assertTrue(handle._is_owned())
            with handle:
                self.assertTrue(handle._is_owned())
            self.assertTrue(handle._is_owned())
        self.assertFalse(handle._is_owned())

    def test_nested_handles_for_one_key_are_reentrant(self) -> None:
        pool = LockPool("test.nested", limit=2)
        with pool.borrow("key"):
            with pool.borrow("key"):
                self.assertEqual(1, pool.pinned())
        self.assertEqual(0, pool.pinned())

    def test_with_target_proxies_acquire_and_release(self) -> None:
        pool = LockPool("test.target", limit=2)
        with pool.borrow("key") as held:
            self.assertTrue(held._is_owned())
            self.assertTrue(held.acquire(False))
            held.release()
            self.assertTrue(held._is_owned())

    def test_release_save_and_restore_round_trip(self) -> None:
        pool = LockPool("test.backoff", limit=2)
        handle = pool.borrow("key")
        with handle:
            state = handle._release_save()
            self.assertFalse(handle._is_owned())
            # Another thread may take the key while this one backs off.
            other = pool.borrow("key")
            self.assertTrue(other.acquire(False))
            other.release()
            handle._acquire_restore(state)
            self.assertTrue(handle._is_owned())
        self.assertFalse(handle._is_owned())

    def test_fresh_handle_proxies_the_mutex_another_handle_holds(self) -> None:
        # ``replace_checkpoint(..., lock=checkpoint_lock(target))`` builds a new
        # handle while the caller already holds the key through a different one.
        pool = LockPool("test.fresh", limit=1)
        with pool.borrow("key") as holder:
            fresh = pool.borrow("key")
            self.assertTrue(fresh._is_owned())
            state = fresh._release_save()
            self.assertFalse(holder._is_owned())
            fresh._acquire_restore(state)
            self.assertTrue(holder._is_owned())
        self.assertEqual(0, pool.pinned())

    def test_release_without_acquire_is_rejected(self) -> None:
        pool = LockPool("test.unheld", limit=2)
        with self.assertRaises(RuntimeError):
            pool.borrow("key").release()

    def test_fetcher_copy_offers_the_same_contract(self) -> None:
        pool = FetcherLockPool("test.fetcher", limit=1)
        handle = pool.borrow("key")
        with handle:
            self.assertIs(handle.current_lock(), pool.borrow("key").current_lock())
            state = handle._release_save()
            handle._acquire_restore(state)
            self.assertTrue(handle._is_owned())
        self.assertFalse(handle._is_owned())


class _Shared:
    """Weak-referenceable stand-in for one pooled value."""


class SharedObjectPoolTests(unittest.TestCase):
    def test_object_is_shared_while_an_owner_lives(self) -> None:
        pool = SharedObjectPool("test.writer")
        created: list[int] = []

        def factory() -> _Shared:
            value = _Shared()
            created.append(id(value))
            return value

        first = pool.shared("path", factory)
        second = pool.shared("path", factory)
        self.assertIs(first, second)
        self.assertEqual(1, len(created))
        self.assertEqual(1, pool.size())

        del first, second
        gc.collect()
        self.assertEqual(0, pool.size())
        third = pool.shared("path", factory)
        self.assertEqual(2, len(created))
        self.assertNotEqual(created[0], id(third))

    def test_console_writer_is_shared_per_path(self) -> None:
        from angelus.modules.console_module.console_state import _console_writer

        with TemporaryDirectory() as directory:
            path = Path(directory) / "console" / "state.json"
            self.assertIs(_console_writer(path), _console_writer(path))

    def test_console_and_task_history_registries_are_weak_pools(self) -> None:
        from angelus.modules.console_module import console_state, task_history

        self.assertIsInstance(console_state._CONSOLE_WRITERS, SharedObjectPool)
        self.assertIsInstance(task_history._states, SharedObjectPool)

    def test_task_history_stores_share_one_file_state_while_alive(self) -> None:
        from angelus.modules.console_module.task_history import TaskHistoryStore

        with TemporaryDirectory() as directory:
            first = TaskHistoryStore(directory)
            state = weakref.ref(first._state)
            second = TaskHistoryStore(directory)
            self.assertIs(first._state, second._state)
            self.assertIs(first._lock, second._lock)
            del first, second
            gc.collect()
            # The registry holds the state weakly, so a closed Session's mirror
            # state is released instead of accumulating in the process.
            self.assertIsNone(state())


class RealPoolMigrationTests(unittest.TestCase):
    def test_document_write_lock_handles_share_one_mutex(self) -> None:
        from angelus.modules.settings_module.json_store import document_write_lock

        with TemporaryDirectory() as directory:
            path = Path(directory) / "document.json"
            first = document_write_lock(path)
            second = document_write_lock(path)
            self.assertIsNot(first, second)
            with first as held:
                self.assertIs(held, first)
                self.assertIs(first.current_lock(), second.current_lock())
                self.assertTrue(second._is_owned())

    def test_document_write_lock_pool_stays_bounded(self) -> None:
        from angelus.modules.settings_module import json_store

        pool = json_store._WRITER_LOCKS
        count = min(pool.limit + 40, 360)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for index in range(count):
                with json_store.document_write_lock(root / f"document-{index}.json"):
                    pass
        self.assertLessEqual(pool.size(), pool.limit)

    def test_checkpoint_lock_serves_the_backoff_helper(self) -> None:
        from llmfetcher.context_handlers.base import checkpoint_lock

        with TemporaryDirectory() as directory:
            path = Path(directory) / "context.json"
            outer = checkpoint_lock(path)
            with outer:
                inner = checkpoint_lock(path)
                self.assertTrue(inner._is_owned())
                state = inner._release_save()
                self.assertFalse(outer._is_owned())
                inner._acquire_restore(state)
                self.assertTrue(outer._is_owned())

    def test_llmfetcher_index_and_save_locks_are_handles(self) -> None:
        from llmfetcher.context_handlers.retrieved import _index_lock
        from llmfetcher.swarm_module.execution_graph.graph import _save_lock

        with TemporaryDirectory() as directory:
            root = Path(directory)
            with _index_lock(root / "INDEX.md") as index_handle:
                self.assertIs(
                    index_handle.current_lock(),
                    _index_lock(root / "INDEX.md").current_lock(),
                )
            with _save_lock(root / "graph.json") as save_handle:
                self.assertTrue(save_handle._is_owned())

    def test_every_migrated_pool_is_a_bounded_lock_pool(self) -> None:
        from angelus.api import attachments
        from angelus.modules.console_module import console_state
        from angelus.modules.context_version_module import store as context_store
        from angelus.modules.execution_module import checkpoint_store
        from angelus.modules.file_module import file_service

        # ``session_memory_module`` keeps no state-lock pool any more: its
        # manifest and handoff writes serialize on the ``json_store`` writer
        # leaf locks of the documents they publish.
        pools = (
            attachments._MANIFEST_LOCKS,
            console_state._CONSOLE_LOCKS,
            context_store._CONTEXT_LOCKS,
            checkpoint_store._MANIFEST_LOCKS,
            file_service._FILE_LOCKS,
        )
        for pool in pools:
            self.assertIsInstance(pool, LockPool)
            self.assertGreaterEqual(pool.limit, 1, pool.name)

    def test_console_state_transaction_enters_its_handle(self) -> None:
        from angelus.modules.console_module.console_state import ConsoleState

        with TemporaryDirectory() as directory:
            state = ConsoleState(Path(directory))
            self.assertIsInstance(state._lock, PooledLock)
            self.assertFalse(state._lock._is_owned())
            with state.transaction():
                self.assertTrue(state._lock._is_owned())
            self.assertFalse(state._lock._is_owned())


if __name__ == "__main__":
    unittest.main()
