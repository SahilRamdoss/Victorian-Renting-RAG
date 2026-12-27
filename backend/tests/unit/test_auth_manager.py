from unittest.mock import MagicMock

import pytest

from app.models import User
from app.modules.authentication import auth_manager as am


@pytest.fixture
def manager():
    return am.AuthManager()


def make_db(user=None):
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = user
    return db


@pytest.fixture
def alice():
    return User(username="alice", password_hash=am.hash_password("correct horse"))


class TestLogin:
    def test_correct_password_returns_user(self, manager, alice):
        assert manager.login("alice", "correct horse", make_db(alice)) is alice

    def test_wrong_password_returns_none(self, manager, alice):
        db = make_db(alice)
        assert manager.login("alice", "wrong", db) is None
        db.commit.assert_not_called()

    def test_unknown_user_still_verifies_against_dummy_hash(self, manager, monkeypatch):
        # Guards the timing-attack defence: an unknown user must cost one verify.
        verify = MagicMock(return_value=False)
        monkeypatch.setattr(am, "verify_password", verify)
        assert manager.login("ghost", "pw", make_db(None)) is None
        verify.assert_called_once_with(am.DUMMY_HASH, "pw")

    def test_unknown_user_rejected_even_if_verify_succeeds(self, manager, monkeypatch):
        monkeypatch.setattr(am, "verify_password", lambda *_: True)
        assert manager.login("ghost", "dummy-password-for-timing", make_db(None)) is None

    def test_filters_on_the_supplied_username(self, manager):
        db = make_db(None)
        manager.login("bob", "pw", db)
        condition = db.query.return_value.filter.call_args.args[0]
        assert "bob" in condition.compile().params.values()

    def test_outdated_hash_is_upgraded(self, manager, alice, monkeypatch):
        monkeypatch.setattr(am, "needs_rehash", lambda _: True)
        old_hash = alice.password_hash
        db = make_db(alice)
        assert manager.login("alice", "correct horse", db) is alice
        assert alice.password_hash != old_hash
        assert am.verify_password(alice.password_hash, "correct horse")
        db.commit.assert_called_once()
        db.refresh.assert_called_once_with(alice)

    def test_current_hash_is_left_alone(self, manager, alice, monkeypatch):
        monkeypatch.setattr(am, "needs_rehash", lambda _: False)
        db = make_db(alice)
        manager.login("alice", "correct horse", db)
        db.commit.assert_not_called()

    def test_failed_rehash_does_not_block_login(self, manager, alice, monkeypatch):
        monkeypatch.setattr(am, "needs_rehash", lambda _: True)
        monkeypatch.setattr(am, "logger", MagicMock())
        db = make_db(alice)
        db.commit.side_effect = RuntimeError("db down")
        assert manager.login("alice", "correct horse", db) is alice
        db.rollback.assert_called_once()
        am.logger.warning.assert_called_once()


class TestSignup:
    def test_creates_user_with_hashed_password(self, manager):
        db = make_db(None)
        user = manager.signup("carol", "s3cret-pass", db)
        assert user.username == "carol"
        assert user.password_hash != "s3cret-pass"
        assert am.verify_password(user.password_hash, "s3cret-pass")
        db.add.assert_called_once_with(user)
        db.commit.assert_called_once()
        db.refresh.assert_called_once_with(user)

    def test_taken_username_returns_none(self, manager, alice):
        db = make_db(alice)
        assert manager.signup("alice", "whatever", db) is None
        db.add.assert_not_called()
        db.commit.assert_not_called()

    def test_database_error_rolls_back_and_propagates(self, manager):
        db = make_db(None)
        db.commit.side_effect = RuntimeError("unique violation")
        with pytest.raises(RuntimeError, match="unique violation"):
            manager.signup("carol", "s3cret-pass", db)
        db.rollback.assert_called_once()
