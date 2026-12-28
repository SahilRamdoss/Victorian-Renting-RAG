import uuid

import pytest
from sqlalchemy import select

from app.models import Conversation, Message, MessageSource, Role


def ask(c, query, conversation_id=None):
    body = {"query": query}
    if conversation_id:
        body["conversation_id"] = conversation_id
    return c.post("/chat", json=body)


def messages(db):
    return db.scalars(select(Message).order_by(Message.id)).all()


def test_requires_login(client, llm):
    assert ask(client, "What is a bond?").status_code == 401
    assert llm.calls == []


@pytest.mark.parametrize("body", [
    {}, {"query": ""}, {"query": "x" * 10001}, {"query": "hi", "conversation_id": "nope"}])
def test_invalid_requests(signed_in, body):
    assert signed_in().post("/chat", json=body).status_code == 422


def test_answer_is_returned_and_saved(signed_in, corpus, db):
    r = ask(signed_in(), "What is a bond?")
    data = r.json()
    assert r.status_code == 200
    assert data["response"] == "A bond is a security deposit."
    assert sorted(data["sources"]) == ["https://x/0", "https://x/1", "https://x/2"]
    assert data["error"] is None

    conversation = db.scalars(select(Conversation)).one()
    assert (conversation.id, conversation.title) == (data["conversation_id"], "Bond question")
    assert [(m.role, m.content) for m in messages(db)] == [
        (Role.HUMAN, "What is a bond?"), (Role.AI, "A bond is a security deposit.")]
    assert len(db.scalars(select(MessageSource)).all()) == 3


def test_follow_up_uses_the_same_conversation(signed_in, corpus, db, llm):
    c = signed_in()
    cid = ask(c, "What is a bond?").json()["conversation_id"]
    assert ask(c, "How much is it?", cid).json()["conversation_id"] == cid
    assert llm.count("condense") == 1
    assert llm.count("title") == 1
    assert len(messages(db)) == 4


def test_pii_is_not_stored_or_sent_to_the_model(signed_in, corpus, db, llm):
    ask(signed_in(), "Email me at a@b.com about my bond")
    assert "a@b.com" not in messages(db)[0].content
    assert all("a@b.com" not in prompt for _, prompt in llm.calls)


def test_repeat_question_is_served_from_redis(signed_in, corpus, llm):
    ask(signed_in("alice"), "What is a bond?")
    r = ask(signed_in("bob"), "  WHAT IS A BOND?  ")
    assert r.json()["model_used"] == "cache"
    assert llm.count("answer") == 1


def test_model_outage_gives_a_polite_reply(signed_in, corpus, db, llm):
    llm.replies["answer"] = RuntimeError("openai down")
    r = ask(signed_in(), "What is a bond?")
    assert r.status_code == 200 and r.json()["model_used"] == "error_handler"
    assert messages(db)[-1].content.startswith("I'm sorry")


def test_unexpected_failure_returns_error_response(signed_in, llm):
    llm.replies["title"] = RuntimeError("title model down")
    cid = str(uuid.uuid4())
    r = ask(signed_in(), "What is a bond?", cid)
    assert r.status_code == 200
    assert r.json()["extra_data"] == {"conversation_id": cid}
    assert "title model down" not in r.text


def test_another_user_cannot_post_into_my_conversation(signed_in, corpus, db, llm):
    cid = ask(signed_in("alice"), "my private question").json()["conversation_id"]
    llm.calls.clear()
    r = ask(signed_in("bob"), "What did I just ask?", cid)
    assert "error_response" in r.json()
    assert "private" not in r.text
    assert llm.calls == []
    assert len(messages(db)) == 2

