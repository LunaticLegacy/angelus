"""Atomic durable TaskBus mirror; this store never schedules work."""
from pathlib import Path
import json
import threading
from ..execution_module.checkpoint_store import _write_json_atomically

_locks = {}
_guard = threading.Lock()

class TaskHistoryStore:
    def __init__(self, root):
        self.path = Path(root) / "task-history.json"
        with _guard:
            self._lock = _locks.setdefault(str(self.path.resolve()), threading.RLock())

    def load(self):
        with self._lock:
            if not self.path.exists():
                return None
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if value.get("schema_version") != 1 or not isinstance(value.get("task_bus"), dict):
                raise ValueError("Unsupported task-history schema; source file preserved")
            return value["task_bus"]

    def capture(self, supplier):
        with self._lock:
            snapshot = supplier()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _write_json_atomically(self.path, {"schema_version": 1, "task_bus": snapshot})
