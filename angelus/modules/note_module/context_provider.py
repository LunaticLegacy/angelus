"""Composer source for bounded active Agent, Session, Project and Global notes."""
from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Sequence

from llmfetcher.context_handlers import (
    ContextBlock,
    ContextPosition,
    ContextProvider,
    ContextSnapshot,
)

from ..context_module import ContextProviderRegistration, ContextProviderRequest
from .store import NoteError, NoteStore
from .policy import NoteIndexPolicy


class NoteContextProvider:
    """Inject the bounded note index and Agent-pinned note bodies for one Agent.

    Index switches and body pins are independent: a disabled index never blocks
    explicit note tools, and a pinned body is still injected when its scope is
    available to the Agent. Global notes require an explicit project read grant;
    Project notes require the Session's project storage resolved by ownership.
    """

    provider_id = "angelus.notes"

    def __init__(self, store: NoteStore, agent_name: str, *, max_index_notes: int = 100,
     max_index_characters: int = 12_000, max_pinned_notes: int = 24,
     max_pinned_characters: int = 24_000, policy: NoteIndexPolicy | None = None,
     global_read: bool = False) -> None:
        """Configure this Agent's note source and its resolved access bounds.

        Args:
            store: Scoped note stores; its Project database is already resolved.
            agent_name: Concrete Agent owning pins and private notes.
            max_index_notes: Largest number of index rows to include.
            max_index_characters: Character budget for the index block.
            max_pinned_notes: Largest number of pinned bodies to include.
            max_pinned_characters: Character budget for pinned bodies.
            policy: Live four-layer index policy; ``None`` uses defaults.
            global_read: Whether this Session's project may read Global notes.
        """
        self.policy = policy
        self.store = store
        self.agent_name = agent_name
        self.global_read = global_read
        self.max_index_notes = max(1, max_index_notes)
        self.max_index_characters = max(1_000, max_index_characters)
        self.max_pinned_notes = max(1, max_pinned_notes)
        self.max_pinned_characters = max(1_000, max_pinned_characters)

    @property
    def source_id(self) -> str:
        """Return the stable provider identity."""
        return self.provider_id

    def _available(self, scope: str) -> bool:
        """Return whether this Agent may receive notes from one scope."""
        if scope == "global":
            return self.global_read
        if scope == "project":
            return self.store.project_db is not None
        return True

    def build_blocks(self, snapshot: ContextSnapshot) -> Sequence[ContextBlock]:
        """Build the note index and pinned-body context blocks."""
        enabled = self.policy.view()["effective"] if self.policy else NoteIndexPolicy.defaults
        notes = []
        for scope in ("agent", "session", "project", "global"):
            if enabled.get(scope, False) and self._available(scope):
                try:
                    notes += self.store.list(scope, limit= 500)
                except NoteError:
                    pass
        notes.sort(key=lambda note: note.updated_at, reverse=True)
        index = ["<angelus_note_index>", f"<agent>{escape(self.agent_name)}</agent>"]
        used = sum(len(line) + 1 for line in index)
        for note in notes[:self.max_index_notes]:
            tags = ",".join(escape(tag) for tag in note.tags)
            line = (f'<note id="{escape(note.note_id)}" scope="{escape(note.scope)}" '
                       f'title="{escape(note.title)}" tags="{tags}" />')
            if used + len(line) + len("</angelus_note_index>") + 1 > self.max_index_characters:
                break
            index.append(line)
            used += len(line) + 1
        index.append("</angelus_note_index>")
        blocks = [ContextBlock(
            role="system", content="\n".join(index), source=self.source_id,
            position=ContextPosition.CUSTOM,
            persistent=True,
            metadata={"agent": self.agent_name, "note_count": len(index) - 3},
        )]
        if len(index) == 3:
            blocks = []
        chunks: list[str] = []
        used = 0
        for scope, note_id in self.store.pinned(self.agent_name)[:self.max_pinned_notes]:
            if not self._available(scope):
                continue
            try:
                note = self.store.read(scope, note_id)
            except NoteError:
                continue
            if note.status != "active":
                continue
            chunk = (f'<note id="{escape(note.note_id)}" scope="{escape(note.scope)}" '
                       f'title="{escape(note.title)}">\n{escape(note.content)}\n</note>')
            if used + len(chunk) > self.max_pinned_characters:
                break
            chunks.append(chunk)
            used += len(chunk)
        if chunks:
            blocks.append(ContextBlock(
                role="system",
                content=(f'<angelus_pinned_notes agent="{escape(self.agent_name)}">\n'
                          + "\n".join(chunks) + "\n</angelus_pinned_notes>"),
                source=self.source_id, position=ContextPosition.CUSTOM,
                persistent=True, metadata={"agent": self.agent_name, "note_count": len(chunks)},
            ))
        return blocks


class NoteContextFactory:
    """Materialize the active-note source for one Agent."""

    def __init__(self, state_root: Path, project_access=None) -> None:
        """Retain the Angelus state root and shared project access resolver.

        Args:
            state_root: Application-owned durable state root.
            project_access: Shared ownership/authorization resolver; ``None``
                leaves Project storage and Global injection unavailable.
        """
        self._state_root = state_root
        self._project_access = project_access

    def build(self, request: ContextProviderRequest) -> Sequence[ContextProvider]:
        """Return the note source bound to this Agent's Session and Project.

        Args:
            request: Live Session whose workspace paths scope the notes.

        Returns:
            One always-on note source.
        """
        project_id = request.workspace.project_id
        project_root = None
        global_read = False
        if self._project_access is not None:
            project_root = self._project_access.notes_root(request.workspace.session_id)
            global_read = self._project_access.can_read_global(request.workspace.session_id)
        store = NoteStore(
            request.workspace.state_path, self._state_root / "global",
            agent_name=request.agent_name, project_root=project_root,
        )
        policy = NoteIndexPolicy(
            self._state_root, request.workspace.state_path, request.agent_name,
            project_id=project_id, project_root=project_root,
        )
        return (NoteContextProvider(store, request.agent_name, policy=policy, global_read=global_read),)


def note_context_registration(state_root: Path, project_access=None) -> ContextProviderRegistration:
    """Return the note source registration for the process registry.

    Args:
        state_root: Application-owned durable state root.
        project_access: Shared resolver injected by the composition root.
    """
    return ContextProviderRegistration(
        id=NoteContextProvider.provider_id,
        factory=NoteContextFactory(state_root, project_access),
        gates=(("notes", "note_list"),),
    )
