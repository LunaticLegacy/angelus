"""Atomic persistence for registered Angelus plugin packages."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from ..settings_module.json_store import document_write_lock, read_json, write_json
from .models import PluginPermission, PluginRecord, PluginSettingScalar, PluginSettingValue


class PluginStore:
    """Own global plugin registration state below the Angelus state root."""

    def __init__(self, state_root: Path, plugin_root: Path | None = None) -> None:
        """Create one store with a managed plugin home directory.

        Args:
            state_root: Angelus-owned durable state root.
            plugin_root: Optional explicit plugin home (``ANGELUS_PLUGIN_DIR``).
                Defaults to ``<state_root>/plugins``. The home keeps three
                separated responsibilities so discovery can never mistake
                bookkeeping or runtime state for a package.
        """
        # One plugin home, three separated responsibilities:
        #   <home>/package/        scanned package directories, and nothing else
        #   <home>/data/<plugin>   per-plugin runtime state (credentials, files)
        #   <home>/registry.json   registration records and persisted settings
        # Registry and runtime data live beside -- never inside -- the scanned
        # package directory, so discovery cannot mistake them for packages.
        self.plugin_root = (plugin_root or state_root / "plugins").resolve()
        self.package_root = (self.plugin_root / "package").resolve()
        self.data_root = self.plugin_root / "data"
        self._path = self.plugin_root / "registry.json"
        # Leaf write lock shared by every owner of this registry document; it
        # covers the read-modify-write cycle only, never a state critical section.
        self._write_lock = document_write_lock(self._path)

    def records(self) -> tuple[PluginRecord, ...]:
        """Return every persisted record in stable document order.

        Returns:
            Immutable plugin-record snapshot.
        """
        # Lock-free: the registry is published by an atomic rename.
        return self._read()

    def get(self, plugin_id: str) -> PluginRecord | None:
        """Find one registered plugin by stable ID.

        Args:
            plugin_id: Persisted plugin identity.

        Returns:
            Matching record, or ``None`` when it is not registered.
        """
        return next((record for record in self.records() if record.id == plugin_id), None)

    def put(self, record: PluginRecord) -> PluginRecord:
        """Atomically create or replace one plugin record.

        Args:
            record: Fully validated record to persist.

        Returns:
            Stored record.
        """
        with self._write_lock:
            records = [item for item in self._read() if item.id != record.id]
            records.append(record)
            self._write(tuple(records))
        return record

    def update(self, plugin_id: str, change: Callable[[PluginRecord], PluginRecord]) -> PluginRecord:
        """Atomically re-read and merge one plugin record.

        The read, the caller's projection and the rewrite all happen inside the
        document write lock, so a field another writer committed to this
        registry can never be replaced by a stale snapshot.  That lock is a
        leaf: ``change`` runs while it is held, so the projection must stay a
        pure field rewrite and never acquire another Angelus lock.

        Args:
            plugin_id: Persisted plugin identity to modify.
            change: Pure projection applied to the record read inside the lock.

        Returns:
            Persisted replacement record, at its previous document position.

        Raises:
            KeyError: If the registry no longer holds the plugin.
        """
        with self._write_lock:
            records = list(self._read())
            index = next((position for position, item in enumerate(records) if item.id == plugin_id), None)
            if index is None:
                raise KeyError(plugin_id)
            replacement = change(records[index])
            records[index] = replacement
            self._write(tuple(records))
        return replacement

    def _read(self) -> tuple[PluginRecord, ...]:
        """Decode the registered plugin document without executing packages.

        Returns:
            Valid durable records, or an empty tuple for absent state.

        Raises:
            ValueError: If an existing registry is malformed.
        """
        raw = read_json(self._path, {"schema_version": 1, "plugins": []})
        if not isinstance(raw, Mapping) or raw.get("schema_version") != 1:
            raise ValueError("invalid plugin registry")
        items = raw.get("plugins")
        if not isinstance(items, Sequence) or isinstance(items, str):
            raise ValueError("invalid plugin registry plugins")
        return tuple(_record(item) for item in items)

    def _write(self, records: tuple[PluginRecord, ...]) -> None:
        """Publish one complete plugin registry generation atomically.

        Args:
            records: Complete replacement record sequence.

        Returns:
            None.
        """
        write_json(self._path, {"schema_version": 1, "plugins": [_record_json(record) for record in records]})


def _record(raw: object) -> PluginRecord:
    """Decode a record stored by :class:`PluginStore`.

    Args:
        raw: One raw registry list item.

    Returns:
        Typed persisted record.

    Raises:
        ValueError: If the persisted record is malformed.
    """
    if not isinstance(raw, Mapping):
        raise ValueError("invalid plugin record")
    fields = ("id", "name", "package_path")
    if any(not isinstance(raw.get(field), str) or not raw.get(field) for field in fields):
        raise ValueError("invalid plugin record identity")
    enabled = raw.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("invalid plugin enabled state")
    return PluginRecord(
        id=str(raw["id"]), name=str(raw["name"]), package_path=str(raw["package_path"]), enabled=enabled,
        permissions_granted=_permissions(raw.get("permissions_granted", [])), settings=_settings(raw.get("settings", [])),
    )


def _permissions(raw: object) -> tuple[PluginPermission, ...]:
    """Decode persisted approved plugin permissions.

    Args:
        raw: Raw JSON permissions list.

    Returns:
        Typed immutable permission tuple.

    Raises:
        ValueError: If an item is malformed.
    """
    if not isinstance(raw, Sequence) or isinstance(raw, str):
        raise ValueError("invalid granted plugin permissions")
    values: list[PluginPermission] = []
    for item in raw:
        if not isinstance(item, Mapping) or not isinstance(item.get("action"), str) or not isinstance(item.get("scope"), str):
            raise ValueError("invalid granted plugin permission")
        values.append(PluginPermission(str(item["action"]), str(item["scope"])))
    return tuple(values)


def _settings(raw: object) -> tuple[PluginSettingValue, ...]:
    """Decode bounded scalar settings.

    Args:
        raw: Raw JSON settings list.

    Returns:
        Typed persisted scalar values.

    Raises:
        ValueError: If a value is missing, duplicated, or non-scalar.
    """
    if not isinstance(raw, Sequence) or isinstance(raw, str):
        raise ValueError("invalid plugin settings")
    values: list[PluginSettingValue] = []
    for item in raw:
        if not isinstance(item, Mapping) or not isinstance(item.get("key"), str) or not _scalar(item.get("value")):
            raise ValueError("invalid plugin setting")
        key = str(item["key"])
        if any(value.key == key for value in values):
            raise ValueError("duplicate plugin setting")
        values.append(PluginSettingValue(key, item["value"]))
    return tuple(values)


def _scalar(value: object) -> bool:
    """Return whether a value is a supported persisted scalar.

    Args:
        value: Candidate JSON value.

    Returns:
        ``True`` for string, number, or boolean scalar values.
    """
    return isinstance(value, (str, int, float, bool)) and not (isinstance(value, float) and not value.is_finite())


def _record_json(record: PluginRecord) -> dict[str, object]:
    """Project a typed record into JSON-safe primitive containers.

    Args:
        record: Typed durable plugin record.

    Returns:
        JSON-safe record object for atomic persistence.
    """
    return {
        "id": record.id, "name": record.name, "package_path": record.package_path, "enabled": record.enabled,
        "permissions_granted": [{"action": item.action, "scope": item.scope} for item in record.permissions_granted],
        "settings": [{"key": item.key, "value": item.value} for item in record.settings],
    }
