"""HTTP routes for signing in and out."""

from fastapi import APIRouter, Request, Response, status

from sentinel.api.dependencies import SESSION_COOKIE, CurrentUser, SessionDep
from sentinel.auth import service
from sentinel.auth.schemas import LoginRequest, UserOut

auth = APIRouter(prefix="/api/v1/auth", tags=["login"])


@auth.post("/login", response_model=UserOut)
def log_in(request: Request, response: Response, session: SessionDep, data: LoginRequest) -> object:
    user, token = service.log_in(session, data.email, data.password.get_secret_value())
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(service.SESSION_LIFETIME.total_seconds()),
        httponly=True,  # page scripts cannot read it
        secure=request.app.state.cookie_secure,
        samesite="strict",  # not sent with requests that other websites start
    )
    return user


@auth.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def log_out(request: Request, response: Response, session: SessionDep) -> None:
    if token := request.cookies.get(SESSION_COOKIE):
        service.log_out(session, token)
    response.delete_cookie(SESSION_COOKIE)


@auth.get("/me", response_model=UserOut)
def who_am_i(user: CurrentUser) -> object:
    return user
