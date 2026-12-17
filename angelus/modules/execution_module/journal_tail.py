"""Bounded reverse pages of durable SQLite event sequence numbers."""
from dataclasses import dataclass
from pathlib import Path
from .journal import ExecutionJournal

@dataclass(frozen=True)
class JournalPage:
    events: tuple[dict[str, object], ...]
    next_before: int | None
    has_more: bool


def read_journal_before(path: Path, before: int | None, limit: int) -> JournalPage:
    """Seek the execution's seq index; before is exclusive, never a byte offset."""
    journal=ExecutionJournal(path,path.parent.name,create=False)
    maximum=max(1,min(limit,500))
    values=journal.store.events(journal.execution_id,before=before,limit=maximum+1,reverse=True)
    more=len(values)>maximum;values=values[:maximum]
    return JournalPage(tuple(values),values[-1]['seq'] if more else None,more)
