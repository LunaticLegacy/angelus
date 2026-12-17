"""Read-only normalized trace → call reader wire contract. No SQL ownership."""
from .types import CallsPayload, CallsStats, CallUsage, InternalCall


def add(target, source):
    if source:
        for field in ('input','output','total','cached','reasoning'):
            setattr(target,field,getattr(target,field)+int(source.get(field) or 0))


def calls_payload(service,store,execution,agent,limit,available):
    rows=[];before=None
    # Read lightweight pages; statistics include calls outside the display window.
    while True:
        page=store.call_rows(execution,agent=agent,before=before,limit=500)
        rows.extend(page)
        if len(page)<500:break
        last=page[-1];before=(last['invocation_ordinal'],last['ordinal'])
    stats=CallsStats(total=len(rows));records=[]
    for index,row in enumerate(reversed(rows)):
        attempts=row['attempts'];usage=CallUsage()
        for attempt in attempts:add(usage,attempt.get('usage'))
        add(stats.usage,vars(usage))
        if row['kind']=='internal':
            stats.internal+=1
            record=InternalCall(kind='internal',agent=agent,internal_kind=row['purpose'],message=row['purpose'],usage=usage if any(a.get('usage') is not None for a in attempts) else None,
                                timestamp=row['created_at'],id=row['call_id'],sequence=index)
        else:
            stats.primary+=1;stats.retries+=max(0,len(attempts)-1)
            record=service._primary_call(agent,row['round'],index,row['created_at'])
            record.id=row['call_id'];record.attempts=len(attempts);record.retries=max(0,len(attempts)-1)
            record.usage=usage if any(a.get('usage') is not None for a in attempts) else None
            if attempts:
                attempt=attempts[-1];record.request_id=attempt['attempt_id'];record.model=attempt['model']
                record.model_duration_ms=attempt['duration_ms']
                record.tool_names=attempt['tool_names'];record.tool_call_count=len(record.tool_names)
                record.message_count=attempt['counts'].get('messages',0);record.tool_count=attempt['counts'].get('tools',0)
                record.stream=bool(attempt['parameters'].get('stream'))
                record.temperature=attempt['parameters'].get('temperature');record.max_tokens=attempt['parameters'].get('max_tokens')
                record.input_characters=attempt['request_index'].get('input_characters',0)
                record.estimated_input_tokens=attempt['request_index'].get('estimated_input_tokens',0)
                stats.input_tokens+=record.estimated_input_tokens
        records.append(record)
    maximum=max(1,min(int(limit),500))
    return CallsPayload(agent=agent,calls=records[-maximum:],available_tools=available,
                        request_config=None,stats=stats,has_more=len(records)>maximum,execution_id=execution)


def call_detail(service,store,call_id):
    value=store.call_detail(call_id)
    attempts=value['attempts'];latest=attempts[-1] if attempts else None
    result={'id':call_id,'invocation_id':value['invocation_id'],'kind':value['kind'],
            'round':value['round'],'internal_kind':value['purpose'], 'timestamp':value['created_at'],
            'attempts':len(attempts),'retries':max(0,len(attempts)-1),'dispatches':attempts}
    if latest:
        body=latest['request']['request'];messages=body.get('messages',[]) if body else []
        result.update(model=latest['model'],request_id=latest['attempt_id'],request_completeness=latest['request']['completeness'],
                      model_duration_ms=latest['duration_ms'],usage=latest['usage'],
                      request_messages=[{'role':str(m.get('role','unknown')),**vars(service._preview(m.get('content',''),200000))} for m in messages[-200:]],
                      request_omitted_messages=max(0,len(messages)-200),
                      assistant_content=vars(service._preview(latest['assistant'],200000)) if latest['assistant'] is not None else None,
                      reasoning_content=vars(service._preview(latest['reasoning'],200000)) if latest['reasoning'] is not None else None,
                      tool_names=[t['tool_name'] for t in latest['tools']],
                      tool_calls=[{'name':t['tool_name'],'args':vars(service._preview(t['arguments'],200000)) if t['arguments'] is not None else None} for t in latest['tools']],
                      tool_results=[{'call_id':t['provider_call_id'],'name':t['tool_name'],'ok':t['state']=='succeeded','result':vars(service._preview(t['result'],200000)) if t['result'] is not None else None} for t in latest['tools']])
        result['stream_previews']=[]
        for stream in latest['streams']:
            if stream['state']=='interrupted':
                part=store.stream(stream['stream_id'],max_bytes=200000)
                result['stream_previews'].append(part)
    return result
