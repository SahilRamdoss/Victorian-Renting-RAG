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
    def login(self, username: str, password: str, db: Session) -> bool:
        user = db.query(User).filter(User.username == username).first()

        stored_hash = user.password_hash if user else DUMMY_HASH
        password_ok = verify_password(stored_hash, password)

        if user is None or not password_ok:
            return False

        if needs_rehash(user.password_hash):
            try:
                user.password_hash = hash_password(password)
                db.commit()
            except Exception:
                db.rollback()
                logger.warning("Password rehash failed", exc_info=True)

        return True


    def signup(self, username: str, password: str, db: Session) -> bool:
        try:
            user = db.query(User).filter(User.username == username).first()

            if user is not None:
                return False

            password_hash = hash_password(password=password)

            db.add(User(username=username, password_hash=password_hash))
            db.commit()

            return True
        except Exception as e:
            db.rollback()
            raise e