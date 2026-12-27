"""Prints the evidence for the last five minutes: `uv run python -m sentinel.evidence`."""

from datetime import UTC, datetime

import httpx2

from sentinel.core.config import TelemetrySettings
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import Window
from sentinel.evidence.sources import LiveSource


def main() -> None:
    settings = TelemetrySettings()
    window = Window.ending(datetime.now(UTC))
    with (
        httpx2.Client(base_url=settings.prometheus_url, timeout=10) as prometheus,
        httpx2.Client(base_url=settings.loki_url, timeout=10) as loki,
    ):
        items = collect_all(LiveSource(prometheus, loki), window)
    for number, item in enumerate(items, start=1):
        print(f"[{number}] {item.source_ref}\n{item.content}\n")


if __name__ == "__main__":
    main()
