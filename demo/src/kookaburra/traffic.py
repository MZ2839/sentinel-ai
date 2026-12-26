"""Simulated customers, who book and track parcels at a steady average rate."""

import os
import random
from threading import Event

import httpx2
import structlog

from kookaburra.logs import configure_logging

NAMES = ("amelia", "banjo", "charlie", "dimitri", "evie", "farah", "george", "hana")
SUBURBS = ("Fremantle", "Newtown", "Fitzroy", "Glenelg", "Paddington", "Battery Point")

log = structlog.get_logger()


def send_traffic(client: httpx2.Client, bookings_per_second: float, stop: Event) -> None:
    """Book parcels until told to stop. Some customers check their parcel straight away."""
    # Random gaps make arrivals bunch up and thin out, as real ones do.
    while not stop.wait(random.expovariate(bookings_per_second)):
        try:
            booking = client.post(
                "/parcels",
                json={
                    "recipient_email": f"{random.choice(NAMES)}@example.com",
                    "suburb": random.choice(SUBURBS),
                },
            )
            if booking.is_success and random.random() < 0.3:
                client.get(f"/parcels/{booking.json()['id']}")
        except httpx2.HTTPError as error:
            log.warning("request_failed", error=repr(error))


def main() -> None:
    configure_logging("traffic")
    with httpx2.Client(base_url=os.environ["PARCELS_API_URL"], timeout=5) as client:
        send_traffic(client, float(os.environ["BOOKINGS_PER_SECOND"]), Event())


if __name__ == "__main__":
    main()
