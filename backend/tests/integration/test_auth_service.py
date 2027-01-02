from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from pydantic import SecretStr
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from sentinel.auth import service
from sentinel.auth.models import User, UserSession
from sentinel.auth.permissions import Role
from sentinel.auth.schemas import LoginRequest, UserCreate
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


def create_user(session: Session, email: str = EMAIL) -> User:
    data = UserCreate(email=email, name="Sam", role=Role.OPERATOR, password=SecretStr(PASSWORD))
    return service.create_user(session, data)


def log_in(session: Session, email: str = EMAIL, password: str = PASSWORD) -> str:
    _, token = service.log_in(session, LoginRequest(email=email, password=SecretStr(password)))
    return token


@pytest.fixture
def user(session: Session) -> User:
    return create_user(session)


def actions(session: Session) -> list[str]:
    return list(session.scalars(select(AuditEntry.action).order_by(AuditEntry.id)))


def fail_to_log_in(session: Session, times: int, email: str = EMAIL) -> None:
    for _ in range(times):
        with pytest.raises(NotSignedInError, match="email or password is wrong"):
            log_in(session, email, "wrong")


def test_login_and_logout(session: Session, user: User) -> None:
    token = log_in(session, "  SAM@Example.com ")
    assert service.find_user(session, token).id == user.id

    service.log_out(session, token)
    service.log_out(session, token)  # harmless the second time
    with pytest.raises(NotSignedInError):
        service.find_user(session, token)
    assert actions(session) == ["user_created", "login_succeeded", "logged_out"]


@pytest.mark.usefixtures("user")
def test_the_token_itself_is_not_stored(session: Session) -> None:
    token = log_in(session)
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
    token = log_in(session)
    session.execute(update(UserSession).values(expires_at=utc_now()))
    session.commit()
    with pytest.raises(NotSignedInError):
        service.find_user(session, token)

    log_in(session)
    assert len(session.scalars(select(UserSession)).all()) == 1


def test_a_role_change_applies_to_people_already_signed_in(session: Session, user: User) -> None:
    token = log_in(session)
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
        log_in(session, email)  # even with the right password


@pytest.mark.usefixtures("user")
@pytest.mark.parametrize("email", [EMAIL, "nobody@example.com"])
def test_guessing_many_times_at_once_does_not_help(
    session_factory: sessionmaker[Session], user: User, email: str
) -> None:
    def guess(_: int) -> type[Exception]:
        with session_factory() as session:
            try:
                log_in(session, email, "wrong")
            except (NotSignedInError, TooManyAttemptsError) as error:
                return type(error)
        raise AssertionError

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(guess, range(24)))
    assert results.count(NotSignedInError) == service.MAX_FAILED_LOGINS
    assert results.count(TooManyAttemptsError) == 24 - service.MAX_FAILED_LOGINS


def test_blocking_one_person_does_not_block_another(session: Session) -> None:
    create_user(session, "alex@example.com")
    fail_to_log_in(session, service.MAX_FAILED_LOGINS)
    log_in(session, "alex@example.com")


@pytest.mark.usefixtures("user")
def test_the_block_ends_by_itself(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    fail_to_log_in(session, service.MAX_FAILED_LOGINS)
    monkeypatch.setattr(service, "FAILED_LOGIN_WINDOW", timedelta(0))
    log_in(session)


@pytest.mark.usefixtures("user")
def test_a_successful_login_clears_earlier_failures(session: Session) -> None:
    for _ in range(2):
        fail_to_log_in(session, service.MAX_FAILED_LOGINS - 1)
        log_in(session)


@pytest.mark.usefixtures("user")
def test_one_account_per_email(session: Session) -> None:
    with pytest.raises(ConflictError):
        create_user(session, "Sam@Example.com")
    assert actions(session) == ["user_created"]  # the failed attempt left nothing behind
