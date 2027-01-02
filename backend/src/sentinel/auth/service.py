"""Accounts and login sessions."""

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sentinel.auth.models import User, UserSession
from sentinel.auth.passwords import hash_password, verify_password
from sentinel.auth.schemas import LoginRequest, UserCreate
from sentinel.core.audit import AuditAction, AuditEntry, record
from sentinel.core.db import utc_now
from sentinel.core.errors import ConflictError, NotSignedInError, TooManyAttemptsError

SESSION_LIFETIME = timedelta(hours=12)
MAX_FAILED_LOGINS = 5
FAILED_LOGIN_WINDOW = timedelta(minutes=15)


def create_user(session: Session, data: UserCreate) -> User:
    user = User(
        email=data.email,
        name=data.name,
        role=data.role,
        password_hash=hash_password(data.password.get_secret_value()),
    )
    session.add(user)
    record(session, AuditAction.USER_CREATED, "user", data.email, role=data.role)
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ConflictError(f"There is already an account for {data.email}.") from error
    return user


def log_in(session: Session, data: LoginRequest) -> tuple[User, str]:
    """Return the user and a new session token. The token is not stored and cannot be recovered."""
    email = data.email
    # One attempt at a time for each email, until the commit. Otherwise many guesses sent at the
    # same moment would all be allowed before the first failure has been counted.
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(email, 0))))
    if _recent_failures(session, email) >= MAX_FAILED_LOGINS:
        raise TooManyAttemptsError("Too many failed logins. Wait 15 minutes and try again.")

    user = session.scalar(select(User).where(User.email == email))
    password = data.password.get_secret_value()
    if not verify_password(password, user.password_hash if user else None) or user is None:
        record(session, AuditAction.LOGIN_FAILED, "user", email)
        session.commit()
        # The same message either way, so that it does not reveal who has an account.
        raise NotSignedInError("The email or password is wrong.")

    token = secrets.token_urlsafe(32)
    now = utc_now()
    session.execute(delete(UserSession).where(UserSession.expires_at <= now))
    session.add(
        UserSession(token_hash=_hash(token), user_id=user.id, expires_at=now + SESSION_LIFETIME)
    )
    record(session, AuditAction.LOGIN_SUCCEEDED, "user", email, actor_id=user.id)
    session.commit()
    return user, token


def find_user(session: Session, token: str | None) -> User:
    """Return the person a session token belongs to, with their role as it is now."""
    user = token and session.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(UserSession.token_hash == _hash(token), UserSession.expires_at > utc_now())
    )
    if not user:
        raise NotSignedInError("Sign in first.")
    return user


def log_out(session: Session, token: str) -> None:
    """End a session. Does nothing if it has already ended."""
    login = session.get(UserSession, _hash(token))
    if login is not None:
        record(session, AuditAction.LOGGED_OUT, "user", login.user.email, actor_id=login.user_id)
        session.delete(login)
        session.commit()


def _recent_failures(session: Session, email: str) -> int:
    """Count failed logins in the last 15 minutes, starting again after each successful one.

    The audit log already has this information, and every API process can see it.
    """
    entries = (AuditEntry.object_type == "user", AuditEntry.object_id == email)
    last_success = (
        select(func.coalesce(func.max(AuditEntry.id), 0))
        .where(AuditEntry.action == AuditAction.LOGIN_SUCCEEDED, *entries)
        .scalar_subquery()
    )
    failures = select(func.count()).where(
        AuditEntry.action == AuditAction.LOGIN_FAILED,
        *entries,
        AuditEntry.created_at > utc_now() - FAILED_LOGIN_WINDOW,
        AuditEntry.id > last_success,
    )
    return session.scalar(failures) or 0


def _hash(token: str) -> str:
    # A fast hash is safe here. Passwords can be guessed, but not 256 random bits.
    return hashlib.sha256(token.encode()).hexdigest()
