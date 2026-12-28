import pytest
from sqlalchemy import select

from app.models import User

CREDS = {"username": "alice", "password": "correct horse"}


def test_signup_stores_a_hash_and_starts_a_session(client, db):
    r = client.post("/signup", json=CREDS)
    assert (r.status_code, r.json()) == (201, {"username": "alice"})
    cookie = r.headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ("httponly", "samesite=lax", "max-age=3600", "path=/"))
    assert db.scalar(select(User.password_hash)).startswith("$argon2")
    assert client.get("/me").json()["username"] == "alice"


def test_duplicate_username(client):
    client.post("/signup", json=CREDS)
    assert client.post("/signup", json=CREDS).status_code == 409


def test_login(client):
    client.post("/signup", json=CREDS)
    client.cookies.clear()
    assert client.post("/login", json=CREDS).status_code == 200
    assert client.get("/me").status_code == 200


@pytest.mark.parametrize("body", [
    {"username": "alice", "password": "wrong"}, {"username": "nobody", "password": "x"}])
def test_bad_credentials_get_the_same_401(client, body):
    client.post("/signup", json=CREDS)
    client.cookies.clear()
    r = client.post("/login", json=body)
    assert (r.status_code, r.json()["detail"]) == (401, "Invalid Username or Password.")
    assert "set-cookie" not in r.headers


@pytest.mark.parametrize("cookie", [None, "forged-session-id"])
def test_me_requires_a_real_session(client, cookie):
    if cookie:
        client.cookies.set("session_id", cookie)
    assert client.get("/me").status_code == 401


def test_logout_revokes_the_session_on_the_server(signed_in):
    c = signed_in()
    stolen = c.cookies["session_id"]
    assert c.post("/logout").json() == {"ok": True}
    c.cookies.set("session_id", stolen)
    assert c.get("/me").status_code == 401


def test_using_a_session_extends_it(signed_in, redis):
    c = signed_in()
    key = "session:" + c.cookies["session_id"]
    redis.expire(key, 5)
    c.get("/me")
    assert redis.ttl(key) > 3500


def test_expired_session_is_rejected(signed_in, redis):
    c = signed_in()
    redis.delete("session:" + c.cookies["session_id"])
    assert c.get("/me").status_code == 401


def test_login_is_rate_limited(client):
    codes = [client.post("/login", json=CREDS).status_code for _ in range(20)]
    assert set(codes) == {401}
    r = client.post("/login", json=CREDS)
    assert r.status_code == 429
    assert r.json()["error"].startswith("Rate limit exceeded")
    assert "retry-after" in r.headers


def test_empty_credentials_are_rejected(client):
    assert client.post("/signup", json={"username": "", "password": ""}).status_code == 422


def test_overlong_username_is_rejected(client):
    body = {"username": "a" * 65, "password": "correct horse"}
    assert client.post("/signup", json=body).status_code == 422
