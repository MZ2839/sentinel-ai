import pytest

from sentinel.auth.passwords import hash_password, verify_password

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
