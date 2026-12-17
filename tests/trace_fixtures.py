"""Fresh trace-v1 fixture builders; never convert existing on-disk histories."""
from angelus.modules.execution_module.journal import ExecutionJournal


def write_facts(path, events):
    journal=ExecutionJournal(path,path.parent.name)
    for event in events:
        saved=journal.append(event['type'],event.get('data',{}),agent=event.get('agent',''),message=event.get('message',''),usage=event.get('usage'),duration_ms=event.get('duration_ms'))
        if 'timestamp' in event:
            with journal.store.connection(write=True) as db:
                db.execute('UPDATE events SET timestamp=? WHERE execution_id=? AND seq=?',(event['timestamp'],journal.execution_id,saved['seq']))
    return journal


def dispatch(journal, suffix='1', *, agent='coordinator', invocation=None, round=1, request=None, internal=False):
    prefix=f'{journal.execution_id}:{agent}'
    ids={'invocation_id':invocation or f'{prefix}:invocation','trace_call_id':f'{prefix}:call:{suffix}',
         'trace_attempt_id':f'{prefix}:attempt:{suffix}','round':round}
    if internal:ids.update(trace_kind='internal',purpose='compaction')
    journal.append('agent:internal_request' if internal else 'agent:remote_request',
                   {**ids,'request_snapshot':request or {'model':'demo-model','messages':[{'role':'system','content':'Be precise'},{'role':'user','content':'Find evidence'}],'tools':[]}},agent=agent)
    return ids


def usage(journal,ids,values,agent='coordinator',internal=False):
    journal.append('agent:internal_usage' if internal else 'agent:usage', {**ids,'kind':'compaction' if internal else 'primary','usage':values},agent=agent)
