"""Collects everything in the catalogue."""

from collections.abc import Iterable

from sentinel.evidence.catalogue import Metric, Service
from sentinel.evidence.items import EvidenceItem, Window
from sentinel.evidence.logs import collect_logs
from sentinel.evidence.metrics import collect_metric
from sentinel.evidence.sources import EvidenceSource


def collect_all(
    source: EvidenceSource, window: Window, metrics: Iterable[Metric] = Metric
) -> list[EvidenceItem]:
    """Name the metrics only to leave out those that an old recording cannot know about."""
    items = [collect_metric(source, metric, window) for metric in metrics]
    for service in Service:
        items += collect_logs(source, service, window)
    return items
