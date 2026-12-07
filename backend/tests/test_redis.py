import os
from concurrent.futures import ThreadPoolExecutor
import fakeredis
import pytest
from fastapi import HTTPException
from redis import Redis
from redis.exceptions import ConnectionError
from app.cache import Store


@pytest.fixture
def store():
    result = Store()
    result.memory = False
    # CI can exercise a dedicated real Redis; locally execute the same Lua in fakeredis+lupa.
    url = os.environ.get("TEST_REDIS_URL")
    result.client = (
        Redis.from_url(url, decode_responses=True)
        if url
        else fakeredis.FakeRedis(decode_responses=True)
    )
    if url and result.client.connection_pool.connection_kwargs.get("db") != 15:
        raise RuntimeError("Redis integration tests require dedicated DB 15")
    if url:
        result.client.flushdb()
    yield result
    if url:
        result.client.flushdb()


def test_redis_lua_rotation_and_replay(store):
    store.set("session:family", "session-value", 60)
    store.set("refresh:old", "family", 60)
    assert store.rotate("old", "new", 60) == "family"
    assert store.get("refresh:old") is None
    assert store.get("refresh:new") == "family"
    assert not store.rotate("old", "attacker", 60)
    assert store.get("session:family") is None
    assert not store.rotate("new", "next", 60)


def test_redis_lua_concurrent_consume(store):
    store.set("session:family", "session-value", 60)
    store.set("refresh:old", "family", 60)
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda n: store.rotate("old", f"new{n}", 60), range(2)))
    assert result.count("family") == 1
    assert not store.get("session:family")


def test_redis_counter_fixed_expiry(store):
    assert store.hit("counter", 60) == 1
    assert store.hit("counter", 60) == 2
    assert 0 < store.client.ttl("counter") <= 60


def test_redis_failure_is_closed(store, monkeypatch):
    def broken(*args, **kwargs):
        raise ConnectionError("test outage")

    monkeypatch.setattr(store.client, "get", broken)
    with pytest.raises(HTTPException) as exc:
        store.get("session:missing")
    assert exc.value.status_code == 503
