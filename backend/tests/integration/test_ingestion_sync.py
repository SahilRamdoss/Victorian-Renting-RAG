"""DB_Worker with the real HTML splitter and a real database."""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import Chunk, Document
from app.modules.ingestion_pipeline.db_worker import DB_Worker

OLD, NEW = date(2026, 1, 1), date(2026, 2, 1)


def page(body):
    return f"<html><head><title>Bonds</title></head><body><h1>Bonds</h1><p>{body}</p></body></html>"


@pytest.fixture
def worker():
    return DB_Worker()


def contents(db):
    db.rollback()                      # see what other sessions committed
    return sorted(db.scalars(select(Chunk.content)))


def test_add_then_update_replaces_chunks(worker, db):
    worker.sync_documents([("u", page("old rule"), OLD)], {"u"})
    assert worker.get_lastmods() == {"u": OLD}
    assert len(contents(db)) == 1 and "old rule" in contents(db)[0]

    worker.sync_documents([("u", page("new rule"), NEW)], {"u"})
    assert worker.get_lastmods() == {"u": NEW}
    assert len(contents(db)) == 1 and "new rule" in contents(db)[0]


def test_pages_dropped_from_sitemap_are_deleted(worker, db):
    worker.sync_documents([("a", page("alpha"), OLD), ("b", page("beta"), OLD)], {"a", "b"})
    worker.sync_documents([], {"a"})
    assert list(worker.get_lastmods()) == ["a"]
    assert len(contents(db)) == 1


def test_failed_update_keeps_the_previous_version(worker, db, llm):
    worker.sync_documents([("u", page("old rule"), OLD)], {"u"})
    worker.sync_documents([("u", "<p>no title</p>", NEW)], {"u"})
    assert worker.get_lastmods() == {"u": OLD}
    assert "old rule" in contents(db)[0]
    assert db.scalars(select(Document)).one().title == "Bonds"
