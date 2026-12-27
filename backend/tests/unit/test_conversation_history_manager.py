from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.models import Conversation, Message, Role
from app.modules.chatbot import conversation_history_manager as chm


@pytest.fixture
def titles(monkeypatch):
    """Records each title-generation call."""
    calls = []

    def respond(prompt):
        calls.append(prompt.to_messages()[-1].content)
        return AIMessage(content="Bond refund question")

    monkeypatch.setattr(chm, "ChatOpenAI", lambda **_: RunnableLambda(respond))
    monkeypatch.setattr(chm, "get_settings", lambda: SimpleNamespace(openai_api_key="sk-test"))
    return calls


@pytest.fixture
def manager(titles):
    return chm.ConversationHistoryManager()


def make_db(conversation=None):
    db = MagicMock()
    db.get.return_value = conversation

    def flush():   # emulate the database assigning a message id
        for c in db.add.call_args_list:
            if isinstance(c.args[0], Message):
                c.args[0].id = 7

    db.flush.side_effect = flush
    return db


def added(db, kind):
    return [c.args[0] for c in db.add.call_args_list if isinstance(c.args[0], kind)]


class TestSave:
    def test_new_conversation_gets_title_and_message(self, manager, titles):
        db = make_db()
        manager.save_to_history(db, "Can I get my bond back?", 1, "c1", Role.HUMAN)
        conv, = added(db, Conversation)
        msg, = added(db, Message)
        assert (conv.id, conv.user_id, conv.title) == ("c1", 1, "Bond refund question")
        assert (msg.conversation_id, msg.role, msg.content) == ("c1", Role.HUMAN, "Can I get my bond back?")
        assert "Can I get my bond back?" in titles[0]
        db.commit.assert_called_once()

    def test_existing_conversation_is_touched_not_retitled(self, manager, titles):
        conv = Conversation(id="c1", user_id=1, title="t")
        db = make_db(conv)
        manager.save_to_history(db, "more", 1, "c1", Role.HUMAN)
        assert titles == [] and added(db, Conversation) == []
        assert str(conv.updated_at) == "now()"

    def test_sources_are_linked_to_the_message(self, manager):
        db = make_db()
        manager.save_to_history(db, "answer", 1, "c1", Role.AI, {"u1", "u2"})
        rows = list(db.add_all.call_args.args[0])
        assert sorted((r.message_id, r.source) for r in rows) == [(7, "u1"), (7, "u2")]

    def test_no_sources(self, manager):
        db = make_db()
        manager.save_to_history(db, "q", 1, "c1", Role.HUMAN)
        assert list(db.add_all.call_args.args[0]) == []

    def test_other_users_conversation_is_rejected(self, manager):
        db = make_db(Conversation(id="c1", user_id=2, title="t"))
        with pytest.raises(PermissionError):
            manager.save_to_history(db, "x", 1, "c1", Role.HUMAN)
        db.add.assert_not_called()
        db.commit.assert_not_called()
        db.rollback.assert_called_once()

    def test_commit_failure_rolls_back(self, manager):
        db = make_db()
        db.commit.side_effect = RuntimeError("db down")
        with pytest.raises(RuntimeError):
            manager.save_to_history(db, "x", 1, "c1", Role.HUMAN)
        db.rollback.assert_called_once()


class TestRead:
    def test_history_listing(self, manager):
        db = MagicMock()
        db.execute.return_value.all.return_value = [
            SimpleNamespace(id="b", title="Newer"), SimpleNamespace(id="a", title="Older")]
        result = manager.get_conversation_history(db, 5)
        assert (result.user_id, result.conversation_ids, result.titles) == (5, ["b", "a"], ["Newer", "Older"])
        stmt = db.execute.call_args.args[0].compile()
        assert 5 in stmt.params.values()
        assert "updated_at DESC" in str(stmt)

    def test_empty_history(self, manager):
        db = MagicMock()
        db.execute.return_value.all.return_value = []
        assert manager.get_conversation_history(db, 5).conversation_ids == []

    def test_past_conversation_groups_sources_per_message(self, manager):
        def msg(i, role):
            return SimpleNamespace(id=i, role=role, content=f"m{i}", created_at=datetime(2026, 1, 1))

        q, a = msg(1, Role.HUMAN), msg(2, Role.AI)
        db = MagicMock()
        db.execute.return_value.all.return_value = [(q, None), (a, "u1"), (a, "u2")]
        result = manager.get_past_conversation(db, "c1", 1)
        assert [(m.id, m.role, m.content, m.sources) for m in result] == [
            (1, Role.HUMAN, "m1", []), (2, Role.AI, "m2", ["u1", "u2"])]

    def test_past_conversation_query_is_scoped_to_owner(self, manager):
        db = MagicMock()
        db.execute.return_value.all.return_value = []
        assert manager.get_past_conversation(db, "c1", 42) == []
        stmt = db.execute.call_args.args[0].compile()
        assert {"c1", 42} <= set(stmt.params.values())
        assert "user_id" in str(stmt).split("WHERE")[1]


class TestDelete:
    def test_owner_can_delete(self, manager):
        conv = Conversation(id="c1", user_id=1, title="t")
        db = make_db(conv)
        manager.delete_conversation(db, "c1", 1)
        db.delete.assert_called_once_with(conv)
        db.commit.assert_called_once()

    @pytest.mark.parametrize("conversation", [None, Conversation(id="c1", user_id=2, title="t")])
    def test_missing_or_foreign_conversation(self, manager, conversation):
        db = make_db(conversation)
        with pytest.raises(ValueError, match="not found"):
            manager.delete_conversation(db, "c1", 1)
        db.delete.assert_not_called()
        db.rollback.assert_called_once()
