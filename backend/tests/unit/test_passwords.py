import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import pytest

from sentinel.auth import passwords
from sentinel.auth.passwords import AT_ONCE, hash_password, verify_password

PASSWORD = "correct horse battery"  # noqa: S105


def test_only_the_right_password_matches() -> None:
    stored = hash_password(PASSWORD)
    assert verify_password(PASSWORD, stored)
    assert not verify_password("Correct horse battery", stored)


def test_hashes_hide_the_password_and_never_repeat() -> None:
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first.startswith("$argon2id$")
    assert PASSWORD not in first
    assert first != second  # a random salt, so equal passwords cannot be spotted


@pytest.mark.parametrize("password", [PASSWORD, "no account has this password"])
def test_nothing_matches_a_missing_account(password: str) -> None:
    assert not verify_password(password, None)


def test_a_damaged_hash_is_a_failed_login_and_not_a_crash() -> None:
    assert not verify_password(PASSWORD, "not a hash")


def test_only_a_few_passwords_are_checked_at_the_same_moment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each check needs 64 MB, so a burst of sign-ins could otherwise use up all the memory."""
    lock, now, most = Lock(), 0, 0

    class CountingHasher:
        def verify(self, password_hash: str, password: str) -> bool:
            nonlocal now, most
            with lock:
                now += 1
                most = max(most, now)
            time.sleep(0.005)
            with lock:
                now -= 1
            return True

    monkeypatch.setattr(passwords, "_hasher", CountingHasher())
    with ThreadPoolExecutor(20) as pool:
        checks = [pool.submit(verify_password, PASSWORD, "a hash") for _ in range(40)]
    assert all(check.result() for check in checks)
    assert most == AT_ONCE
