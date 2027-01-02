"""Small durable, session-local lexical knowledge base."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import time

from ..settings_module.json_schema import decode_record, encode_record
from ..settings_module.json_store import (
    JsonSchemaError,
    document_write_lock,
    read_json,
    write_json,
)
from .retrieval import Embedder, HashingEmbedder, RetrievalIndex, tokenize


_MAX_DOCUMENT_BYTES = 256 * 1024
_MAX_RESULT_BYTES = 24 * 1024
_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,119}$")
_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class KnowledgeDocument:
    """One explicitly supplied source document."""

    title: str
    content: str
    tags: tuple[str, ...]
    updated_at: float


@dataclass(frozen=True)
class KnowledgeBase:
    """The complete ``knowledge/documents.json`` document."""

    documents: dict[str, KnowledgeDocument]
    schema_version: int = _SCHEMA_VERSION


class KnowledgeStore:
    """Own one session's explicit knowledge documents and hybrid retrieval.

    Documents are deliberately stored separately from Agent context and task
    plans.  A model sees document text only after a successful explicit search
    or read Tool invocation.  Ranking is BM25 over the tokenized title, tags,
    and body plus a cosine term from the configured embedder.
    """

    def __init__(self, root: Path, embedder: Embedder | None = None) -> None:
        self._path = root / "knowledge" / "documents.json"
        # Leaf write lock shared by every owner of this document; it covers the
        # read-modify-write cycle only, so no state lock spans the fsync.
        self._write_lock = document_write_lock(self._path)
        # Vectors come from the configured embedder; the hashing default needs
        # no model download, so the hybrid path works offline.
        self._embedder = embedder if embedder is not None else HashingEmbedder()
        # Reusable hybrid index keyed by the document generation it was built
        # from.  Rebuilding is a pure function of the durable document, so a
        # racing rebuild is harmless and needs no lock of its own.
        self._index: tuple[tuple[tuple[str, float], ...], RetrievalIndex] | None = None

    def _document(self) -> dict[str, KnowledgeDocument]:
        """Decode the knowledge document or reject an unsupported shape."""
        raw = read_json(self._path, encode_record(KnowledgeBase(documents={})))
        try:
            base = decode_record(KnowledgeBase, raw, "knowledge base")
        except JsonSchemaError as exc:
            raise ValueError("invalid knowledge base document") from exc
        return dict(base.documents)

    def _save(self, documents: dict[str, KnowledgeDocument]) -> None:
        """Atomically publish the complete knowledge document."""
        write_json(self._path, encode_record(KnowledgeBase(documents=documents)))

    @staticmethod
    def _validate_id(value: object) -> str:
        identifier = value.strip() if isinstance(value, str) else ""
        if not _ID_PATTERN.fullmatch(identifier):
            raise ValueError("id must contain 1-120 letters, numbers, dots, underscores, or hyphens")
        return identifier

    @staticmethod
    def _excerpt(content: str, query: str, limit: int = 900) -> str:
        if len(content) <= limit:
            return content
        found = content.casefold().find(query.casefold())
        start = max(0, found - limit // 3) if found >= 0 else 0
        end = min(len(content), start + limit)
        return ("…" if start else "") + content[start:end] + ("…" if end < len(content) else "")

    def upsert(self, identifier: object, content: object, title: object = "", tags: object = ()) -> dict[str, object]:
        """Create or replace one explicitly supplied source document."""
        identifier = self._validate_id(identifier)
        if not isinstance(content, str) or not content.strip():
            raise ValueError("content must be a non-blank string")
        if len(content.encode("utf-8")) > _MAX_DOCUMENT_BYTES:
            raise ValueError(f"content exceeds the {_MAX_DOCUMENT_BYTES}-byte limit")
        if not isinstance(title, str) or len(title) > 240:
            raise ValueError("title must be a string of at most 240 characters")
        if not isinstance(tags, list) or not all(isinstance(tag, str) and tag.strip() and len(tag) <= 80 for tag in tags):
            raise ValueError("tags must be an array of non-blank strings of at most 80 characters")
        normalized_tags = tuple(dict.fromkeys(tag.strip() for tag in tags))
        with self._write_lock:
            documents = self._document()
            documents[identifier] = KnowledgeDocument(
                title=title.strip(),
                content=content,
                tags=normalized_tags,
                updated_at=time.time(),
            )
            self._save(documents)
        return {"id": identifier, "title": title.strip(), "tags": list(normalized_tags), "bytes": len(content.encode("utf-8"))}

    @staticmethod
    def _integer(value: object, field: str) -> int:
        """Coerce a tool-supplied scalar to int, preserving the old contract."""
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"{field} must be an integer")
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field} must be an integer") from exc

    def _retrieval_index(self, documents: dict[str, KnowledgeDocument]) -> RetrievalIndex:
        """Return the hybrid index for one durable document generation.

        Args:
            documents: Current durable documents keyed by identifier.

        Returns:
            A cached index reused until any document generation changes.
        """
        generation = tuple((identifier, item.updated_at) for identifier, item in sorted(documents.items()))
        cached = self._index
        if cached is not None and cached[0] == generation:
            return cached[1]
        index = RetrievalIndex(embedder=self._embedder)
        index.upsert(
            (identifier, " ".join([item.title, " ".join(item.tags), item.content]))
            for identifier, item in documents.items()
        )
        self._index = (generation, index)
        return index

    def search(self, query: object, limit: object = 5) -> list[dict[str, object]]:
        """Return bounded ranked excerpts, never the entire corpus."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-blank string")
        limit = self._integer(limit, "limit")
        if not 1 <= limit <= 20:
            raise ValueError("limit must be between 1 and 20")
        if not tokenize(query):
            raise ValueError("query has no searchable terms")
        # Lock-free durable read: the document is published by an atomic
        # rename, and ranking never mutates it.
        documents = self._document()
        hits = self._retrieval_index(documents).search(query, limit)
        results: list[dict[str, object]] = []
        used = 0
        for hit in hits:
            item = documents[hit.id]
            excerpt = self._excerpt(item.content, query)
            candidate = {
                "id": hit.id,
                "title": item.title,
                "tags": list(item.tags),
                "score": hit.score,
                "excerpt": excerpt,
            }
            size = len(json.dumps(candidate, ensure_ascii=False).encode("utf-8"))
            if used + size > _MAX_RESULT_BYTES:
                break
            results.append(candidate)
            used += size
        return results

    def read(self, identifier: object, max_chars: object = 6000) -> dict[str, object]:
        """Read one known document with an explicit output bound."""
        identifier = self._validate_id(identifier)
        max_chars = self._integer(max_chars, "max_chars")
        if not 1 <= max_chars <= 6_000:
            raise ValueError("max_chars must be between 1 and 6000")
        item = self._document().get(identifier)
        if item is None:
            raise KeyError(identifier)
        return {
            "id": identifier,
            "title": item.title,
            "tags": list(item.tags),
            "content": item.content[:max_chars],
            "truncated": len(item.content) > max_chars,
        }

    def delete(self, identifier: object) -> bool:
        """Delete one explicitly named document; missing IDs are harmless."""
        identifier = self._validate_id(identifier)
        with self._write_lock:
            documents = self._document()
            existed = documents.pop(identifier, None) is not None
            if existed:
                self._save(documents)
        return existed
