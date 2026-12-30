"""The one process-wide registry that materializes authorized Agent tools."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import inspect
import threading
from typing import TYPE_CHECKING, Protocol

from llmfetcher import Tool

from .tool_models import ToolCatalog, ToolCatalogCategory, ToolCategory, ToolDefinition
from .tool_policy import ToolPolicy

if TYPE_CHECKING:
    from ..session_module.session_handler import Session


class ToolProvider(Protocol):
    """Materialize a registered family's concrete Tools for one Session."""

    def materialize(self, session: "Session", policy: ToolPolicy, role: str, agent_name: str | None = None) -> list[Tool]:
        """Build only Tools this provider can safely expose.

        Args:
            session: Session owning runtime state and credentials.
            policy: Effective Session authorization policy.
            role: Receiving Agent role.

        Returns:
            Concrete provider-native Tool instances.
        """


@dataclass(frozen=True)
class ToolProviderRegistration:
    """One provider plus its categories and Tool definitions.

    Attributes:
        id: Stable provider identity.
        provider: Runtime materializer for the registered Tools.
        categories: Categories owned by the provider.
        definitions: Tool definitions owned by the provider.
    """

    id: str
    provider: ToolProvider
    categories: tuple[ToolCategory, ...]
    definitions: tuple[ToolDefinition, ...]


class ToolRegistry:
    """Validate unique registrations and materialize Tools from one policy.

    Every mutation and every metadata snapshot is serialized by one internal
    leaf lock so concurrent plugin load/unload paths cannot lose a revision
    bump or observe half-applied registrations. Provider code is never invoked
    while the lock is held: :meth:`materialize` snapshots the registrations
    first and calls providers afterwards.
    """

    def __init__(self) -> None:
        """Create an empty process-local registry."""
        self._providers: dict[str, ToolProviderRegistration] = {}
        self._categories: dict[str, ToolCategory] = {}
        self._definitions: dict[str, ToolDefinition] = {}
        self._revision = 0
        # Leaf lock (angelus.store.toolRegistry): held only for in-memory
        # registry state, never while calling providers or plugin code, and
        # never held while acquiring another Angelus lock. Observed order is
        # always pluginManager lock -> this lock.
        self._lock = threading.RLock()

    def register(self, registration: ToolProviderRegistration) -> None:
        """Register one complete provider atomically after uniqueness checks.

        Args:
            registration: Provider, categories, and definitions to own.

        Returns:
            None.

        Raises:
            ValueError: If an ID is duplicated or a definition is malformed.
        """
        with self._lock:
            if registration.id in self._providers:
                raise ValueError(f"duplicate tool provider: {registration.id}")
            category_ids = {category.id for category in registration.categories}
            if len(category_ids) != len(registration.categories) or any(not item for item in category_ids):
                raise ValueError("tool provider has invalid category IDs")
            if any(category_id in self._categories for category_id in category_ids):
                raise ValueError("duplicate tool category")
            definition_ids = {definition.id for definition in registration.definitions}
            if len(definition_ids) != len(registration.definitions) or any(not item for item in definition_ids):
                raise ValueError("tool provider has invalid Tool IDs")
            if any(tool_id in self._definitions for tool_id in definition_ids):
                raise ValueError("duplicate Tool ID")
            for definition in registration.definitions:
                if definition.provider_id != registration.id or definition.category_id not in category_ids:
                    raise ValueError("Tool definition does not belong to its provider")
            self._providers[registration.id] = registration
            self._categories.update({category.id: category for category in registration.categories})
            self._definitions.update({definition.id: definition for definition in registration.definitions})
            self._revision += 1

    def materialize(self, session: "Session", policy: ToolPolicy, role: str, agent_name: str | None = None) -> list[Tool]:
        """Build all authorized concrete Tools for one Agent role.

        Args:
            session: Session owning the target Agent.
            policy: Effective category-and-Tool grants.
            role: Agent role receiving Tools.

        Returns:
            Unique concrete Tools in provider registration order.
        """
        with self._lock:
            registrations = tuple(self._providers.values())
        tools: list[Tool] = []
        seen: set[str] = set()
        for registration in registrations:
            materialize = registration.provider.materialize
            parameters = inspect.signature(materialize).parameters
            provided = materialize(session, policy, role, agent_name) if len(parameters) >= 4 else materialize(session, policy, role)
            for tool in provided:
                if tool.name not in seen:
                    tools.append(tool)
                    seen.add(tool.name)
        return tools

    def unregister(self, provider_id: str) -> None:
        """Remove one dynamically loaded provider and all of its metadata.

        Args:
            provider_id: Stable registration identity previously passed to
                :meth:`register`.

        Returns:
            None. Missing providers are accepted so plugin teardown is
            idempotent after a partially failed load.
        """
        with self._lock:
            registration = self._providers.pop(provider_id, None)
            if registration is None:
                return
            for category in registration.categories:
                self._categories.pop(category.id, None)
            for definition in registration.definitions:
                self._definitions.pop(definition.id, None)
            self._revision += 1

    @property
    def revision(self) -> int:
        """Return the monotonic materialization revision of this registry.

        Returns:
            Integer changed whenever provider registrations are added or removed.
            Agent factory fingerprints include it so plugin lifecycle changes
            cannot leave a future run with stale tools.
        """
        with self._lock:
            return self._revision

    def definitions(self) -> tuple[ToolDefinition, ...]:
        """Return all registered Tool definitions in stable registration order.

        Returns:
            Immutable Tool-definition snapshot.
        """
        with self._lock:
            return tuple(self._definitions.values())

    def categories(self) -> tuple[ToolCategory, ...]:
        """Return registered user-visible categories in registration order.

        Returns:
            Immutable category snapshot used by HTTP and UI projections.
        """
        with self._lock:
            return tuple(self._categories.values())

    def catalog(self) -> ToolCatalog:
        """Build a typed public catalog from actual registrations only.

        Returns:
            Categories with their registered Tool definitions in stable order.
        """
        with self._lock:
            categories = tuple(self._categories.values())
            definitions = tuple(self._definitions.values())
            revision = self._revision
        return ToolCatalog(tuple(
            ToolCatalogCategory(
                id=category.id,
                title=category.title,
                description=category.description,
                tools=tuple(item for item in definitions if item.category_id == category.id),
            )
            for category in categories
        ), revision=revision)
