from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

# Replace `app.modules.db_worker` with the actual module path of `DB_Worker`.
from backend.app.modules.ingestion_pipeline import db_worker as worker_module
from backend.app.modules.ingestion_pipeline.db_worker import DB_Worker


class _ScalarResult:
    def __init__(self, items):
        self._items = list(items)

    def __iter__(self):
        return iter(self._items)

    def all(self):
        return list(self._items)


class FakeSession:
    """Minimal context-managed session double for unit testing DB_Worker."""

    def __init__(self, execute_rows=(), scalar_docs=(), fail_on_commit=False):
        self.execute_rows = list(execute_rows)
        self.scalar_docs = list(scalar_docs)
        self.fail_on_commit = fail_on_commit
        self.added = []
        self._pending_adds = []
        self.deleted = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.executed_statements = []
        self.scalar_statements = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.closed = True
        return False

    def execute(self, statement):
        self.executed_statements.append(statement)
        return list(self.execute_rows)

    def scalars(self, statement):
        self.scalar_statements.append(statement)
        return _ScalarResult(self.scalar_docs)

    def add(self, obj):
        self.added.append(obj)
        self._pending_adds.append(obj)

    def delete(self, obj):
        self.deleted.append(obj)

    def commit(self):
        self.commits += 1
        if self.fail_on_commit:
            raise RuntimeError("commit failed")
        self._pending_adds.clear()

    def rollback(self):
        self.rollbacks += 1
        for obj in self._pending_adds:
            if obj in self.added:
                self.added.remove(obj)
        self._pending_adds.clear()


def make_doc(url, title="Old Title", lastmod=date(2026, 1, 1), chunks=None):
    return SimpleNamespace(
        url=url,
        title=title,
        lastmod=lastmod,
        fetched_last=None,
        chunks=[] if chunks is None else list(chunks),
    )


def make_lc_chunk(content, metadata=None):
    return SimpleNamespace(
        page_content=content,
        metadata={"source": "test"} if metadata is None else metadata,
    )


@pytest.fixture
def build(monkeypatch):
    def factory(session=None, existing_docs=(), execute_rows=(), fail_on_commit=False):
        active_session = session or FakeSession(
            execute_rows=execute_rows,
            scalar_docs=existing_docs,
            fail_on_commit=fail_on_commit,
        )
        session_factory = MagicMock(return_value=active_session)

        ingester = MagicMock()
        ingester.create_chunks.return_value = [
            make_lc_chunk("First chunk", {"idx": 0}),
            make_lc_chunk("   ", {"idx": 1}),  # Whitespace-only chunk should be filtered out
            make_lc_chunk("Second chunk", {"idx": 2}),
        ]
        ingester_cls = MagicMock(return_value=ingester)

        embedder = MagicMock()
        embedder.embed_documents.side_effect = lambda texts: [[float(i + 1)] for i, _ in enumerate(texts)]
        embeddings_cls = MagicMock(return_value=embedder)

        settings = SimpleNamespace(embedding_model="text-embedding-3-small")
        get_settings = MagicMock(return_value=settings)

        doc_cls = MagicMock(side_effect=lambda **kwargs: SimpleNamespace(chunks=[], **kwargs))
        chunk_cls = MagicMock(side_effect=lambda **kwargs: SimpleNamespace(**kwargs))
        select_mock = MagicMock()
        func_now = MagicMock(return_value="SQL_NOW")
        func_double = SimpleNamespace(now=func_now)

        monkeypatch.setattr(worker_module, "Sessionlocal", session_factory)
        monkeypatch.setattr(worker_module, "Ingester", ingester_cls)
        monkeypatch.setattr(worker_module, "OpenAIEmbeddings", embeddings_cls)
        monkeypatch.setattr(worker_module, "get_settings", get_settings)
        monkeypatch.setattr(worker_module, "Document", doc_cls)
        monkeypatch.setattr(worker_module, "Chunk", chunk_cls)
        monkeypatch.setattr(worker_module, "select", select_mock)
        monkeypatch.setattr(worker_module, "func", func_double)

        worker = DB_Worker()
        return SimpleNamespace(
            worker=worker,
            session=active_session,
            session_factory=session_factory,
            ingester=ingester,
            ingester_cls=ingester_cls,
            embedder=embedder,
            embeddings_cls=embeddings_cls,
            get_settings=get_settings,
            doc_cls=doc_cls,
            chunk_cls=chunk_cls,
            select=select_mock,
            func_now=func_now,
        )

    return factory


class TestConstruction:
    def test_initializes_ingester_and_embedder_from_settings(self, build):
        ctx = build()
        ctx.ingester_cls.assert_called_once_with()
        ctx.get_settings.assert_called_once_with()
        ctx.embeddings_cls.assert_called_once_with(model="text-embedding-3-small")


class TestGetLastmods:
    def test_returns_url_to_lastmod_mapping(self, build):
        rows = [
            ("https://example.com/a", date(2026, 2, 1)),
            ("https://example.com/b", date(2026, 3, 15)),
        ]
        ctx = build(execute_rows=rows)

        result = ctx.worker.get_lastmods()

        assert result == {
            "https://example.com/a": date(2026, 2, 1),
            "https://example.com/b": date(2026, 3, 15),
        }
        assert len(ctx.session.executed_statements) == 1
        assert ctx.session.closed is True

    def test_returns_empty_dict_when_no_documents_exist(self, build):
        ctx = build(execute_rows=[])
        assert ctx.worker.get_lastmods() == {}
        assert ctx.session.closed is True


class TestSyncDocuments:
    def test_empty_sitemap_raises_without_opening_session_or_embedding(self, build):
        ctx = build()

        with pytest.raises(ValueError, match="Empty sitemap; refusing to sync"):
            ctx.worker.sync_documents(
                pages=[("https://example.com/a", "<title>A</title><p>Body</p>", date(2026, 1, 1))],
                sitemap_urls=set(),
            )

        ctx.session_factory.assert_not_called()
        ctx.embedder.embed_documents.assert_not_called()

    def test_inserts_new_document_filters_blank_chunks_and_embeds(self, build):
        ctx = build()
        html = "<html><head><title>  Renting Guide  </title></head><body><p>Rules</p></body></html>"
        lastmod = date(2026, 4, 10)

        ctx.worker.sync_documents(
            pages=[("https://example.com/rent", html, lastmod)],
            sitemap_urls={"https://example.com/rent"},
        )

        ctx.doc_cls.assert_called_once_with(
            url="https://example.com/rent",
            title="Renting Guide",
            lastmod=lastmod,
        )
        assert len(ctx.session.added) == 1
        ctx.ingester.create_chunks.assert_called_once_with(html=html, url="https://example.com/rent")
        ctx.embedder.embed_documents.assert_called_once_with(["First chunk", "Second chunk"])

        created_doc = ctx.session.added[0]
        assert len(created_doc.chunks) == 2
        assert created_doc.chunks[0].content == "First chunk"
        assert created_doc.chunks[0].meta == {"idx": 0}
        assert created_doc.chunks[0].embedding == [1.0]
        assert created_doc.chunks[1].content == "Second chunk"
        assert created_doc.chunks[1].meta == {"idx": 2}
        assert created_doc.chunks[1].embedding == [2.0]
        assert ctx.session.commits == 2  # Once per page, once after stale deletions
        assert ctx.session.deleted == []
        assert ctx.session.closed is True

    def test_updates_existing_document_and_sets_fetched_last(self, build):
        existing = make_doc(
            url="https://example.com/bonds",
            title="Old Bond Info",
            lastmod=date(2025, 1, 1),
        )
        ctx = build(existing_docs=[existing])
        new_date = date(2026, 5, 1)

        ctx.worker.sync_documents(
            pages=[("https://example.com/bonds", "<title>New Bond Info</title>", new_date)],
            sitemap_urls={"https://example.com/bonds"},
        )

        ctx.doc_cls.assert_not_called()
        assert ctx.session.added == []
        assert existing.title == "New Bond Info"
        assert existing.lastmod == new_date
        assert existing.fetched_last == "SQL_NOW"
        assert len(existing.chunks) == 2
        assert ctx.session.commits == 2

    def test_skips_embedder_when_all_chunks_are_empty_or_whitespace(self, build):
        ctx = build()
        ctx.ingester.create_chunks.return_value = [make_lc_chunk("   \n\t  ")]

        ctx.worker.sync_documents(
            pages=[("https://example.com/empty", "<title>Empty</title>", date(2026, 5, 2))],
            sitemap_urls={"https://example.com/empty"},
        )

        ctx.embedder.embed_documents.assert_not_called()
        assert ctx.session.added[0].chunks == []
        assert ctx.session.commits == 2

    def test_handles_missing_title_tag_gracefully(self, build):
        ctx = build()

        ctx.worker.sync_documents(
            pages=[("https://example.com/no-title", "<p>No title tag here</p>", date(2026, 5, 3))],
            sitemap_urls={"https://example.com/no-title"},
        )

        ctx.doc_cls.assert_called_once_with(
            url="https://example.com/no-title",
            title="",
            lastmod=date(2026, 5, 3),
        )

    def test_page_failure_rolls_back_and_continues_to_next_page_and_deletions(self, build):
        stale_doc = make_doc("https://example.com/removed")
        ctx = build(existing_docs=[stale_doc])

        # Fail on the first page's chunking/embedding, succeed on the second page
        ctx.ingester.create_chunks.side_effect = [
            RuntimeError("parse error"),
            [make_lc_chunk("Valid chunk", {"ok": True})],
        ]

        ctx.worker.sync_documents(
            pages=[
                ("https://example.com/bad", "<title>Bad</title>", date(2026, 6, 1)),
                ("https://example.com/good", "<title>Good</title>", date(2026, 6, 2)),
            ],
            sitemap_urls={"https://example.com/good"},
        )

        assert ctx.session.rollbacks == 1
        assert len(ctx.session.added) == 1
        assert ctx.session.added[0].url == "https://example.com/good"
        assert ctx.session.deleted == [stale_doc]
        # 1 commit for the successful page + 1 commit after deleting stale docs
        assert ctx.session.commits == 2

    def test_deletes_documents_no_longer_in_sitemap(self, build):
        keep_doc = make_doc("https://example.com/keep")
        drop_doc = make_doc("https://example.com/drop")
        ctx = build(existing_docs=[keep_doc, drop_doc])

        ctx.worker.sync_documents(
            pages=[],
            sitemap_urls={"https://example.com/keep"},
        )

        assert ctx.session.deleted == [drop_doc]
        assert keep_doc not in ctx.session.deleted
        assert ctx.session.commits == 1