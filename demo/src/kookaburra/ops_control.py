"""The operations service: a short, fixed list of repairs that Sentinel may ask for.

Each action has its own route and does one thing. Nothing here takes a command, a script or the
name of a key. Its Redis user can delete the pause flag and the deployed settings, and leave or
withdraw a request for a restart. It could not pause the worker or deploy a setting even if this
code were wrong.

Replies say what was done and not whether it helped. Only measurements can show that.
"""

import os
import secrets
import time
from collections.abc import Callable
from typing import Annotated

import structlog
import uvicorn
from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from redis import Redis

from kookaburra.logs import configure_logging
from kookaburra.messages import PAUSED, connect
from kookaburra.settings import RESTART, SETTINGS

MIN_TOKEN_LENGTH = 32
# The API looks for a request every second.
RESTART_TAKEN_WITHIN = 4

log = structlog.get_logger()


class ActionResult(BaseModel):
    action: str
    changed: bool  # false when there was nothing to do, which makes repeating an action safe


def create_app(redis: Redis, token: str, wait: Callable[[float], None] = time.sleep) -> FastAPI:
    if len(token) < MIN_TOKEN_LENGTH:
        # An empty setting must stop the service and not leave it open to everyone.
        raise ValueError(f"The token must have at least {MIN_TOKEN_LENGTH} characters.")

    def check_token(
        sent: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
    ) -> None:
        # compare_digest takes the same time however much of the token is right.
        if sent is None or not secrets.compare_digest(sent.credentials.encode(), token.encode()):
            log.warning("action_refused")
            raise HTTPException(401, "A valid token is required.")

    app = FastAPI(title="Kookaburra operations (simulated)")
    actions = APIRouter(prefix="/actions", dependencies=[Depends(check_token)])

    @app.get("/health")
    def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @actions.post("/resume_worker")
    def resume_worker() -> ActionResult:  # pyright: ignore[reportUnusedFunction]
        changed = redis.delete(PAUSED) == 1
        log.info("action_done", action="resume_worker", changed=changed)
        return ActionResult(action="resume_worker", changed=changed)

    @actions.post("/restart_api")
    def restart_api() -> ActionResult:  # pyright: ignore[reportUnusedFunction]
        # The API removes this, stops itself, and Docker starts it again. The request would also end
        # by itself, in case this service is stopped while it waits.
        redis.set(RESTART, "1", ex=30)
        wait(RESTART_TAKEN_WITHIN)
        if redis.delete(RESTART):
            # Still there, so the API never saw it. It is withdrawn, or the API would restart later.
            log.warning("action_not_done", action="restart_api")
            raise HTTPException(409, "The API did not take the request. Nothing was restarted.")
        log.info("action_done", action="restart_api", changed=True)
        return ActionResult(action="restart_api", changed=True)

    @actions.post("/roll_back_configuration")
    def roll_back_configuration() -> ActionResult:  # pyright: ignore[reportUnusedFunction]
        changed = redis.delete(SETTINGS) == 1
        log.info("action_done", action="roll_back_configuration", changed=changed)
        return ActionResult(action="roll_back_configuration", changed=changed)

    app.include_router(actions)
    return app


def main() -> None:
    configure_logging("ops-control")
    app = create_app(connect(os.environ["REDIS_URL"]), os.environ["OPS_TOKEN"])
    uvicorn.run(app, host="0.0.0.0", port=8200, log_config=None, access_log=False)  # noqa: S104


if __name__ == "__main__":
    main()
