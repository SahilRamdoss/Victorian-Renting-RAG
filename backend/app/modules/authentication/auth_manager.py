from sqlalchemy.orm import Session
from app.core.security import hash_password, verify_password, needs_rehash
from app.core.monitoring import get_logger
from app.models import User
from fastapi import HTTPException

DUMMY_HASH = hash_password("dummy-password-for-timing")
logger = get_logger()


class InvalidCredentialsError(Exception):
    pass


class AuthManager:
    def login(self, username: str, password: str, db: Session) -> User | None:
        user = db.query(User).filter(User.username == username).first()

        stored_hash = user.password_hash if user else DUMMY_HASH
        password_ok = verify_password(stored_hash, password)

        if user is None or not password_ok:
            return None

        if needs_rehash(user.password_hash):
            try:
                user.password_hash = hash_password(password)
                db.commit()
                db.refresh(user)
            except Exception:
                db.rollback()
                logger.warning("Password rehash failed", exc_info=True)

        return user


    def signup(self, username: str, password: str, db: Session) -> User | None:
        try:
            existing = db.query(User).filter(User.username == username).first()

            if existing is not None:
                return None

            password_hash = hash_password(password=password)

            user = User(username=username, password_hash=password_hash)
            db.add(user)
            db.commit()
            db.refresh(user)

            return user
        except Exception as e:
            db.rollback()
            raise e