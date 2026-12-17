"""Attempt-scoped fact contract backed exclusively by the Session TraceStore."""
from pathlib import Path
from .trace_store import TraceStore


class ExecutionJournal:
    def __init__(self, path: Path, execution_id: str, *, store=None, create=True):
        self.execution_id=execution_id
        root = Path(path).parent.parent.parent if Path(path).parent.parent.name == 'executions' else Path(path).parent
        self.store=store or TraceStore(root, None if create else root.name, create=create)
        if create and store is None and self.store.available:
            self.store.register_execution(execution_id)
        if Path(path).exists() and Path(path).suffix == '.ndjson' and not self.store.has_execution(execution_id):
            raise ValueError('unsupported legacy trace schema')
        self.path=self.store.path

    def append(self,event_type,data=None,*,agent='',message='',usage=None,duration_ms=None,sync=True,event_id=None):
        # Every fact is transactional FULL durability. sync=False no longer
        # means weaker durability; retained as a caller-compatible hint.
        return self.store.append(self.execution_id,event_type,data or {},agent=agent,message=message,usage=usage,duration_ms=duration_ms,event_id=event_id)

    def events(self, *, after=0, hydrate=True):
        while True:
            page=self.store.events(self.execution_id,after=after,limit=500,hydrate=hydrate)
            if not page:return
            yield from page
            after=page[-1]['seq']

    @property
    def cursor(self):
        return self.store.last_seq(self.execution_id)
