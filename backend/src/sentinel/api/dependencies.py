"""What routes need from a request: a database session and a person who is allowed to be there."""

from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from sentinel.auth.models import User
from sentinel.auth.permissions import Permission, is_allowed
from sentinel.auth.service import find_user
from sentinel.core.errors import PermissionDeniedError

SESSION_COOKIE = "sentinel_session"


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def reject_cross_site(request: Request) -> None:
    """Stop another website from making a signed-in person's browser change something here.

    Browsers label each request with where it came from, and page scripts cannot alter the label.
    Other programs do not send it, but they do not hold anyone's cookie either.
    """
    origin = request.headers.get("Sec-Fetch-Site", "none")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin not in {"same-origin", "none"}:
        raise PermissionDeniedError("Requests from other websites are not accepted.")


def get_current_user(request: Request, session: SessionDep) -> User:
    return find_user(session, request.cookies.get(SESSION_COOKIE))


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(permission: Permission) -> Callable[[User], User]:
    """Make a dependency that lets in only people whose role has this permission."""

    def check(user: CurrentUser) -> User:
        if not is_allowed(user.role, permission):
            raise PermissionDeniedError(f"The {user.role} role cannot do this.")
        return user

    return check
