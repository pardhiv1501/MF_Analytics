import threading

import pytest

from apps.pipeline.rate_limiter import MFAPIRateLimiter


class FakeRedis:
    def __init__(self):
        self._zsets = {}
        self._seq = 0
        self._time = 0.0
        self._lock = threading.Lock()

    def time(self):
        with self._lock:
            seconds = int(self._time)
            microseconds = int((self._time - seconds) * 1_000_000)
            return seconds, microseconds

    def now(self) -> float:
        with self._lock:
            return self._time

    def advance(self, seconds: float) -> None:
        with self._lock:
            self._time += seconds

    def register_script(self, _script):
        def call(*, keys, args):
            with self._lock:
                now = float(args[0])
                max_wait = 0.0
                window_count = (len(args) - 1) // 2

                for i in range(window_count):
                    limit = int(args[1 + i * 2])
                    window = int(args[2 + i * 2])
                    key = keys[i]
                    zset = self._zsets.setdefault(key, [])
                    zset = [(score, member) for score, member in zset if score > now - window]
                    self._zsets[key] = zset
                    count = len(zset)
                    if count >= limit:
                        oldest_score = min(score for score, _ in zset)
                        wait = (oldest_score + window) - now
                        if wait > max_wait:
                            max_wait = wait

                if max_wait <= 0:
                    self._seq += 1
                    member = f"{now}:{self._seq}"
                    for i in range(window_count):
                        window = int(args[2 + i * 2])
                        key = keys[i]
                        zset = self._zsets.setdefault(key, [])
                        zset.append((now, member))
                        self._zsets[key] = zset

                if max_wait < 0:
                    max_wait = 0.0

                return max_wait

        return call


def test_rate_limiter_waits_for_second_limit():
    fake_redis = FakeRedis()
    waits = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        fake_redis.advance(seconds)

    limiter = MFAPIRateLimiter(redis_client=fake_redis, sleep_func=sleep)

    limiter.acquire()
    limiter.acquire()
    limiter.acquire()

    assert waits == [pytest.approx(1.0)]


def test_rate_limiter_waits_for_minute_limit(monkeypatch):
    fake_redis = FakeRedis()
    waits = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        fake_redis.advance(seconds)

    monkeypatch.setattr(MFAPIRateLimiter, "LIMITS", [("per_minute", 2, 60)])
    limiter = MFAPIRateLimiter(redis_client=fake_redis, sleep_func=sleep)

    limiter.acquire()
    limiter.acquire()
    limiter.acquire()

    assert waits == [pytest.approx(60.0)]


def test_rate_limiter_state_persists_across_instances():
    fake_redis = FakeRedis()
    waits = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        fake_redis.advance(seconds)

    limiter_one = MFAPIRateLimiter(redis_client=fake_redis, sleep_func=sleep)
    limiter_one.acquire()
    limiter_one.acquire()

    limiter_two = MFAPIRateLimiter(redis_client=fake_redis, sleep_func=sleep)
    limiter_two.acquire()

    assert waits == [pytest.approx(1.0)]


def test_rate_limiter_concurrency_respects_limits(monkeypatch):
    fake_redis = FakeRedis()

    def sleep(seconds: float) -> None:
        fake_redis.advance(seconds)

    monkeypatch.setattr(MFAPIRateLimiter, "LIMITS", [("per_second", 2, 1)])
    limiter = MFAPIRateLimiter(redis_client=fake_redis, sleep_func=sleep)

    barrier = threading.Barrier(10)
    results = []
    lock = threading.Lock()

    def worker():
        barrier.wait()
        limiter.acquire()
        with lock:
            results.append(fake_redis.now())

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    results.sort()
    for idx, timestamp in enumerate(results):
        window_count = sum(1 for value in results if timestamp <= value < timestamp + 1)
        assert window_count <= 2
