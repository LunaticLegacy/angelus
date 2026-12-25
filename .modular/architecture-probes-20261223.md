# 架构审查复现实验 · 2026-12-23

在仓库根目录运行。仅使用临时目录与测试替身。脚本打印本次观察值，修复后应将期望行为转写为独立测试。注入的延迟用来控制先后顺序，不是性能基准。测试依赖本次工作树中的私有方法和测试替身。

## Python

将下列代码存为 /tmp/angelus_arch_probe.py，执行 `PYTHONPATH=.:tests .venv/bin/python /tmp/angelus_arch_probe.py`。

```python
"""Run with PYTHONPATH=.:tests .venv/bin/python /tmp/angelus_arch_probe.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch
import json
from angelus.core import AngelusCore
from angelus.modules.application_module.execution_service import _GraphCheckpointCadence
from angelus.modules.execution_module.journal import ExecutionJournal
from angelus.modules.run_graph_module import RunGraphProjector
from test_execution_service import _FailingSwarm

for terminal in ('completed','stopped','failed','interrupted'):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root/'sessions'/'demo'/'executions'/'example'
        folder.mkdir(parents=True)
        journal = ExecutionJournal(folder/'execution.events.ndjson','example')
        journal.append('execution_'+terminal)
        (folder/'execution-manifest.json').write_text(json.dumps(dict(state='queued',execution_id='example')))
        try:
            AngelusCore(state_root=root)
        except ValueError as exc:
            print('startup', terminal, str(exc))
        else:
            print('startup', terminal, 'ok')

with TemporaryDirectory() as tmp:
    core = AngelusCore(state_root=Path(tmp))
    core.session_service.create('demo','Demo')
    catalog = core.workspaces
    original = catalog.replace
    def interleave(workspace):
        catalog.rename('demo','New name')
        original(workspace)
    with patch.object(catalog,'replace',side_effect=interleave):
        core.session_service.touch_activity('demo')
    print('after rename + touch',catalog.get('demo').name)
    project = core.project_service.create_project('P')
    session = core.sessions.get('demo')
    gate = Event()
    def allocate(_workspace):
        session.execution.start(lambda control: gate.wait(4))
    try:
        with patch.object(core.project_service,'_clear_project_note_pins',side_effect=allocate):
            moved = core.project_service.move_session('demo',project.project_id)
        print('move during execution',moved.project_id==project.project_id,session.execution.snapshot().state)
    finally:
        gate.set()
        assert session.execution.wait(5)

with TemporaryDirectory() as tmp:
    core = AngelusCore(state_root=Path(tmp))
    core.session_service.create('demo','Demo')
    session = core.sessions.get('demo')
    swarm = _FailingSwarm()
    session.swarm = swarm
    session.agents = [object()]
    core.session_service.ensure_coordinator = lambda _: None
    ready, release = Event(), Event()
    def run(message, **kwargs):
        ready.set()
        release.wait(8)
        return {'coordinator':'ok'}
    swarm.run = run
    core.execution_service.start('demo','probe')
    try:
        assert ready.wait(3)
        hook = swarm.hooks[0]
        def emit(kind):
            hook(SimpleNamespace(event_type=kind,data={},agent_name='coordinator',message=kind))
        original_check = _GraphCheckpointCadence.should_commit
        def overlap(self, kind, sequence, now):
            if kind == 'agent:submitted':
                worker = Thread(target=emit,args=('agent:context_checkpoint',))
                worker.start()
                worker.join(2)
                assert not worker.is_alive()
            return original_check(self,kind,sequence,now)
        with patch.object(_GraphCheckpointCadence,'should_commit',overlap):
            emit('agent:submitted')
        emit('agent:completed')
    finally:
        release.set()
        assert session.execution.wait(4)
    attempt = session.execution.attempt
    print('checkpoint events',[e['type'] for e in attempt.journal.events() if 'checkpoint' in e['type']])
    try:
        RunGraphProjector().recovery_checkpoint(session.execution.root,attempt.execution_id)
    except ValueError as exc:
        print('recovery',str(exc))

from concurrent.futures import ThreadPoolExecutor, wait
with TemporaryDirectory() as tmp, ThreadPoolExecutor(3) as pool:
    core = AngelusCore(state_root=Path(tmp))
    for name in ('alpha','beta'):
        core.session_service.create(name,name)
        executor = core.sessions.get(name).execution
        executor.start(lambda control: 'ok')
        assert executor.wait(3)
    entered, release, second = Event(), Event(), Event()
    journal = core.sessions.get('alpha').execution.attempt.journal
    read = journal.events
    def slow(**kwargs):
        entered.set()
        assert release.wait(4)
        return read(**kwargs)
    def beta():
        second.set()
        return core.console_service.messages('beta','all',None,20)
    with patch.object(journal,'events',side_effect=slow):
        first = pool.submit(core.console_service.messages,'alpha','all',None,20)
        try:
            assert entered.wait(2)
            other = pool.submit(beta)
            assert second.wait(2)
            print('beta status',core.execution_service.status('beta').state)
            print('beta blocked',not bool(wait([other],timeout=.35).done))
        finally:
            release.set()
        print('after release',first.result(2)['agent'],other.result(2)['agent'])

with TemporaryDirectory() as tmp, ThreadPoolExecutor(3) as pool:
    core = AngelusCore(state_root=Path(tmp))
    core.session_service.create('demo','Demo')
    executor = core.sessions.get('demo').execution
    ready, entered, release = Event(), Event(), Event()
    def run(control):
        def cancel(_request):
            entered.set()
            release.wait(4)
        control.register_force_canceller(cancel)
        ready.set()
        release.wait(4)
    executor.start(run)
    assert ready.wait(2)
    stop = pool.submit(executor.request_stop, force=True)
    try:
        assert entered.wait(2)
        status = pool.submit(executor.snapshot)
        print('snapshot blocked during force stop',not bool(wait([status],timeout=.35).done))
    finally:
        release.set()
    print('stop result',stop.result(2).state,status.result(2).state)
    assert executor.wait(3)

from angelus.api import session_console as api
with TemporaryDirectory() as tmp:
    core = AngelusCore(state_root=Path(tmp))
    core.session_service.create('demo','Demo')
    executor = core.sessions.get('demo').execution
    for label in ('first','second'):
        attempt = executor.start(lambda control: 'ok',start_data={'message': label})
        assert executor.wait(3)
        if label == 'first':
            first_id = attempt.execution_id
    with patch.object(api,'get_core',return_value=core), patch.object(api,'_service',return_value=core.console_service), patch.object(api,'StreamingResponse',side_effect=lambda frames,**kw:frames):
        frames = [json.loads(s[6:]) for s in api.events_combined('demo',None,execution_id=first_id) if s.startswith('data: ')]
        for ch in ('graph','lifecycle'):
            print('history',ch,[(e['event'].get('execution_id'),e['event'].get('data',{}).get('message')) for e in frames if e['channel']==ch][:2])
        print('first',first_id,'second',attempt.execution_id)

```

## JavaScript

在根目录使用 Node 的模块输入模式运行。此处只观察传给回调的序号和游标。

```js
import {createRunStreamController} from './frontend/static/controllers/run-stream-controller.js';
let src,items=[];
const c=createRunStreamController({getSessionId:()=>'alpha',isRunActive:()=>true,combinedUrl:()=>'',createEventStream:()=>src={close(){}},onLifecycleEvent:e=>items.push(e.seq)});
c.connectCombined();
for(const cursor of [5,5,4])src.onmessage({data:JSON.stringify({channel:'lifecycle',cursor,event:{seq:cursor}})});
console.log(items,c.getCursors());
c.destroy();
```

## 测试基线

```bash
.venv/bin/python -m pytest -q --disable-warnings tests/test_execution_service.py tests/test_execution_attempt.py tests/test_execution_graph_target_dynamic.py tests/test_execution_storage_compaction.py tests/test_agent_control.py tests/test_agent_semantics.py tests/test_agent_semantics_invariants.py tests/test_run_graph_projection.py tests/test_run_stream_active_states.py tests/test_project_isolation.py tests/test_projects_persistence.py tests/test_plugin_manager.py tests/test_trace_store.py tests/test_trace_events_page.py tests/test_lifecycle_event_stream.py
node scripts/check-frontend-architecture.mjs
```
