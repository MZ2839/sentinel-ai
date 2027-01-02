"""Password hashing with Argon2id, which is deliberately slow and memory-hungry to guess against."""

from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()
# Each check needs 64 MB. Without this limit, a burst of sign-ins used up the container's memory and
# stopped the API for everyone. The others wait, and a check takes well under a tenth of a second.
AT_ONCE = 4
_places = BoundedSemaphore(AT_ONCE)
# Checked when an email is unknown, so that a wrong email takes as long as a wrong password.
# Otherwise the response time would reveal which people have accounts.
_NOBODY = _hasher.hash("no account has this password")


def hash_password(password: str) -> str:
    with _places:
        return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Check a password. Pass None for the hash when there is no such account."""
    try:
        with _places:
            matches = _hasher.verify(password_hash or _NOBODY, password)
    except (VerificationError, InvalidHashError):
        return False
    return matches and password_hash is not None
