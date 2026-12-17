"""Atomic live index defaults/overrides, independent from note access and pins."""
import json
import threading
from pathlib import Path
from ..execution_module.checkpoint_store import _write_json_atomically
from .store import NoteError, NoteStore

class NoteIndexPolicy:
    lock = threading.RLock()
    defaults = {"agent": True, "session": True, "global": False}

    def __init__(self, state_root, session_root, agent_name=None):
        self.global_path = Path(state_root)/"global"/"notes-index.json"
        self.agent_path = Path(session_root)/"agents"/NoteStore._agent_name(agent_name)/"notes-index.json" if agent_name else None

    def _read(self, path):
        if path is None or not path.exists():return {}
        value=json.loads(path.read_text(encoding="utf-8"))
        if value.get("schema_version") != 1:raise NoteError("unsupported note index policy schema")
        return value["values"]

    def view(self):
        with self.lock:
            defaults={**self.defaults,**self._read(self.global_path)}
            overrides=self._read(self.agent_path)
            return {"defaults":defaults,"overrides":{scope:overrides.get(scope) for scope in self.defaults},
                    "effective":{scope:overrides.get(scope) if overrides.get(scope) is not None else defaults[scope] for scope in self.defaults}}

    def update(self, values, *, global_default=False):
        if not isinstance(values,dict) or set(values)-set(self.defaults):raise NoteError("invalid index policy scope")
        if any(type(value) is not bool and not (value is None and not global_default) for value in values.values()):raise NoteError("index policy values must be boolean or inherit")
        path=self.global_path if global_default else self.agent_path
        if path is None:raise NoteError("select a concrete Agent")
        with self.lock:
            merged={**self._read(path),**values}
            path.parent.mkdir(parents=True,exist_ok=True)
            _write_json_atomically(path,{"schema_version":1,"values":merged})
            return self.view()
