"""Bounded, reference-counted pools for process-local per-key locks.

Angelus serializes file and state mutations with *one* process-local lock per
resource key: a resolved document path, an attempt manifest, a session root or
a workspace target.  Each such family used to store its locks in a module-level
``dict`` that only ever grew, so a long-lived host that touched many Sessions,
Agents or attempts accumulated one lock per key forever.

:class:`LockPool` keeps that contract inside a bounded footprint:

* ``borrow(key)`` returns a :class:`PooledLock` *handle*.  The handle is a cheap
  proxy, not a mutex: an idle handle pins nothing, so a store may cache one for
  its own lifetime (``self._write_lock = document_write_lock(path)``) without
  keeping a pool entry alive.
* The mutex itself is created on the first ``__enter__`` and lives in the pool.
  ``__enter__`` resolves the entry under the pool guard, pins it (reference
  count + 1) and only then acquires it; ``__exit__`` releases the mutex and
  drops the pin.  A pinned entry is never evicted, so a thread that holds *or
  waits for* a lock always pins the entry that owns it.
* Because every live user of a key shares the one pinned entry, and a handle
  resolves its entry again on every ``__enter__``, evicting a key can never
  leave two mutexes for the same key in use at once.  Eviction therefore only
  reclaims entries nobody uses: the pool drops least-recently-used entries
  whose pin count is zero and exceeds its limit rather than evict an entry that
  is held or awaited.  Bounding memory never comes first: mutual exclusion is
  preserved even when every entry is in use.
* The handle proxies the underlying ``threading.RLock`` -- ``acquire``,
  ``release``, ``_is_owned``, ``_release_save``, ``_acquire_restore`` and, as a
  fallback, any other attribute -- so existing code that treats
  ``document_write_lock(path)`` or ``checkpoint_lock(path)`` as an RLock keeps
  working unchanged, including ``with lock as held:``.

Lock ordering is unchanged: pooling adds no acquisition edge.  The pool guard
is a leaf that never wraps a mutex acquisition (``_Entry.lock.acquire()`` always
runs outside it), so waiting for a pooled lock never blocks another thread's
pool lookup.  Pooling also does not lift any documented process boundary: every
pooled mutex stays process-local, exactly like the dictionaries it replaces.

:class:`SharedObjectPool` is the companion for pooled *values* whose lifetime is
the lifetime of their owners (``console_state``'s per-path fsync writer).  It
hands out one shared object per key while at least one owner references it and
lets the entry go when the last owner does.
"""

from __future__ import annotations

from collections import OrderedDict
import os
import threading
import weakref
from typing import Any, Callable, Generic, Hashable, TypeVar

#: Default maximum number of entries one pool keeps for idle keys.
DEFAULT_POOL_LIMIT = 256

#: Environment variable that overrides :data:`DEFAULT_POOL_LIMIT`.
POOL_LIMIT_ENV_VAR = "ANGELUS_LOCK_POOL_LIMIT"

T = TypeVar("T")


def pool_limit(default: int = DEFAULT_POOL_LIMIT) -> int:
    """Return the per-pool entry limit for this process.

    Args:
        default: Limit used when the environment variable is absent or does not
            name a positive integer.

    Returns:
        A positive entry limit.  An unparsable environment value is ignored
        instead of failing module import.
    """
    raw = os.environ.get(POOL_LIMIT_ENV_VAR)
    if raw is None:
        return max(1, default)
    try:
        value = int(raw.strip())
    except ValueError:
        return max(1, default)
    return max(1, value)


#: Sentinel for the "no idle entry to evict" answer of ``LockPool._prune``.
#: ``None`` cannot serve as that sentinel: it is a legal, hashable pool key, so
#: a pool holding ``None`` would mistake it for "nothing found" and stop pruning.
_MISSING = object()


class _Entry:
    """One pooled mutex plus the number of handles currently pinning it."""

    __slots__ = ("lock", "pins")

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.pins = 0


class LockPool:
    """Bounded pool of process-local mutexes, one per borrowed key.

    The pool never hands out a mutex directly: callers receive a
    :class:`PooledLock` handle that pins the entry for exactly as long as the
    calling thread holds or waits for it.
    """

    def __init__(self, name: str, *, limit: int | None = None) -> None:
        """Create one pool.

        Args:
            name: Stable pool name, used in ``repr`` and diagnostics.
            limit: Maximum number of idle entries to keep.  ``None`` reads
                :data:`POOL_LIMIT_ENV_VAR` once, when the module-level pool of
                an owning module is created.
        """
        self.name = name
        self._limit = pool_limit() if limit is None else max(1, int(limit))
        # ``RLock`` so that a reentrant lookup can never deadlock itself; the
        # pool never calls back into user code while holding it.
        self._guard = threading.RLock()
        self._entries: "OrderedDict[Hashable, _Entry]" = OrderedDict()
        self._evicted = 0

    @property
    def limit(self) -> int:
        """Return the configured maximum number of idle entries."""
        return self._limit

    @property
    def evicted(self) -> int:
        """Return how many idle entries this pool has evicted so far."""
        return self._evicted

    def size(self) -> int:
        """Return the current number of entries, pinned ones included."""
        with self._guard:
            return len(self._entries)

    def pinned(self) -> int:
        """Return how many entries are currently held or awaited."""
        with self._guard:
            return sum(1 for entry in self._entries.values() if entry.pins > 0)

    def borrow(self, key: Hashable) -> "PooledLock":
        """Return a handle for ``key`` without pinning anything yet.

        Args:
            key: Normalized resource key; the same key always maps to one
                entry, so key normalization belongs to the caller.

        Returns:
            A handle that resolves and pins the key's mutex on every
            ``__enter__``/``acquire``.
        """
        return PooledLock(self, key)

    def _pin(self, key: Hashable) -> _Entry:
        with self._guard:
            entry = self._entries.get(key)
            if entry is None:
                entry = _Entry()
                self._entries[key] = entry
            else:
                self._entries.move_to_end(key)
            # Pin before pruning: a freshly created entry is already in use by
            # the caller that is about to acquire it.
            entry.pins += 1
            self._prune()
            return entry

    def _unpin(self, key: Hashable, entry: _Entry) -> None:
        with self._guard:
            if entry.pins > 0:
                entry.pins -= 1
            if entry.pins == 0 and self._entries.get(key) is entry:
                # A just-released key is the likeliest one to be reused, so it
                # becomes the most recently used entry instead of the next
                # victim.
                self._entries.move_to_end(key)
            self._prune()

    def _resolve(self, key: Hashable) -> _Entry:
        """Return ``key``'s entry without changing its pin count."""
        with self._guard:
            entry = self._entries.get(key)
            if entry is None:
                entry = _Entry()
                self._entries[key] = entry
                self._prune()
            else:
                self._entries.move_to_end(key)
            return entry

    def _prune(self) -> None:
        """Drop idle entries, oldest first, until the pool fits its limit.

        An entry that is pinned is held or awaited by some thread and is never
        evicted; when every entry is in use the pool keeps them all and stays
        above its limit.  Callers must hold :attr:`_guard`.
        """
        while len(self._entries) > self._limit:
            victim = next(
                (candidate for candidate, entry in self._entries.items() if entry.pins == 0),
                _MISSING,
            )
            if victim is _MISSING:
                return
            del self._entries[victim]
            self._evicted += 1


class PooledLock:
    """Handle for the pooled mutex of one key.

    A handle owns no mutex of its own.  Every ``__enter__``/``acquire``
    resolves the pool entry for :attr:`key` and pins it, so any number of
    handles for one key share exactly one mutex -- including handles that were
    created before the pool evicted and re-created that entry.

    The handle may be reused, cached for the lifetime of a store and entered
    from several threads at once; pin bookkeeping is per thread.
    """

    __slots__ = ("_pool", "_key", "_local")

    #: Names that must never be resolved through ``__getattr__``.
    _OWN_NAMES = ("_pool", "_key", "_local")

    def __init__(self, pool: LockPool, key: Hashable) -> None:
        self._pool = pool
        self._key = key
        self._local = threading.local()

    @property
    def key(self) -> Hashable:
        """Return the key this handle was borrowed for."""
        return self._key

    @property
    def pool(self) -> LockPool:
        """Return the pool that owns this handle's entries."""
        return self._pool

    def __enter__(self) -> "PooledLock":
        entry = self._pool._pin(self._key)
        try:
            entry.lock.acquire()
        except BaseException:
            self._pool._unpin(self._key, entry)
            raise
        self._held().append(entry)
        return self

    def __exit__(self, *exception_details: object) -> None:
        self._release_one()

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        """Acquire the key's mutex and pin it until :meth:`release`.

        Args:
            blocking: Whether to wait for the mutex.
            timeout: Seconds to wait; ``-1`` waits without a deadline.

        Returns:
            ``True`` when the mutex was acquired.
        """
        entry = self._pool._pin(self._key)
        try:
            acquired = entry.lock.acquire(blocking, timeout)
        except BaseException:
            self._pool._unpin(self._key, entry)
            raise
        if not acquired:
            self._pool._unpin(self._key, entry)
            return False
        self._held().append(entry)
        return True

    def release(self) -> None:
        """Release one acquisition taken by the calling thread."""
        self._release_one()

    def current_lock(self) -> threading.RLock:
        """Return the underlying mutex for inspection only.

        Tests and audits use this to prove that two handles share one mutex.
        Callers must not acquire it directly: only the handle keeps the entry
        alive and the reference count balanced.
        """
        held = self._held()
        if held:
            return held[-1].lock
        saved = self._saved()
        if saved:
            return saved[-1].lock
        return self._pool._resolve(self._key).lock

    def _is_owned(self) -> bool:
        """Report whether the calling thread owns the key's mutex."""
        return self.current_lock()._is_owned()

    def _release_save(self) -> Any:
        """Fully release the mutex and return state for ``_acquire_restore``.

        The pin is kept for the whole release window, so the entry cannot be
        evicted between the two calls and ``_acquire_restore`` restores the same
        mutex.
        """
        held = self._held()
        if held:
            return held[-1].lock._release_save()
        entry = self._pool._pin(self._key)
        try:
            state = entry.lock._release_save()
        except BaseException:
            self._pool._unpin(self._key, entry)
            raise
        self._saved().append(entry)
        return state

    def _acquire_restore(self, state: Any) -> None:
        """Re-acquire the mutex with state returned by ``_release_save``."""
        saved = self._saved()
        if saved:
            entry = saved.pop()
            try:
                entry.lock._acquire_restore(state)
            finally:
                self._pool._unpin(self._key, entry)
            return
        held = self._held()
        if held:
            held[-1].lock._acquire_restore(state)
            return
        # No handle of this object pinned the mutex: pin it for the call so the
        # entry cannot be evicted while its mutex is being restored.
        entry = self._pool._pin(self._key)
        try:
            entry.lock._acquire_restore(state)
        finally:
            self._pool._unpin(self._key, entry)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") or name in PooledLock._OWN_NAMES:
            raise AttributeError(name)
        return getattr(self.current_lock(), name)

    def __repr__(self) -> str:
        return f"<PooledLock {self._pool.name}[{self._key!r}]>"

    def _release_one(self) -> None:
        held = self._held()
        if not held:
            raise RuntimeError(
                f"cannot release un-acquired pooled lock: {self._key!r}"
            )
        entry = held.pop()
        try:
            entry.lock.release()
        finally:
            self._pool._unpin(self._key, entry)

    def _held(self) -> list[_Entry]:
        stack = getattr(self._local, "held", None)
        if stack is None:
            stack = self._local.held = []
        return stack

    def _saved(self) -> list[_Entry]:
        stack = getattr(self._local, "saved", None)
        if stack is None:
            stack = self._local.saved = []
        return stack


class SharedObjectPool(Generic[T]):
    """Pool that shares one object per key while an owner references it.

    The pooled value is held through a weak reference, so an entry lives
    exactly as long as at least one owner keeps the object it got back.  This
    suits objects that carry mutable per-key state an owner must share with
    every other owner of the same key (a per-path fsync writer with its
    sequence counters), while still letting a long-lived process forget keys
    nobody uses anymore.  Pooled values must support weak references.
    """

    def __init__(self, name: str) -> None:
        """Create one pool.

        Args:
            name: Stable pool name, used in diagnostics.
        """
        self.name = name
        # ``RLock``: the last owner's garbage collection may run a weakref
        # callback on the very thread that is holding the guard, and the
        # callback needs the guard to remove its own entry.
        self._guard = threading.RLock()
        self._entries: "dict[Hashable, weakref.ReferenceType[T]]" = {}

    def shared(self, key: Hashable, factory: Callable[[], T]) -> T:
        """Return the shared object for ``key``.

        Args:
            key: Normalized resource key.
            factory: Called only when ``key`` has no live object; ``key``'s
                shared object is created on demand, never eagerly.  It runs
                under the pool guard and must only construct the value: it must
                not acquire a lock, wait for a thread or re-enter this pool,
                because the guard is a leaf.

        Returns:
            The one object shared by every live owner of ``key``.
        """
        with self._guard:
            reference = self._entries.get(key)
            if reference is not None:
                value = reference()
                if value is not None:
                    return value
            value = factory()
            self._entries[key] = self._track(key, value)
            return value

    def size(self) -> int:
        """Return the number of keys with a live shared object."""
        with self._guard:
            return len(self._entries)

    def _track(self, key: Hashable, value: T) -> "weakref.ReferenceType[T]":
        def forget(reference: "weakref.ReferenceType[T]") -> None:
            with self._guard:
                if self._entries.get(key) is reference:
                    del self._entries[key]

        return weakref.ref(value, forget)
