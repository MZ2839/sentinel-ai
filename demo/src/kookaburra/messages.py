"""The notification queue shared by the API and the worker: a Redis list."""

import json
import time
from typing import Any
from uuid import uuid4

from redis import Redis

QUEUE = "notifications"
# A message stays here while it is being sent, so a crash does not lose it.
IN_FLIGHT = "notifications:in-flight"
# While this key exists, the worker leaves the queue alone. It survives a restart.
PAUSED = "notifier:paused"


def connect(redis_url: str) -> Redis:
    return Redis.from_url(  # pyright: ignore[reportUnknownMemberType]
        redis_url, decode_responses=True, socket_timeout=5
    )


def new_message(parcel_id: str, **contact: str) -> str:
    message: dict[str, Any] = {
        "message_id": str(uuid4()),
        "parcel_id": parcel_id,
        "queued_at": time.time(),
        **contact,
    }
    return json.dumps(message)
