import json
import secrets
from typing import Optional

from fastapi import HTTPException, Request

from app.core.config import get_settings
from app.core.redis_client import redis_client

COOKIE_NAME = "session_id"


class SessionManager:
    PREFIX = "session:"

    def __init__(self):
        self.__ttl = get_settings().session_ttl_seconds

    def create(self, user_id: int, username: str) -> str:
        session_id = secrets.token_urlsafe(32)  # 256 bits of randomness
        redis_client.set(
            self.PREFIX + session_id,
            json.dumps({"user_id": user_id, "username": username}),
            ex=self.__ttl,
        )
        return session_id

    def get(self, session_id: str) -> Optional[dict]:
        raw = redis_client.getex(self.PREFIX + session_id, ex=self.__ttl)
        return json.loads(raw) if raw else None

    def delete(self, session_id: str) -> None:
        redis_client.delete(self.PREFIX + session_id)


session_manager = SessionManager()


def get_current_user(request: Request) -> dict:
    session_id = request.cookies.get(COOKIE_NAME)
    session = session_manager.get(session_id) if session_id else None

    if session is None:
        raise HTTPException(status_code=401, detail="Not authenticated")

    return session