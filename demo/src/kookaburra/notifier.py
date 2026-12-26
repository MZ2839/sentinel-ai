"""The notification worker. It takes booking messages from the queue and "sends" emails.

It has one deliberate weakness. An unexpected message stops the whole process, and because
delivery is at-least-once, the same message is waiting when it starts again.
"""

import json
import os
import random
import sys
import time
from collections.abc import Callable
from typing import Any, cast

import structlog
from prometheus_client import Counter, Histogram, start_http_server
from redis import Redis

from kookaburra.logs import configure_logging
from kookaburra.messages import IN_FLIGHT, PAUSED, QUEUE, connect

HEARTBEAT_SECONDS = 15

log = structlog.get_logger()

SENT = Counter("notifications_sent", "Notifications sent")
DELAY = Histogram(
    "notification_delay_seconds",
    "Time from booking to notification",
    buckets=(0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600),
)


def send_email(recipient: str) -> None:
    """Pretend to call a mail provider. One worker can send about nine a second."""
    time.sleep(random.uniform(0.08, 0.12))
    if random.random() < 0.01:  # harmless noise, as in real logs
        log.warning("mail_provider_retry", attempt=1)
        time.sleep(0.1)


class Notifier:
    def __init__(self, redis: Redis, send: Callable[[str], None] = send_email) -> None:
        self._redis = redis
        self._send = send
        self._paused = False
        self._sent_since_heartbeat = 0
        self._last_heartbeat = time.monotonic()

    def recover(self) -> None:
        """Put messages that were being sent when the process stopped back at the front."""
        count = 0
        while self._redis.lmove(IN_FLIGHT, QUEUE, "LEFT", "RIGHT") is not None:
            count += 1
        if count:
            log.info("unfinished_messages_requeued", count=count)

    def step(self, wait_seconds: int = 1) -> None:
        """Handle at most one message."""
        self._heartbeat()
        if self._check_paused():
            time.sleep(wait_seconds)
            return
        raw = self._redis.blmove(QUEUE, IN_FLIGHT, wait_seconds, "RIGHT", "LEFT")
        if raw is None:
            return
        self._deliver(json.loads(cast(str, raw)))
        self._redis.lrem(IN_FLIGHT, 1, cast(str, raw))

    def _deliver(self, message: dict[str, Any]) -> None:
        with structlog.contextvars.bound_contextvars(
            message_id=message["message_id"], parcel_id=message["parcel_id"]
        ):
            try:
                self._send(message["recipient_email"])
            except Exception:
                log.exception("notification_failed")
                raise
            delay = time.time() - message["queued_at"]
            log.info("notification_sent", delay_seconds=round(delay, 2))
        DELAY.observe(delay)
        SENT.inc()
        self._sent_since_heartbeat += 1

    def _check_paused(self) -> bool:
        paused = self._redis.get(PAUSED) is not None
        if paused != self._paused:
            log.info("consumption_paused" if paused else "consumption_resumed")
            self._paused = paused
        return paused

    def _heartbeat(self) -> None:
        now = time.monotonic()
        if now - self._last_heartbeat >= HEARTBEAT_SECONDS:
            log.info("heartbeat", sent=self._sent_since_heartbeat)
            self._last_heartbeat = now
            self._sent_since_heartbeat = 0


def main() -> None:
    configure_logging("notifier-worker")
    log.info("worker_started")
    start_http_server(9100)
    notifier = Notifier(connect(os.environ["REDIS_URL"]))
    try:
        notifier.recover()
        while True:
            notifier.step()
    except Exception as error:
        # Docker's restart policy starts the process again, waiting longer each time.
        log.critical("worker_stopped", error=repr(error))
        sys.exit(1)


if __name__ == "__main__":
    main()
