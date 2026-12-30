"""Atomic live index defaults/overrides, independent from note access and pins."""
from __future__ import annotations

import json
from pathlib import Path

from ..execution_module.checkpoint_store import _write_json_atomically
from ..settings_module.json_store import document_write_lock
from .store import NoteError, NoteStore


class NoteIndexPolicy:
    """Resolve automatic note-index injection across Global, Project and Agent.

    ``effective`` follows Global default -> Project override -> Agent override;
    ``None`` in an override layer inherits the layer below. The switches only
    decide automatic context injection: they never grant or deny note tool
    access, which is authorized separately by project boundaries and Global
    note grants.

    Writes are serialized per policy document by the leaf writer lock in
    ``settings_module.json_store``: no class-wide lock covers the fsync, and
    reads take no lock at all because every document is replaced atomically.

    Attributes:
        defaults: Global defaults before any persisted override.
    """

    defaults = {"agent": True, "session": True, "project": True, "global": False}

    def __init__(self, state_root, session_root=None, agent_name=None, *, project_id=None, project_root=None):
        """Bind one policy view to its Global, Project and Agent documents.

        Args:
            state_root: Application state root owning the Global policy.
            session_root: Session state directory owning Agent overrides.
            agent_name: Concrete Agent whose overrides are read; ``None`` skips
                the Agent layer.
            project_id: Creating Session's project identity, informational
                for the projection only.
            project_root: Project state directory resolved from Session
                ownership; ``None`` keeps the Project layer empty.
        """
        self.project_id = project_id
        self.global_path = Path(state_root) / "global" / "notes-index.json"
        self.project_path = Path(project_root) / "notes-index.json" if project_root is not None else None
        self.agent_path = (
            Path(session_root) / "agents" / NoteStore._agent_name(agent_name) / "notes-index.json"
            if agent_name and session_root is not None else None
        )

    def _read(self, path):
        """Return the stored values of one policy document, or empty."""
        if path is None or not Path(path).exists():
            return {}
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        if value.get("schema_version") != 1:
            raise NoteError("unsupported note index policy schema")
        return value["values"]

    def _layer(self, path):
        """Project one overlay document onto the known scope names."""
        values = self._read(path)
        return {scope: values.get(scope) for scope in self.defaults}

    def view(self):
        """Return defaults, Project overrides, Agent overrides and effective values."""
        # Lock-free: each layer is one atomically replaced document, so a
        # projection never has to wait for a writer's fsync.
        global_values = {scope: value for scope, value in self._read(self.global_path).items() if scope in self.defaults}
        defaults = {**self.defaults, **global_values}
        project = self._layer(self.project_path)
        overrides = self._layer(self.agent_path)
        effective = {}
        for scope in self.defaults:
            if overrides[scope] is not None:
                effective[scope] = overrides[scope]
            elif project[scope] is not None:
                effective[scope] = project[scope]
            else:
                effective[scope] = defaults[scope]
        return {
            "defaults": defaults,
            "project_id": self.project_id,
            "project_overrides": project,
            "overrides": overrides,
            "effective": effective,
        }

    def update(self, values, *, global_default=False, project_default=False):
        """Persist one policy layer under its write lock.

        Args:
            values: Scope-to-boolean mapping; ``None`` inherits the lower layer
                and is accepted only in Project and Agent overrides.
            global_default: Write the Global defaults document.
            project_default: Write this Session's Project override document.

        Returns:
            The refreshed policy projection.
        """
        if global_default and project_default:
            raise NoteError("select one note index policy layer")
        if not isinstance(values, dict) or set(values) - set(self.defaults):
            raise NoteError("invalid index policy scope")
        override = not global_default
        if any(type(value) is not bool and not (value is None and override) for value in values.values()):
            raise NoteError("index policy values must be boolean or inherit")
        if global_default:
            path = self.global_path
        elif project_default:
            path = self.project_path
            if path is None:
                raise NoteError("select a Session assigned to a project")
        else:
            path = self.agent_path
            if path is None:
                raise NoteError("select a concrete Agent")
        # The merge and its durable rewrite share one per-path leaf writer
        # lock; the projection is read after the lock is released so the
        # response reflects the committed generation.
        with document_write_lock(path):
            merged = {**self._read(path), **values}
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_json_atomically(path, {"schema_version": 1, "values": merged})
        return self.view()
