import time

import pytest
from fastapi.testclient import TestClient

from kookaburra.address_lookup import create_app


def test_it_answers_quickly_until_it_is_told_to_be_slow() -> None:
    client = TestClient(create_app())
    assert client.get("/suburbs/Battery%20Point").json() == {"suburb": "Battery Point"}
    assert client.put("/delay", json={"shortest": 0.2, "longest": 0.2}).is_success
    began = time.perf_counter()
    assert client.get("/suburbs/Fremantle").is_success
    assert time.perf_counter() - began >= 0.2


@pytest.mark.parametrize("seconds", [-1, 61, "x"])
def test_a_delay_has_limits(seconds: object) -> None:
    client = TestClient(create_app())
    assert client.put("/delay", json={"shortest": 0, "longest": seconds}).status_code == 422
