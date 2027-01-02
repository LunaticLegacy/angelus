"""Hybrid BM25 + vector retrieval engine shared by knowledge and plugins.

The engine is shared, index instances are not. Every caller builds its own
:class:`RetrievalIndex` through this module so lexical (BM25) and vector
(cosine) scoring share one implementation:

* A session knowledge base builds a private index per document generation
  (``KnowledgeStore``); it is not registered in the host service.
* Plugins reach a host :class:`RetrievalService` through
  ``PluginRuntime.retrieval`` (:class:`RetrievalScope`).

The vector half accepts any :class:`Embedder`; the default
:class:`HashingEmbedder` needs no model download. Recall stays lexical: a
document only competes once at least one query term occurs in it (BM25 > 0),
and its cosine similarity then re-ranks that candidate set. The hashing
embedder maps tokens into signed buckets, so two unrelated texts still have a
roughly zero-mean cosine; letting that half recall on its own would answer a
query that matches nothing with a full page of noise. A host that plugs in a
real semantic embedder must give the vector half its own recall channel and
similarity threshold instead of relaxing the lexical gate implemented in
:meth:`RetrievalIndex.search`.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import math
import re
import threading
from typing import Iterable, Protocol, Sequence

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_]+|[\u3400-\u9fff]")
_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,119}$")
_DEFAULT_DIMENSIONS = 256
_MAX_LIMIT = 50


def tokenize(value: str) -> list[str]:
    """Produce robust tokens for mixed Latin/CJK text without dependencies.

    Args:
        value: Raw document or query text.

    Returns:
        Case-folded Latin words, one token per CJK character, and one token
        per adjacent CJK character pair.
    """
    tokens = [part.casefold() for part in _TOKEN_PATTERN.findall(value)]
    cjk = [part for part in tokens if len(part) == 1 and "\u3400" <= part <= "\u9fff"]
    tokens.extend("".join(cjk[index:index + 2]) for index in range(len(cjk) - 1))
    return tokens


class Embedder(Protocol):
    """Turns text into vectors for the cosine half of a hybrid index."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector per input text.

        Args:
            texts: Documents or queries to embed.

        Returns:
            One numeric vector per input text, in the same order.
        """


class HashingEmbedder:
    """Deterministic hashing embedder that needs no model download.

    Every token is hashed into a signed bucket and the resulting vector is
    L2-normalized, so cosine similarity stays bounded between texts of
    different length. A host with a real embedding model supplies its own
    :class:`Embedder` instead.

    Args:
        dimensions: Fixed vector width; at least eight.
    """

    def __init__(self, dimensions: int = _DEFAULT_DIMENSIONS) -> None:
        if dimensions < 8:
            raise ValueError("dimensions must be at least 8")
        self._dimensions = int(dimensions)

    @property
    def dimensions(self) -> int:
        """Return the fixed vector width of every produced embedding."""
        return self._dimensions

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one L2-normalized hashing vector per input text.

        Args:
            texts: Documents or queries to embed.

        Returns:
            One normalized vector per input text, in the same order.
        """
        vectors: list[list[float]] = []
        for text in texts:
            vector = [0.0] * self._dimensions
            for token, amount in Counter(tokenize(text)).items():
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
                bucket = int.from_bytes(digest, "big") % self._dimensions
                sign = 1.0 if digest[0] & 1 else -1.0
                vector[bucket] += sign * (1.0 + math.log(amount))
            vectors.append(_normalize(vector))
        return vectors


# One shared instance for :class:`RetrievalService`: the embedder keeps only an
# immutable width, so every index the service creates can reuse it.
_DEFAULT_EMBEDDER = HashingEmbedder()


@dataclass(frozen=True)
class RetrievalHit:
    """One ranked hybrid retrieval hit.

    Attributes:
        id: Caller-supplied document identifier.
        score: Weighted hybrid score used for ordering.
        lexical: Raw BM25 score before weighting.
        vector: Cosine similarity before weighting.
    """

    id: str
    score: float
    lexical: float = 0.0
    vector: float = 0.0


class RetrievalIndex:
    """Named hybrid index: BM25 lexical scoring plus optional cosine similarity.

    Args:
        embedder: Vector source; ``None`` keeps the index lexical-only.
        lexical_weight: Multiplier applied to the raw BM25 score.
        vector_weight: Multiplier applied to the cosine similarity.
        k1: BM25 term-frequency saturation parameter.
        b: BM25 document-length normalization parameter.
    """

    def __init__(
        self,
        *,
        embedder: Embedder | None = None,
        lexical_weight: float = 1.0,
        vector_weight: float = 1.0,
        k1: float = 1.5,
        b: float = 0.75,
    ) -> None:
        self._lock = threading.RLock()
        self._embedder = embedder
        self._lexical_weight = float(lexical_weight)
        self._vector_weight = float(vector_weight)
        self._k1 = float(k1)
        self._b = float(b)
        self._texts: dict[str, str] = {}
        self._frequencies: dict[str, Counter[str]] = {}
        self._lengths: dict[str, int] = {}
        self._vectors: dict[str, list[float]] = {}
        self._document_frequency: Counter[str] = Counter()
        self._total_length = 0

    def upsert(self, documents: Iterable[tuple[str, str]]) -> int:
        """Insert or replace documents and return the stored document count.

        Args:
            documents: ``(identifier, text)`` pairs; an existing identifier is
                replaced in place.

        Returns:
            Number of documents held after the write.
        """
        items = [(_identifier(identifier), str(text)) for identifier, text in documents]
        vectors = self._embedder.embed([text for _, text in items]) if self._embedder is not None else None
        with self._lock:
            for position, (identifier, text) in enumerate(items):
                self._forget(identifier)
                frequencies = Counter(tokenize(text))
                self._texts[identifier] = text
                self._frequencies[identifier] = frequencies
                self._lengths[identifier] = sum(frequencies.values())
                self._total_length += self._lengths[identifier]
                for term in frequencies:
                    self._document_frequency[term] += 1
                if vectors is not None:
                    self._vectors[identifier] = _normalize(vectors[position])
            return len(self._texts)

    def replace_all(self, documents: Iterable[tuple[str, str]]) -> int:
        """Replace every document in one generation and return the stored count.

        The new generation is embedded and counted outside the index lock and
        published by swapping the state dictionaries under it, so a concurrent
        :meth:`search` sees either the complete previous generation or the
        complete new one -- never the empty or half-filled index that
        ``clear`` followed by ``upsert`` exposes between its two transactions.

        Args:
            documents: ``(identifier, text)`` pairs replacing the whole index;
                a duplicate identifier keeps its last text, as in ``upsert``.

        Returns:
            Number of documents held after the swap.
        """
        items: dict[str, str] = {}
        for identifier, text in documents:
            items[_identifier(identifier)] = str(text)
        identifiers = list(items)
        texts = [items[identifier] for identifier in identifiers]
        vectors = (
            self._embedder.embed(texts)
            if self._embedder is not None and texts
            else None
        )
        frequencies: dict[str, Counter[str]] = {}
        lengths: dict[str, int] = {}
        document_frequency: Counter[str] = Counter()
        total_length = 0
        stored_vectors: dict[str, list[float]] = {}
        for position, identifier in enumerate(identifiers):
            counts = Counter(tokenize(texts[position]))
            frequencies[identifier] = counts
            lengths[identifier] = sum(counts.values())
            total_length += lengths[identifier]
            for term in counts:
                document_frequency[term] += 1
            if vectors is not None:
                stored_vectors[identifier] = _normalize(vectors[position])
        with self._lock:
            self._texts = items
            self._frequencies = frequencies
            self._lengths = lengths
            self._vectors = stored_vectors
            self._document_frequency = document_frequency
            self._total_length = total_length
            return len(self._texts)

    def delete(self, identifiers: Iterable[str]) -> int:
        """Remove documents by identifier and return how many existed.

        Args:
            identifiers: Identifiers to forget; unknown identifiers are harmless.

        Returns:
            Number of removed documents.
        """
        removed = 0
        with self._lock:
            for identifier in identifiers:
                key = _identifier(identifier)
                if key in self._texts:
                    self._forget(key)
                    removed += 1
        return removed

    def clear(self) -> None:
        """Drop every document, term statistic, and vector from the index."""
        with self._lock:
            self._texts.clear()
            self._frequencies.clear()
            self._lengths.clear()
            self._vectors.clear()
            self._document_frequency.clear()
            self._total_length = 0

    def stats(self) -> dict[str, object]:
        """Return a small projection of the current index contents.

        Returns:
            Document count, vector count, distinct term count, and embedder
            class name.
        """
        with self._lock:
            return {
                "documents": len(self._texts),
                "vectors": len(self._vectors),
                "terms": len(self._document_frequency),
                "embedder": type(self._embedder).__name__ if self._embedder is not None else "",
            }

    def search(self, query: str, limit: int = 5) -> list[RetrievalHit]:
        """Return ranked hits for one query, highest hybrid score first.

        Args:
            query: Free-form query text.
            limit: Maximum number of hits between 1 and 50.

        Returns:
            Ranked hits; documents sharing no query term (BM25 = 0) and
            documents whose combined score is not positive are omitted, so a
            query without lexical overlap returns an empty list.

        Raises:
            ValueError: If the query has no searchable terms or the limit is
                outside the supported range.
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-blank string")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_LIMIT:
            raise ValueError(f"limit must be between 1 and {_MAX_LIMIT}")
        terms = tokenize(query)
        if not terms:
            raise ValueError("query has no searchable terms")
        query_terms = Counter(terms)
        query_vector = self._embedder.embed([query])[0] if self._embedder is not None else None
        hits: list[RetrievalHit] = []
        with self._lock:
            documents = len(self._texts)
            if not documents:
                return []
            average_length = self._total_length / documents
            for identifier, frequencies in self._frequencies.items():
                lexical = self._bm25(query_terms, frequencies, self._lengths[identifier], average_length, documents)
                if lexical <= 0.0:
                    # No query term occurs here, so the vector half must not
                    # recall on its own: a positive cosine between unrelated
                    # texts is hash-bucket noise, not evidence (see module
                    # docstring).
                    continue
                vector = 0.0
                if query_vector is not None:
                    stored = self._vectors.get(identifier)
                    if stored is not None:
                        vector = max(0.0, _dot(query_vector, stored))
                score = self._lexical_weight * lexical + self._vector_weight * vector
                if score <= 0.0:
                    continue
                hits.append(RetrievalHit(identifier, round(score, 4), round(lexical, 4), round(vector, 4)))
        hits.sort(key=lambda item: (-item.score, -item.vector, item.id))
        return hits[:limit]

    def _forget(self, identifier: str) -> None:
        """Remove one identifier's term statistics without touching its peers."""
        frequencies = self._frequencies.pop(identifier, None)
        if frequencies is not None:
            self._total_length -= self._lengths.pop(identifier, 0)
            for term in frequencies:
                remaining = self._document_frequency[term] - 1
                if remaining > 0:
                    self._document_frequency[term] = remaining
                else:
                    del self._document_frequency[term]
        self._texts.pop(identifier, None)
        self._vectors.pop(identifier, None)

    def _bm25(
        self,
        query_terms: Counter[str],
        frequencies: Counter[str],
        length: int,
        average_length: float,
        documents: int,
    ) -> float:
        """Score one document against the query with Okapi BM25."""
        score = 0.0
        for term, query_count in query_terms.items():
            frequency = frequencies.get(term, 0)
            if not frequency:
                continue
            document_frequency = self._document_frequency.get(term, 0)
            inverse = math.log(1.0 + (documents - document_frequency + 0.5) / (document_frequency + 0.5))
            ratio = length / average_length if average_length else 0.0
            denominator = frequency + self._k1 * (1.0 - self._b + self._b * ratio)
            score += query_count * inverse * (frequency * (self._k1 + 1.0)) / denominator
        return score


class RetrievalService:
    """Host-owned registry of named retrieval indexes.

    Args:
        embedder: Default embedder every index created by this service uses.
            Defaults to :class:`HashingEmbedder`, the same default a session
            knowledge base applies; pass ``None`` explicitly to own a
            deliberately lexical-only service.
    """

    def __init__(self, embedder: Embedder | None = _DEFAULT_EMBEDDER) -> None:
        self._lock = threading.RLock()
        self._indexes: dict[str, RetrievalIndex] = {}
        self._embedder = embedder

    def index(self, name: str) -> RetrievalIndex:
        """Return one named index, creating it on first use.

        Args:
            name: Index name of 1-120 letters, numbers, dots, underscores, or
                hyphens.

        Returns:
            The shared index instance for that name.
        """
        key = _name(name)
        with self._lock:
            existing = self._indexes.get(key)
            if existing is not None:
                return existing
            created = RetrievalIndex(embedder=self._embedder)
            self._indexes[key] = created
            return created

    def names(self) -> tuple[str, ...]:
        """Return every index name in stable order."""
        with self._lock:
            return tuple(sorted(self._indexes))

    def drop(self, name: str) -> bool:
        """Forget one named index and return whether it existed.

        Args:
            name: Index name to forget.

        Returns:
            ``True`` when an index was removed.
        """
        with self._lock:
            return self._indexes.pop(_name(name), None) is not None

    def scoped(self, prefix: str) -> "RetrievalScope":
        """Return a prefix-bound view that isolates one owner's indexes.

        Args:
            prefix: Validated namespace prefix ending in a dot, such as
                ``plugin.example.``.

        Returns:
            A view whose index names are all created below that prefix.
        """
        return RetrievalScope(self, _prefix(prefix))


class RetrievalScope:
    """Prefix-bound view of a :class:`RetrievalService`.

    Args:
        service: Owning host service.
        prefix: Validated namespace prefix ending in a dot.
    """

    def __init__(self, service: RetrievalService, prefix: str) -> None:
        self._service = service
        self._prefix = prefix

    def index(self, name: str) -> RetrievalIndex:
        """Return one index inside this scope, creating it on first use.

        Args:
            name: Scope-local index name.

        Returns:
            The shared index instance stored under the prefixed name.
        """
        return self._service.index(self._prefix + _name(name))

    def drop(self, name: str) -> bool:
        """Forget one index inside this scope and return whether it existed.

        Args:
            name: Scope-local index name.

        Returns:
            ``True`` when an index was removed.
        """
        return self._service.drop(self._prefix + _name(name))

    def drop_all(self) -> int:
        """Forget every index inside this scope and return how many existed.

        Returns:
            Number of removed indexes.
        """
        removed = 0
        for name in self.names():
            if self._service.drop(self._prefix + name):
                removed += 1
        return removed

    def names(self) -> tuple[str, ...]:
        """Return the scoped index names without their shared prefix."""
        return tuple(item[len(self._prefix):] for item in self._service.names() if item.startswith(self._prefix))


def _identifier(value: object) -> str:
    """Validate one document identifier supplied by a caller."""
    identifier = value.strip() if isinstance(value, str) else ""
    if not identifier:
        raise ValueError("document id must be a non-empty string")
    return identifier


def _name(value: object) -> str:
    """Validate one index name."""
    name = value.strip() if isinstance(value, str) else ""
    if not _NAME_PATTERN.fullmatch(name):
        raise ValueError("index name must contain 1-120 letters, numbers, dots, underscores, or hyphens")
    return name


def _prefix(value: object) -> str:
    """Validate one scope prefix that must end in a dot."""
    prefix = value if isinstance(value, str) else ""
    if not prefix or not prefix.endswith("."):
        raise ValueError("scope prefix must be a non-empty string ending in a dot")
    return prefix


def _normalize(vector: Sequence[float]) -> list[float]:
    """Return one L2-normalized copy of a numeric vector."""
    values = [float(value) for value in vector]
    norm = math.sqrt(sum(value * value for value in values))
    if not norm:
        return [0.0 for _ in values]
    return [value / norm for value in values]


def _dot(left: Sequence[float], right: Sequence[float]) -> float:
    """Return the inner product of two equally long vectors."""
    return sum(a * b for a, b in zip(left, right))


__all__ = [
    "Embedder",
    "HashingEmbedder",
    "RetrievalHit",
    "RetrievalIndex",
    "RetrievalScope",
    "RetrievalService",
    "tokenize",
]
