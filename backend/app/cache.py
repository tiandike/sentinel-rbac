"""Redis is mandatory in production. In-memory mode is explicitly single-process development only."""

import hashlib
import threading
import time
from functools import lru_cache
from redis import Redis
from redis.exceptions import RedisError
from .config import get_settings
from .errors import fail


class Store:
    def __init__(self):
        self.memory = get_settings().cache_backend == "memory"
        self.client = (
            None
            if self.memory
            else Redis.from_url(
                get_settings().redis_url,
                decode_responses=True,
                socket_timeout=2,
                socket_connect_timeout=2,
            )
        )
        self.data = {}
        self.lock = threading.RLock()

    def _get(self, key):
        value = self.data.get(key)
        if value and value[1] > time.time():
            return value[0]
        self.data.pop(key, None)
        return None

    def get(self, key):
        try:
            if not self.memory:
                return self.client.get(key)
            with self.lock:
                return self._get(key)
        except RedisError:
            fail(503, "SESSION_STORE_UNAVAILABLE", "会话服务暂时不可用，请稍后重试")

    def set(self, key, value, ttl):
        try:
            if not self.memory:
                self.client.set(key, value, ex=ttl)
            else:
                with self.lock:
                    self.data[key] = (value, time.time() + ttl)
        except RedisError:
            fail(503, "SESSION_STORE_UNAVAILABLE", "会话服务暂时不可用")

    def delete(self, key):
        try:
            if not self.memory:
                self.client.delete(key)
            else:
                with self.lock:
                    self.data.pop(key, None)
        except RedisError:
            fail(503, "SESSION_STORE_UNAVAILABLE", "会话服务暂时不可用")

    def hit(self, key, ttl):
        try:
            if not self.memory:
                return int(
                    self.client.eval(
                        "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n",
                        1,
                        key,
                        ttl,
                    )
                )
            with self.lock:
                n = int(self._get(key) or 0) + 1
                old = self.data.get(key)
                self.data[key] = (str(n), old[1] if old else time.time() + ttl)
                return n
        except RedisError:
            fail(503, "SESSION_STORE_UNAVAILABLE", "会话服务暂时不可用")

    def rotate(self, old_hash, new_hash, ttl):
        """Atomic consume + replacement; replay revokes the entire session family."""
        try:
            if not self.memory:
                script = """
                local sid=redis.call('GET','refresh:'..ARGV[1])
                if not sid then
                  local used=redis.call('GET','used:'..ARGV[1])
                  if used then redis.call('DEL','session:'..used) end
                  return false
                end
                redis.call('DEL','refresh:'..ARGV[1])
                redis.call('SET','used:'..ARGV[1],sid,'EX',ARGV[3])
                if not redis.call('GET','session:'..sid) then return false end
                redis.call('SET','refresh:'..ARGV[2],sid,'EX',ARGV[3])
                return sid
                """
                return self.client.eval(script, 0, old_hash, new_hash, ttl)
            with self.lock:
                sid = self._get("refresh:" + old_hash)
                if not sid:
                    used = self._get("used:" + old_hash)
                    if used:
                        self.data.pop("session:" + used, None)
                    return None
                self.data.pop("refresh:" + old_hash, None)
                self.set("used:" + old_hash, sid, ttl)
                if not self._get("session:" + sid):
                    return None
                self.set("refresh:" + new_hash, sid, ttl)
                return sid
        except RedisError:
            fail(503, "SESSION_STORE_UNAVAILABLE", "会话服务暂时不可用")

    def ping(self):
        return True if self.memory else self.client.ping()


def digest(value: str):
    return hashlib.sha256(value.encode()).hexdigest()


@lru_cache
def get_store():
    return Store()
