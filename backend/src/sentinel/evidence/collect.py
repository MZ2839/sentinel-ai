"""Collects everything in the catalogue."""

from sentinel.evidence.catalogue import Metric, Service
from sentinel.evidence.items import EvidenceItem, Window
from sentinel.evidence.logs import collect_logs
from sentinel.evidence.metrics import collect_metric
from sentinel.evidence.sources import EvidenceSource


def collect_all(source: EvidenceSource, window: Window) -> list[EvidenceItem]:
    items = [collect_metric(source, metric, window) for metric in Metric]
    for service in Service:
        items += collect_logs(source, service, window)
    return items
