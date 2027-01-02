"""Saves the current evidence for tests to replay.

Start a fault, wait two or three minutes, then run this from `backend/`:
uv run python tests/recordings/record.py kp-q1
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx2

from sentinel.core.config import TelemetrySettings
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import Window
from sentinel.evidence.recording import Recorder
from sentinel.evidence.sources import LiveSource


def main() -> None:
    [name] = sys.argv[1:]
    settings = TelemetrySettings()
    now = datetime.now(UTC).replace(microsecond=0)
    with (
        httpx2.Client(base_url=settings.prometheus_url, timeout=10) as prometheus,
        httpx2.Client(base_url=settings.loki_url, timeout=10) as loki,
    ):
        recorder = Recorder(LiveSource(prometheus, loki), ended_at=now)
        collect_all(recorder, Window.ending(now))
    path = Path(__file__).with_name(f"{name}.json")
    path.write_text(recorder.recording.model_dump_json(indent=1) + "\n")
    print(f"Saved {path.name} ({path.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
