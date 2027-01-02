# angelus/ — Phase 1 Backend INDEX

This package is the rebuilt Angelus backend. It owns composition and adapters;
live execution belongs to `Session`, not to API routes or `AngelusCore`.

| Path | Responsibility |
|---|---|
| `core.py` | Process composition root, store/service construction, Session rehydration and SIGINT handoff. |
| `cli.py`, `__main__.py` | `angelus` command-line entry points and web host startup. |
| [`lock_pool.py`](lock_pool.py) | Bounded, reference-counted pools for process-local per-key locks and for shared per-key objects. |
| [`api/INDEX.md`](api/INDEX.md) | Thin FastAPI adapters and static SPA mount. |
| [`modules/INDEX.md`](modules/INDEX.md) | Domain aggregates, execution durability, persistence and application services. |

## Invariants

- A Session owns `agents`, `swarm`, coordinator role and execution boundary.
- Secrets are never returned from HTTP APIs or written to profile/journal data.
- Stop and force-stop share the same controller and terminal outcome path.
- Routes invoke services; routes do not create a second Session/executor/store.

## Durable compaction coordination

Startup's existing execution interruption reconciliation supplies confirmed dead
execution IDs to new-format Agent context stores. Only those records are marked
interrupted; history readers never mutate status or start models. Corrupt context
files remain visible to normal load/read errors and are not replaced with empty
state. No automatic context-format conversion occurs during startup.

<!-- BEGIN GENERATED SYMBOL MAP -->

## Function Map

| Source | Function / method | Input types | Output type | Semantics |
|---|---|---|---|---|
| [cli.py](cli.py#L14) | `_parser` | `None` | `argparse.ArgumentParser` | Build the CLI without importing FastAPI or Uvicorn for local commands. |
| [cli.py](cli.py#L39) | `_cmd_session` | `args: argparse.Namespace, core: AngelusCore` | `int` | Run the durable workspace-only session commands. |
| [cli.py](cli.py#L50) | `_cmd_web` | `args: argparse.Namespace, core: AngelusCore` | `NoReturn` | Run an HTTP host whose routes use exactly the supplied core instance. |
| [cli.py](cli.py#L85) | `main` | `argv: list[str] \| None` | `int` | Parse one command and delegate all stateful work to ``AngelusCore``. |
| [core.py](core.py#L46) | `_bundled_plugin_root` | `None` | `Path` | Resolve the read-only plugin root shipped inside a desktop sidecar. |
| [core.py](core.py#L54) | `_managed_plugin_root` | `state_root: Path` | `Path \| None` | Resolve an explicit portable plugin directory when the host supplies it. |
| [core.py](core.py#L60) | `_development_plugin_root` | `None` | `Path` | Resolve the repository plugin source, or an inert root in releases. |
| [core.py](core.py#L247) | `AngelusCore.start_signal_drain` | `None` | `None` | Start the host-owned daemon that applies queued Ctrl+C work. |
| [core.py](core.py#L265) | `AngelusCore.drain_signals` | `None` | `bool` | Force-stop pending attempts outside the Python signal handler. |
| [core.py](core.py#L281) | `AngelusCore.receive_sigint` | `None` | `None` | Record Ctrl+C receipt from the host's signal handler. |
| [core.py](core.py#L292) | `AngelusCore._apply_sigint_force_stop` | `None` | `None` | Announce Ctrl+C and request force-stop on every current attempt. |
| [core.py](core.py#L309) | `AngelusCore.shutdown` | `None` | `None` | Durably stop live attempts before releasing host resources. |
| [core.py](core.py#L364) | `AngelusCore._drain_signal_loop` | `None` | `None` | Poll for a noted Ctrl+C until shutdown requests this worker exit. |
| [lock_pool.py](lock_pool.py#L62) | `pool_limit` | `default: int` | `int` | Return the per-pool entry limit for this process. |
| [lock_pool.py](lock_pool.py#L125) | `LockPool.limit` | `None` | `int` | Return the configured maximum number of idle entries. |
| [lock_pool.py](lock_pool.py#L130) | `LockPool.evicted` | `None` | `int` | Return how many idle entries this pool has evicted so far. |
| [lock_pool.py](lock_pool.py#L134) | `LockPool.size` | `None` | `int` | Return the current number of entries, pinned ones included. |
| [lock_pool.py](lock_pool.py#L139) | `LockPool.pinned` | `None` | `int` | Return how many entries are currently held or awaited. |
| [lock_pool.py](lock_pool.py#L144) | `LockPool.borrow` | `key: Hashable` | `'PooledLock'` | Return a handle for ``key`` without pinning anything yet. |
| [lock_pool.py](lock_pool.py#L157) | `LockPool._pin` | `key: Hashable` | `_Entry` | Implement `LockPool._pin`. |
| [lock_pool.py](lock_pool.py#L171) | `LockPool._unpin` | `key: Hashable, entry: _Entry` | `None` | Implement `LockPool._unpin`. |
| [lock_pool.py](lock_pool.py#L182) | `LockPool._resolve` | `key: Hashable` | `_Entry` | Return ``key``'s entry without changing its pin count. |
| [lock_pool.py](lock_pool.py#L194) | `LockPool._prune` | `None` | `None` | Drop idle entries, oldest first, until the pool fits its limit. |
| [lock_pool.py](lock_pool.py#L235) | `PooledLock.key` | `None` | `Hashable` | Return the key this handle was borrowed for. |
| [lock_pool.py](lock_pool.py#L240) | `PooledLock.pool` | `None` | `LockPool` | Return the pool that owns this handle's entries. |
| [lock_pool.py](lock_pool.py#L244) | `PooledLock.__enter__` | `None` | `'PooledLock'` | Implement `PooledLock.__enter__`. |
| [lock_pool.py](lock_pool.py#L254) | `PooledLock.__exit__` | `*exception_details: object` | `None` | Implement `PooledLock.__exit__`. |
| [lock_pool.py](lock_pool.py#L257) | `PooledLock.acquire` | `blocking: bool, timeout: float` | `bool` | Acquire the key's mutex and pin it until :meth:`release`. |
| [lock_pool.py](lock_pool.py#L279) | `PooledLock.release` | `None` | `None` | Release one acquisition taken by the calling thread. |
| [lock_pool.py](lock_pool.py#L283) | `PooledLock.current_lock` | `None` | `threading.RLock` | Return the underlying mutex for inspection only. |
| [lock_pool.py](lock_pool.py#L298) | `PooledLock._is_owned` | `None` | `bool` | Report whether the calling thread owns the key's mutex. |
| [lock_pool.py](lock_pool.py#L302) | `PooledLock._release_save` | `None` | `Any` | Fully release the mutex and return state for ``_acquire_restore``. |
| [lock_pool.py](lock_pool.py#L321) | `PooledLock._acquire_restore` | `state: Any` | `None` | Re-acquire the mutex with state returned by ``_release_save``. |
| [lock_pool.py](lock_pool.py#L343) | `PooledLock.__getattr__` | `name: str` | `Any` | Implement `PooledLock.__getattr__`. |
| [lock_pool.py](lock_pool.py#L348) | `PooledLock.__repr__` | `None` | `str` | Implement `PooledLock.__repr__`. |
| [lock_pool.py](lock_pool.py#L351) | `PooledLock._release_one` | `None` | `None` | Implement `PooledLock._release_one`. |
| [lock_pool.py](lock_pool.py#L363) | `PooledLock._held` | `None` | `list[_Entry]` | Implement `PooledLock._held`. |
| [lock_pool.py](lock_pool.py#L369) | `PooledLock._saved` | `None` | `list[_Entry]` | Implement `PooledLock._saved`. |
| [lock_pool.py](lock_pool.py#L400) | `SharedObjectPool.shared` | `key: Hashable, factory: Callable[[], T]` | `T` | Return the shared object for ``key``. |
| [lock_pool.py](lock_pool.py#L424) | `SharedObjectPool.size` | `None` | `int` | Return the number of keys with a live shared object. |
| [lock_pool.py](lock_pool.py#L429) | `SharedObjectPool._track` | `key: Hashable, value: T` | `'weakref.ReferenceType[T]'` | Implement `SharedObjectPool._track`. |
| [version.py](version.py#L26) | `runtime_versions` | `None` | `RuntimeVersions` | Return version information from independent runtime authorities. |

## Class Map

| Source | Class | Constructor / field input types | Base(s) | Semantics |
|---|---|---|---|---|
| [core.py](core.py#L70) | `AngelusCore` | `state_root: Path \| None, sessions: SessionHandler \| None` | `object` | Compose the one process-local Angelus application. |
| [lock_pool.py](lock_pool.py#L89) | `_Entry` | `None` | `object` | One pooled mutex plus the number of handles currently pinning it. |
| [lock_pool.py](lock_pool.py#L99) | `LockPool` | `name: str, limit: int \| None` | `object` | Bounded pool of process-local mutexes, one per borrowed key. |
| [lock_pool.py](lock_pool.py#L212) | `PooledLock` | `pool: LockPool, key: Hashable` | `object` | Handle for the pooled mutex of one key. |
| [lock_pool.py](lock_pool.py#L376) | `SharedObjectPool` | `name: str` | `Generic[T]` | Pool that shares one object per key while an owner references it. |
| [version.py](version.py#L12) | `RuntimeVersions` | `angelus_version: str, llmfetcher_version: str, llmfetcher_compatibility: str` | `object` | Independent application and orchestration-library version metadata. |

<!-- END GENERATED SYMBOL MAP -->
