"""Another company's service, which checks that a suburb exists. The bookings API pays to use it.

Kookaburra Parcels cannot see inside it. It has no metrics, and its logs are not collected, as
with any real supplier. The fault injector can make it slow.
"""

import asyncio
import random
from typing import Annotated

import structlog
import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel, Field

from kookaburra.logs import configure_logging

PORT = 8300
NORMAL_SECONDS = (0.005, 0.01)

log = structlog.get_logger()


class Delay(BaseModel):
    """How long an answer takes. Each one is somewhere between these two."""

    shortest: Annotated[float, Field(ge=0, le=60)]
    longest: Annotated[float, Field(ge=0, le=60)]


NORMAL = Delay(shortest=NORMAL_SECONDS[0], longest=NORMAL_SECONDS[1])


def create_app() -> FastAPI:
    app = FastAPI(title="Address lookup (simulated third party)")
    app.state.delay = NORMAL

    @app.get("/health")
    async def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.get("/suburbs/{name}")
    async def find_suburb(name: str) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        delay: Delay = app.state.delay
        await asyncio.sleep(random.uniform(delay.shortest, delay.longest))
        return {"suburb": name}

    @app.put("/delay")
    async def set_delay(delay: Delay) -> Delay:  # pyright: ignore[reportUnusedFunction]
        app.state.delay = delay
        log.info("delay_set", shortest=delay.shortest, longest=delay.longest)
        return delay

    return app


def main() -> None:
    configure_logging("address-lookup")
    uvicorn.run(create_app(), host="0.0.0.0", port=PORT, log_config=None, access_log=False)  # noqa: S104


if __name__ == "__main__":
    main()
