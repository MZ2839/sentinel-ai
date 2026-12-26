from collections.abc import Iterator
from datetime import timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from sentinel.auth import service
from sentinel.auth.models import User, UserSession
from sentinel.auth.permissions import Role
from sentinel.core.audit import AuditEntry
from sentinel.core.db import utc_now
from sentinel.core.errors import ConflictError, NotSignedInError, TooManyAttemptsError

pytestmark = pytest.mark.integration

EMAIL = "sam@example.com"
PASSWORD = "correct horse battery"  # noqa: S105


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture
def user(session: Session) -> User:
    return service.create_user(session, EMAIL, "Sam", Role.OPERATOR, PASSWORD)


def actions(session: Session) -> list[str]:
    return list(session.scalars(select(AuditEntry.action).order_by(AuditEntry.id)))


def fail_to_log_in(session: Session, times: int, email: str = EMAIL) -> None:
    for _ in range(times):
        with pytest.raises(NotSignedInError, match="email or password is wrong"):
            service.log_in(session, email, "wrong")


def test_login_and_logout(session: Session, user: User) -> None:
    _, token = service.log_in(session, "  SAM@Example.com ", PASSWORD)
    assert service.find_user(session, token).id == user.id

    service.log_out(session, token)
    service.log_out(session, token)  # harmless the second time
    with pytest.raises(NotSignedInError):
        service.find_user(session, token)
    assert actions(session) == ["user_created", "login_succeeded", "logged_out"]


@pytest.mark.usefixtures("user")
def test_the_token_itself_is_not_stored(session: Session) -> None:
    _, token = service.log_in(session, EMAIL, PASSWORD)
    stored = session.scalars(select(UserSession.token_hash)).one()
    assert stored != token
    with pytest.raises(NotSignedInError):
        service.find_user(session, stored)


@pytest.mark.parametrize("token", [None, "", "made up"])
@pytest.mark.usefixtures("user")
def test_invalid_tokens_are_refused(session: Session, token: str | None) -> None:
    with pytest.raises(NotSignedInError):
        service.find_user(session, token)


@pytest.mark.usefixtures("user")
def test_sessions_expire_and_are_cleaned_up(session: Session) -> None:
    _, token = service.log_in(session, EMAIL, PASSWORD)
    session.execute(update(UserSession).values(expires_at=utc_now()))
    session.commit()
    with pytest.raises(NotSignedInError):
        service.find_user(session, token)

    service.log_in(session, EMAIL, PASSWORD)
    assert len(session.scalars(select(UserSession)).all()) == 1


def test_a_role_change_applies_to_people_already_signed_in(session: Session, user: User) -> None:
    _, token = service.log_in(session, EMAIL, PASSWORD)
    session.execute(update(User).values(role=Role.VIEWER))
    session.commit()
    session.expire_all()
    assert service.find_user(session, token).role is Role.VIEWER


@pytest.mark.usefixtures("user")
@pytest.mark.parametrize("email", [EMAIL, "nobody@example.com"])
def test_repeated_failures_are_blocked_whether_or_not_the_account_exists(
    session: Session, email: str
) -> None:
    fail_to_log_in(session, service.MAX_FAILED_LOGINS, email)
    with pytest.raises(TooManyAttemptsError):
        service.log_in(session, email, PASSWORD)  # even with the right password


@pytest.mark.usefixtures("user")
def test_blocking_one_person_does_not_block_another(session: Session) -> None:
    service.create_user(session, "alex@example.com", "Alex", Role.VIEWER, PASSWORD)
    fail_to_log_in(session, service.MAX_FAILED_LOGINS)
    service.log_in(session, "alex@example.com", PASSWORD)


@pytest.mark.usefixtures("user")
def test_the_block_ends_by_itself(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    fail_to_log_in(session, service.MAX_FAILED_LOGINS)
    monkeypatch.setattr(service, "FAILED_LOGIN_WINDOW", timedelta(0))
    service.log_in(session, EMAIL, PASSWORD)


@pytest.mark.usefixtures("user")
def test_a_successful_login_clears_earlier_failures(session: Session) -> None:
    for _ in range(2):
        fail_to_log_in(session, service.MAX_FAILED_LOGINS - 1)
        service.log_in(session, EMAIL, PASSWORD)


@pytest.mark.usefixtures("user")
def test_one_account_per_email(session: Session) -> None:
    with pytest.raises(ConflictError):
        service.create_user(session, "Sam@Example.com", "Other Sam", Role.APPROVER, PASSWORD)
    assert actions(session) == ["user_created"]  # the failed attempt left nothing behind
