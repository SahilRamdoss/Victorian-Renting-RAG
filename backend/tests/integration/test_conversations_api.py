import uuid

from sqlalchemy import func, select

from app.models import Message, MessageSource


def chat(c, query, conversation_id=None):
    body = {"query": query}
    if conversation_id:
        body["conversation_id"] = conversation_id
    r = c.post("/chat", json=body)
    assert r.status_code == 200
    return r.json()["conversation_id"]


def listing(c):
    return c.post("/conversation_history").json()["conversation_ids"]


def past(c, cid):
    return c.post("/pastConversation", json={"conversation_id": cid})


def delete(c, cid):
    return c.post("/deleteChat", json={"conversation_id": cid})


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_all_routes_require_login(client):
    cid = str(uuid.uuid4())
    assert client.post("/conversation_history").status_code == 401
    assert past(client, cid).status_code == 401
    assert delete(client, cid).status_code == 401


def test_most_recently_used_conversation_is_listed_first(signed_in, corpus):
    c = signed_in()
    first, second = chat(c, "one"), chat(c, "two")
    assert listing(c) == [second, first]
    chat(c, "more", first)
    assert listing(c) == [first, second]


def test_past_conversation_has_messages_and_sources(signed_in, corpus):
    c = signed_in()
    data = past(c, chat(c, "What is a bond?")).json()
    assert [(m["role"], m["content"]) for m in data] == [
        ("human", "What is a bond?"), ("ai", "A bond is a security deposit.")]
    assert data[0]["sources"] == [] and len(data[1]["sources"]) == 3


def test_reopening_a_chat_restores_the_agents_memory(signed_in, corpus, agent, llm):
    c = signed_in()
    cid = chat(c, "What is a bond?")
    agent.delete_conversation_memory(cid)        # as after a server restart
    past(c, cid)
    chat(c, "How much is it?", cid)
    condense = next(p for kind, p in llm.calls if kind == "condense")
    assert "What is a bond?" in condense


def test_users_only_see_their_own_conversations(signed_in, corpus, db):
    alice, bob = signed_in("alice"), signed_in("bob")
    cid = chat(alice, "private question")
    assert listing(bob) == []
    assert past(bob, cid).json() == []
    assert delete(bob, cid).status_code == 404
    assert listing(alice) == [cid]
    assert count(db, Message) == 2


def test_delete_removes_messages_sources_and_memory(signed_in, corpus, db, llm):
    c = signed_in()
    cid = chat(c, "What is a bond?")
    assert delete(c, cid).status_code == 204
    assert listing(c) == []
    assert count(db, Message) == 0 and count(db, MessageSource) == 0
    llm.calls.clear()
    chat(c, "fresh start", cid)
    assert llm.count("condense") == 0


def test_delete_unknown_conversation(signed_in):
    assert delete(signed_in(), str(uuid.uuid4())).status_code == 404
