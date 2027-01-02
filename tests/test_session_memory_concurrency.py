"""Concurrency regression coverage for SessionMemoryStore snapshots and handoffs."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest

from angelus.lock_pool import PooledLock
from angelus.modules.session_memory_module import store as store_module
from angelus.modules.session_memory_module.store import (
    SessionMemoryError,
    SessionMemoryStore,
)
from angelus.modules.settings_module.json_store import (
    document_write_lock,
    read_json,
    write_json,
)


def _make_state_root(directory: str) -> Path:
    """Create one Session memory root under a throwaway state directory."""
    state_root = Path(directory) / "state"
    (state_root / "sessions" / "demo").mkdir(parents=True)
    return state_root


class SessionMemoryConcurrencyTests(unittest.TestCase):
    def test_concurrent_snapshots_get_distinct_generations(self) -> None:
        with TemporaryDirectory() as directory:
            state_root = _make_state_root(directory)
            store = SessionMemoryStore(state_root, lambda _session_id: None)
            barrier = threading.Barrier(2)

            def snapshot(_: int) -> int:
                barrier.wait(2)
                return int(store.snapshot("demo")["generation"])

            with ThreadPoolExecutor(max_workers=2) as pool:
                generations = sorted(pool.map(snapshot, range(2)))

            self.assertEqual([1, 2], generations)
            self.assertEqual(2, store.manifest("demo")["generation"])

    def test_manifest_writes_are_covered_only_by_the_pointer_writer_lock(self) -> None:
        """Both manifest writes run inside the pointer's leaf writer lock.

        The lock is a leaf: the store keeps no state lock that could nest
        around it, so ``write_json``'s fsync is never covered by store state.
        """
        with TemporaryDirectory() as directory:
            state_root = _make_state_root(directory)
            store = SessionMemoryStore(state_root, lambda _session_id: None)
            pointer = state_root / "sessions" / "demo" / "memory-manifest.json"
            covered: list[bool] = []
            original = store_module.write_json

            def spy(path: Path, value: object) -> None:
                covered.append(document_write_lock(pointer)._is_owned())
                original(Path(path), value)

            store_module.write_json = spy
            try:
                manifest = store.snapshot("demo")
            finally:
                store_module.write_json = original

            self.assertEqual(2, len(covered), "a snapshot publishes both manifest documents")
            self.assertTrue(
                all(covered),
                "every manifest write must happen while the pointer's writer leaf "
                "lock is owned, so the two writes stay indivisible",
            )
            self.assertEqual(1, manifest["generation"])
            self.assertFalse(
                hasattr(store_module, "_SESSION_LOCKS"),
                "SessionMemoryStore must not keep a state-lock pool: writes serialize "
                "on the json_store writer leaf lock, so no state lock can nest around it",
            )
            self.assertEqual(
                [],
                [
                    name
                    for name, value in vars(store).items()
                    if isinstance(value, PooledLock)
                ],
                "the store itself must not hold a state lock",
            )

    def test_snapshot_waits_for_a_foreign_holder_of_the_pointer_writer_lock(self) -> None:
        """A snapshot blocks while another json_store writer owns the pointer.

        This is what makes the read-modify-write cycle safe against any other
        writer of the same document: the snapshot cannot read the pointer,
        compute a generation and publish while a competing update is in flight.
        """
        with TemporaryDirectory() as directory:
            state_root = _make_state_root(directory)
            store = SessionMemoryStore(state_root, lambda _session_id: None)
            pointer = state_root / "sessions" / "demo" / "memory-manifest.json"
            results: list[object] = []

            def snapshot() -> None:
                try:
                    results.append(store.snapshot("demo"))
                except BaseException as exc:  # pragma: no cover - failure evidence
                    results.append(exc)

            with document_write_lock(pointer):
                worker = threading.Thread(target=snapshot)
                worker.start()
                worker.join(0.3)
                self.assertTrue(
                    worker.is_alive(),
                    "snapshot published while another writer held the pointer's "
                    "writer lock; its read-modify-write is not covered by that lock",
                )
            worker.join(30)
            self.assertFalse(worker.is_alive())
            self.assertEqual(1, len(results))
            manifest = results[0]
            self.assertIsInstance(manifest, dict)
            self.assertEqual(1, manifest["generation"])

    def test_snapshot_serializes_with_another_writer_of_the_pointer_document(self) -> None:
        """A competing json_store writer of the pointer must not lose updates.

        The competing writer holds the pointer's writer lock across a slow
        read-modify-write of that document while snapshots run.  With one
        shared key the pointer's generation never regresses and no generation
        is published twice; without it a stale write regresses the pointer and
        the next snapshot re-allocates a generation.
        """
        with TemporaryDirectory() as directory:
            state_root = _make_state_root(directory)
            store = SessionMemoryStore(state_root, lambda _session_id: None)
            pointer = state_root / "sessions" / "demo" / "memory-manifest.json"
            observed: list[int] = []
            stop = threading.Event()

            def competing_writer() -> None:
                while not stop.is_set():
                    with document_write_lock(pointer):
                        document = read_json(pointer, {})
                        current = (
                            int(document.get("generation", 0))
                            if isinstance(document, dict)
                            else 0
                        )
                        observed.append(current)
                        # A deliberately slow read-modify-write: holding the leaf
                        # lock across the pause is what keeps this update from
                        # being lost to a snapshot that read the same generation.
                        time.sleep(0.002)
                        base = document if isinstance(document, dict) else {}
                        write_json(pointer, {**base, "probe": len(observed)})

            worker = threading.Thread(target=competing_writer)
            worker.start()
            try:
                generations = [
                    int(store.snapshot("demo")["generation"]) for _ in range(20)
                ]
            finally:
                stop.set()
                worker.join(30)

            self.assertFalse(worker.is_alive())
            self.assertEqual(list(range(1, 21)), generations)
            self.assertEqual(20, store.manifest("demo")["generation"])
            self.assertEqual(
                sorted(observed),
                observed,
                "the pointer's generation regressed: a competing writer's update "
                "was overwritten by a snapshot that read an older generation",
            )

    def test_handoff_creation_waits_for_its_document_writer_lock(self) -> None:
        """The handoff existence check and its publish share one writer lock."""
        with TemporaryDirectory() as directory:
            state_root = _make_state_root(directory)
            store = SessionMemoryStore(state_root, lambda _session_id: None)
            path = state_root / "sessions" / "demo" / "handoffs" / "demo-handoff.json"
            results: list[object] = []

            def create() -> None:
                try:
                    results.append(
                        store.create_handoff("demo", {"handoff_id": "demo-handoff"})
                    )
                except BaseException as exc:  # pragma: no cover - failure evidence
                    results.append(exc)

            with document_write_lock(path):
                worker = threading.Thread(target=create)
                worker.start()
                worker.join(0.3)
                self.assertTrue(
                    worker.is_alive(),
                    "handoff published while another writer held its document lock; "
                    "the existence check and the write are not indivisible",
                )
            worker.join(30)
            self.assertFalse(worker.is_alive())
            self.assertEqual(1, len(results))
            self.assertIsInstance(results[0], dict)
            self.assertTrue(path.is_file())

    def test_handoff_stays_immutable_under_concurrent_creators(self) -> None:
        """Exactly one concurrent creator of one handoff id wins."""
        with TemporaryDirectory() as directory:
            state_root = _make_state_root(directory)
            store = SessionMemoryStore(state_root, lambda _session_id: None)
            barrier = threading.Barrier(4)

            def create(title: str) -> object:
                barrier.wait(30)
                try:
                    return store.create_handoff(
                        "demo", {"handoff_id": "shared", "title": title}
                    )
                except SessionMemoryError as exc:
                    return exc

            with ThreadPoolExecutor(max_workers=4) as pool:
                outcomes = list(pool.map(create, ["a", "b", "c", "d"]))

            created = [item for item in outcomes if isinstance(item, dict)]
            rejected = [
                item for item in outcomes if isinstance(item, SessionMemoryError)
            ]
            self.assertEqual(1, len(created))
            self.assertEqual(3, len(rejected))
            for outcome in rejected:
                self.assertIn("immutable", str(outcome))
            stored = store.read_handoff("demo", "shared")
            self.assertEqual(created[0]["title"], stored["title"])
            self.assertEqual(created[0], stored)


if __name__ == "__main__":
    unittest.main()
