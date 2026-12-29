"""Saves the evidence for every case that has a time and no recording yet.

Prometheus and Loki keep seven days, so a case has to be saved within a week of the moment it
describes. The simulated company must be running. From `backend/`:
uv run python ../evals/record.py
"""

import tomllib
from datetime import UTC, datetime
from pathlib import Path

import httpx2

from sentinel.core.config import TelemetrySettings
from sentinel.evidence.collect import collect_all
from sentinel.evidence.items import Window
from sentinel.evidence.recording import RecordedSource, Recorder
from sentinel.evidence.sources import LiveSource

FOLDER = Path(__file__).parent


def record(live: LiveSource, at: datetime, path: Path) -> None:
    recorder = Recorder(live, ended_at=at)
    items = collect_all(recorder, Window.ending(at))
    replayed = collect_all(RecordedSource(recorder.recording), Window.ending(at))
    if replayed != items:
        raise SystemExit(f"{path.name} does not replay as it was read, so it was not saved.")
    path.write_text(recorder.recording.model_dump_json(indent=1) + "\n")
    print(f"Saved {path.name}: {len(items)} items, {path.stat().st_size / 1024:.0f} KB")


def main() -> None:
    cases = tomllib.loads((FOLDER / "cases.toml").read_text())["cases"]
    settings = TelemetrySettings()
    (FOLDER / "recordings").mkdir(exist_ok=True)
    with (
        httpx2.Client(base_url=settings.prometheus_url, timeout=10) as prometheus,
        httpx2.Client(base_url=settings.loki_url, timeout=10) as loki,
    ):
        for case in cases:
            path = FOLDER / "recordings" / f"{case['id']}.json"
            if "at" in case and not path.exists():  # a saved recording is never replaced
                record(LiveSource(prometheus, loki), case["at"].astimezone(UTC), path)


if __name__ == "__main__":
    main()
