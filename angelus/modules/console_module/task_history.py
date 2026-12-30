"""Atomic durable TaskBus mirror; this store never schedules work."""
from itertools import count
from pathlib import Path
import json
import threading
from ...lock_pool import SharedObjectPool
from ..execution_module.checkpoint_store import _write_json_atomically


class _FileState:
    """Per-path state shared by every store instance for one mirror file.

    ``lock`` serializes reads and writes of the file; ``written`` records the
    ordinal of the newest snapshot already on disk so a slow capture cannot
    overwrite a newer one now that the supplier runs outside the lock.
    """

    # ``__weakref__`` lets the shared pool track this state weakly, so the
    # entry lives exactly as long as a store still owns it.
    __slots__ = ("lock", "written", "__weakref__")

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.written = 0


# One state per mirror file for as long as any store owns it.  The pool holds
# the state weakly, so a process that has seen many Sessions keeps no state for
# the ones it closed, while two live stores for one file still share one lock
# and one publication ordinal.
_states = SharedObjectPool[_FileState]("console_module.task_history")
# Monotonic capture ordinal; the order of a capture is decided before the
# supplier reads live state, so two concurrent captures stay comparable.
_tokens = count(1)

class TaskHistoryStore:
    def __init__(self, root):
        self.path = Path(root) / "task-history.json"
        key = str(self.path.resolve())
        self._state = _states.shared(key, _FileState)
        self._lock = self._state.lock

    def load(self):
        with self._lock:
            if not self.path.exists():
                return None
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if value.get("schema_version") != 1 or not isinstance(value.get("task_bus"), dict):
                raise ValueError("Unsupported task-history schema; source file preserved")
            return value["task_bus"]

    def capture(self, supplier):
        # ``supplier`` reads live TaskBus state owned by another lock, so it
        # must not run here: this lock only serializes one mirror file.
        token = next(_tokens)
        snapshot = supplier()
        payload = {"schema_version": 1, "task_bus": snapshot}
        with self._lock:
            if token <= self._state.written:
                # A later capture already reached the disk while this one was
                # still running; writing it now would regress the mirror.
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _write_json_atomically(self.path, payload)
            self._state.written = token
