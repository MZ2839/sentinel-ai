import pytest
from fakeredis import FakeRedis
from redis import Redis


@pytest.fixture
def redis() -> Redis:
    return FakeRedis(decode_responses=True)
