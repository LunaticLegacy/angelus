"""Regression tests for the shared BM25 + vector retrieval surface."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest

from angelus.modules.knowledge_module.knowledge_store import KnowledgeStore
from angelus.modules.knowledge_module.retrieval import (
    HashingEmbedder,
    RetrievalIndex,
    RetrievalService,
    tokenize,
)
from angelus.modules.plugin_module import PluginManager
from angelus.modules.tool_module import ToolRegistry


class TokenizeTests(unittest.TestCase):
    """Tokenization stays shared between BM25, vectors, and the knowledge store."""

    def test_mixed_latin_and_cjk_terms(self) -> None:
        terms = tokenize("Angelus 知识库 BM25")
        self.assertIn("angelus", terms)
        self.assertIn("bm25", terms)
        self.assertIn("知", terms)
        self.assertIn("知识", terms)


class Bm25Tests(unittest.TestCase):
    """Lexical ranking uses Okapi BM25 instead of raw term counting."""

    def test_rare_term_outranks_common_term(self) -> None:
        index = RetrievalIndex()
        index.upsert([
            ("common", "checkpoint checkpoint checkpoint checkpoint"),
            ("specific", "durable checkpoint journal"),
        ])
        hits = index.search("durable journal")
        self.assertEqual("specific", hits[0].id)
        self.assertGreater(hits[0].lexical, 0.0)

    def test_delete_removes_document_from_ranking(self) -> None:
        index = RetrievalIndex()
        index.upsert([("a", "durable checkpoint"), ("b", "durable journal")])
        self.assertEqual(1, index.delete(["a"]))
        self.assertEqual(0, index.delete(["a"]))
        self.assertEqual(["b"], [hit.id for hit in index.search("durable")])

    def test_search_rejects_blank_query_and_bad_limit(self) -> None:
        index = RetrievalIndex()
        index.upsert([("a", "durable checkpoint")])
        with self.assertRaises(ValueError):
            index.search("   ")
        with self.assertRaises(ValueError):
            index.search("durable", 0)


class VectorTests(unittest.TestCase):
    """The vector half stays usable offline through the hashing embedder."""

    def test_hybrid_index_reports_vector_similarity(self) -> None:
        index = RetrievalIndex(embedder=HashingEmbedder())
        index.upsert([("a", "durable checkpoint journal"), ("b", "browser paint loop")])
        hits = index.search("durable checkpoint")
        self.assertEqual("a", hits[0].id)
        self.assertGreater(hits[0].vector, 0.0)
        self.assertEqual(2, index.stats()["vectors"])

    def test_unrelated_query_returns_no_hits(self) -> None:
        """A query with no lexical overlap must not return vector noise."""
        index = RetrievalIndex(embedder=HashingEmbedder())
        index.upsert([
            (f"doc{position}", " ".join(f"alpha{position}x{offset}" for offset in range(40)))
            for position in range(12)
        ])
        self.assertEqual([], index.search("zebra quokka"))

    def test_vector_half_only_reranks_lexical_hits(self) -> None:
        """The cosine half reorders lexical hits instead of recalling new ones."""
        index = RetrievalIndex(embedder=HashingEmbedder())
        index.upsert([
            ("lexical", "durable checkpoint journal"),
            ("unrelated", "browser paint loop repaint"),
        ])
        self.assertEqual(["lexical"], [hit.id for hit in index.search("durable checkpoint")])

    def test_hashing_embedder_is_deterministic_and_normalized(self) -> None:
        first = HashingEmbedder(dimensions=16).embed(["durable checkpoint"])[0]
        second = HashingEmbedder(dimensions=16).embed(["durable checkpoint"])[0]
        self.assertEqual(first, second)
        self.assertAlmostEqual(1.0, sum(value * value for value in first), places=6)


class RetrievalServiceTests(unittest.TestCase):
    """Named indexes stay isolated per scope for plugin consumers."""

    def test_scoped_views_isolate_plugin_indexes(self) -> None:
        service = RetrievalService()
        alpha = service.scoped("plugin.alpha.")
        beta = service.scoped("plugin.beta.")
        alpha.index("docs").upsert([("a", "durable checkpoint")])
        self.assertEqual(("docs",), alpha.names())
        self.assertEqual((), beta.names())
        self.assertEqual(("plugin.alpha.docs",), service.names())
        self.assertEqual([], beta.index("docs").search("durable"))
        self.assertEqual(("plugin.alpha.docs", "plugin.beta.docs"), service.names())

    def test_service_defaults_to_the_hashing_embedder(self) -> None:
        """The host service default matches the knowledge store default."""
        service = RetrievalService()
        index = service.index("docs")
        index.upsert([("a", "durable checkpoint journal")])
        self.assertEqual("HashingEmbedder", index.stats()["embedder"])
        self.assertEqual(1, index.stats()["vectors"])
        self.assertEqual("", RetrievalService(None).index("docs").stats()["embedder"])

    def test_scope_drops_only_its_own_indexes(self) -> None:
        """A plugin scope can release the indexes it owns."""
        service = RetrievalService()
        alpha = service.scoped("plugin.alpha.")
        beta = service.scoped("plugin.beta.")
        alpha.index("docs").upsert([("a", "durable checkpoint")])
        beta.index("docs").upsert([("b", "durable journal")])
        self.assertTrue(alpha.drop("docs"))
        self.assertFalse(alpha.drop("docs"))
        self.assertEqual(("plugin.beta.docs",), service.names())
        self.assertEqual(1, beta.drop_all())
        self.assertEqual((), service.names())

    def test_index_names_and_prefixes_are_validated(self) -> None:
        service = RetrievalService()
        with self.assertRaises(ValueError):
            service.index("bad name")
        with self.assertRaises(ValueError):
            service.scoped("plugin.alpha")
        self.assertFalse(service.drop("missing"))


class KnowledgeStoreRankingTests(unittest.TestCase):
    """The session knowledge base ranks with the shared hybrid index."""

    def test_search_prefers_the_specific_document(self) -> None:
        with TemporaryDirectory() as directory:
            store = KnowledgeStore(Path(directory))
            store.upsert("common", "checkpoint checkpoint checkpoint checkpoint", "Common", [])
            store.upsert("specific", "durable checkpoint journal", "Specific", [])
            results = store.search("durable journal")
            self.assertEqual("specific", results[0]["id"])

    def test_search_without_lexical_overlap_returns_nothing(self) -> None:
        """Session search never answers a non-matching query with noise."""
        with TemporaryDirectory() as directory:
            store = KnowledgeStore(Path(directory))
            # Twelve documents with long, disjoint vocabularies: before the
            # lexical gate in RetrievalIndex.search, the hashing embedder gave
            # doc1 and doc5 a positive cosine against this query, so the store
            # answered a non-matching query with noise.
            for position in range(12):
                store.upsert(
                    f"doc{position}",
                    "checkpoint journal " + " ".join(
                        f"w{position}x{offset}" for offset in range(40)
                    ),
                    f"Doc {position}",
                    ["durable"],
                )
            self.assertEqual([], store.search("zebra quokka"))


class PluginRetrievalTests(unittest.TestCase):
    """A loaded plugin reaches the host retrieval service through its runtime."""

    def test_plugin_runtime_exposes_scoped_retrieval(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "plugins" / "package" / "retrieval-plugin"
            package.mkdir(parents=True)
            (package / "manifest.json").write_text(json.dumps({
                "name": "retrieval-plugin", "version": "1.0.0", "api_version": "1",
                "kind": "tool", "entry": "main",
                "frontend": {"assets": [], "settings": False},
            }), encoding="utf-8")
            (package / "main.py").write_text(
                "class Plugin:\n"
                "    def setup(self, runtime):\n"
                "        index = runtime.retrieval.index('docs')\n"
                "        index.upsert([('a', 'durable checkpoint journal')])\n"
                "    def teardown(self): pass\n"
                "angelus_plugin = Plugin()\n",
                encoding="utf-8",
            )
            service = RetrievalService()
            manager = PluginManager(root, ToolRegistry(), root / "dev-plugins", retrieval=service)
            manager.register("retrieval-plugin")
            manager.load("retrieval-plugin", grant_permissions=True)

            self.assertEqual(("plugin.retrieval-plugin.docs",), service.names())
            hits = service.index("plugin.retrieval-plugin.docs").search("durable checkpoint")
            self.assertEqual("a", hits[0].id)


class _GatedEmbedder(HashingEmbedder):
    """Hashing embedder that parks the batch containing one marker token.

    Args:
        marker: Token whose presence in a batch blocks :meth:`embed`.
    """

    def __init__(self, marker: str) -> None:
        super().__init__()
        self._marker = marker
        self.entered = Event()
        self.release = Event()

    def embed(self, texts):
        """Signal entry and wait for release while the marked batch embeds."""
        if any(self._marker in text for text in texts):
            self.entered.set()
            self.release.wait(10)
        return super().embed(texts)


class AtomicReplaceTests(unittest.TestCase):
    """replace_all swaps a whole generation in one atomic publish step."""

    def test_previous_generation_stays_searchable_while_the_next_is_built(self) -> None:
        embedder = _GatedEmbedder("SECOND")
        index = RetrievalIndex(embedder=embedder)
        index.upsert([("old", "durable checkpoint journal")])
        counts: list[int] = []
        worker = Thread(
            target=lambda: counts.append(
                index.replace_all([("new", "durable checkpoint SECOND generation")])
            )
        )
        worker.start()
        self.assertTrue(embedder.entered.wait(10), "the replacement embed never started")
        try:
            hits = index.search("durable checkpoint")
            self.assertEqual(["old"], [hit.id for hit in hits])
            self.assertEqual(1, index.stats()["documents"])
        finally:
            embedder.release.set()
            worker.join(10)
        self.assertFalse(worker.is_alive())
        self.assertEqual([1], counts)
        self.assertEqual(
            ["new"], [hit.id for hit in index.search("durable checkpoint")]
        )
        self.assertEqual(1, index.stats()["documents"])
        self.assertEqual(1, index.stats()["vectors"])

    def test_duplicate_identifiers_keep_the_last_text_and_count_once(self) -> None:
        index = RetrievalIndex(embedder=HashingEmbedder())
        count = index.replace_all([
            ("a", "durable checkpoint"),
            ("a", "browser paint loop"),
            ("b", "durable journal"),
        ])
        self.assertEqual(2, count)
        self.assertEqual(2, index.stats()["documents"])
        self.assertEqual(2, index.stats()["vectors"])
        self.assertEqual(["b"], [hit.id for hit in index.search("durable")])
        self.assertEqual(["a"], [hit.id for hit in index.search("paint")])

    def test_empty_replacement_clears_the_index(self) -> None:
        index = RetrievalIndex(embedder=HashingEmbedder())
        index.upsert([("a", "durable checkpoint")])
        self.assertEqual(0, index.replace_all([]))
        self.assertEqual(0, index.stats()["documents"])
        self.assertEqual(0, index.stats()["terms"])
        self.assertEqual([], index.search("durable"))


class KbSearchReindexTests(unittest.TestCase):
    """kb-search rebuilds its host index without exposing an empty index."""

    @staticmethod
    def load_plugin():
        path = (
            Path(__file__).resolve().parents[1] / "plugins" / "kb-search" / "main.py"
        )
        spec = importlib.util.spec_from_file_location("kb_search_plugin_under_test", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_reindex_keeps_the_previous_index_searchable_while_rebuilding(self) -> None:
        module = self.load_plugin()
        embedder = _GatedEmbedder("SECOND")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "guide.md").write_text("durable checkpoint journal", encoding="utf-8")
            index = RetrievalIndex(embedder=embedder)
            provider = module.KnowledgeProvider(root, index, 8, 262144)
            self.assertEqual(1, provider.reindex())
            (root / "guide.md").write_text(
                "durable checkpoint SECOND generation", encoding="utf-8"
            )
            (root / "extra.md").write_text("browser paint loop", encoding="utf-8")
            counts: list[int] = []
            worker = Thread(target=lambda: counts.append(provider.reindex()))
            worker.start()
            self.assertTrue(embedder.entered.wait(10), "the reindex embed never started")
            try:
                self.assertIn("guide.md", provider.search("durable checkpoint"))
            finally:
                embedder.release.set()
                worker.join(10)
            self.assertFalse(worker.is_alive())
            self.assertEqual([2], counts)
            self.assertEqual(2, index.stats()["documents"])
            self.assertIn("extra.md", provider.search("browser paint"))
            self.assertIn("guide.md", provider.search("durable checkpoint"))
