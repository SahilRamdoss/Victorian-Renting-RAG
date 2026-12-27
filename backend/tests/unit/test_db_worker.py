from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from langchain_core.documents import Document as LCDocument

from app.models import Document
from app.modules.ingestion_pipeline import db_worker

NEW = date(2026, 2, 1)
OLD = date(2026, 1, 1)
HTML = "<html><head><title> Bonds </title></head><body></body></html>"


@pytest.fixture
def env(monkeypatch):
    ingester, embedder, db = MagicMock(), MagicMock(), MagicMock()
    ingester.create_chunks.return_value = [
        LCDocument(page_content="one", metadata={"h1": "A"}),
        LCDocument(page_content="   "),
        LCDocument(page_content="two"),
    ]
    embedder.embed_documents.side_effect = lambda texts: [[float(i)] * 1536 for i in range(len(texts))]
    session = MagicMock()
    session.return_value.__enter__.return_value = db
    db.scalars.return_value = []
    monkeypatch.setattr(db_worker, "Ingester", lambda: ingester)
    monkeypatch.setattr(db_worker, "OpenAIEmbeddings", lambda **_: embedder)
    monkeypatch.setattr(db_worker, "get_settings", lambda: SimpleNamespace(embedding_model="m"))
    monkeypatch.setattr(db_worker, "Sessionlocal", session)
    return SimpleNamespace(worker=db_worker.DB_Worker(), db=db, session=session,
                           ingester=ingester, embedder=embedder)


def doc(url):
    return Document(url=url, title="old", lastmod=OLD)


def test_get_lastmods(env):
    env.db.execute.return_value = [("u1", OLD), ("u2", NEW)]
    assert env.worker.get_lastmods() == {"u1": OLD, "u2": NEW}


def test_empty_sitemap_is_refused_before_touching_the_database(env):
    with pytest.raises(ValueError, match="Empty sitemap"):
        env.worker.sync_documents([], set())
    env.session.assert_not_called()


def test_new_page_is_saved_with_non_blank_chunks(env):
    env.worker.sync_documents([("u1", HTML, NEW)], {"u1"})
    saved = env.db.add.call_args.args[0]
    assert (saved.url, saved.title, saved.lastmod) == ("u1", "Bonds", NEW)
    assert [c.content for c in saved.chunks] == ["one", "two"]
    assert saved.chunks[0].meta == {"h1": "A"}
    assert [c.embedding[0] for c in saved.chunks] == [0.0, 1.0]
    env.embedder.embed_documents.assert_called_once_with(["one", "two"])


def test_existing_page_is_updated_in_place(env):
    existing = doc("u1")
    env.db.scalars.return_value = [existing]
    env.worker.sync_documents([("u1", HTML, NEW)], {"u1"})
    env.db.add.assert_not_called()
    env.db.delete.assert_not_called()
    assert (existing.title, existing.lastmod, len(existing.chunks)) == ("Bonds", NEW, 2)
    assert str(existing.fetched_last) == "now()"


def test_page_without_title_or_chunks(env):
    env.ingester.create_chunks.return_value = []
    env.worker.sync_documents([("u1", "<p>x</p>", NEW)], {"u1"})
    saved = env.db.add.call_args.args[0]
    assert saved.title == "" and saved.chunks == []
    env.embedder.embed_documents.assert_not_called()


def test_one_bad_page_does_not_stop_the_rest(env):
    good = env.ingester.create_chunks.return_value
    env.ingester.create_chunks.side_effect = [RuntimeError("parse"), good]
    env.worker.sync_documents([("bad", HTML, NEW), ("good", HTML, NEW)], {"bad", "good"})
    env.db.rollback.assert_called_once()
    assert env.db.commit.call_count == 2      # good page + final commit
    assert env.db.add.call_args.args[0].url == "good"


def test_only_pages_missing_from_sitemap_are_deleted(env):
    keep, gone = doc("keep"), doc("gone")
    env.db.scalars.return_value = [keep, gone]
    env.worker.sync_documents([], {"keep"})
    env.db.delete.assert_called_once_with(gone)
    env.db.commit.assert_called_once()
