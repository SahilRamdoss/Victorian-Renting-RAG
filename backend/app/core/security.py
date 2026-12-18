from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

__ph = PasswordHasher()

def hash_password(password:str) -> str:
    return __ph.hash(password)

def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return __ph.verify(stored_hash, password)
    except VerifyMismatchError:
        return False

def needs_rehash(stored_hash: str) -> bool:
    return __ph.check_needs_rehash(stored_hash)