from __future__ import annotations

import redis
from django.conf import settings
from rest_framework.throttling import BaseThrottle

from apps.pipeline.rate_limiter import RATE_LIMIT_LUA


class RedisSlidingWindowThrottle(BaseThrottle):
    redis_client: redis.Redis | None = None
    script = None

    def __init__(self) -> None:
        if self.__class__.redis_client is None:
            self.__class__.redis_client = redis.Redis.from_url(settings.REDIS_URL)
        if self.__class__.script is None:
            self.__class__.script = self.__class__.redis_client.register_script(RATE_LIMIT_LUA)
        self.redis = self.__class__.redis_client
        self._script = self.__class__.script
        self._wait = 0.0

    def allow_request(self, request, view) -> bool:
        limits = self._get_limits()
        if not limits:
            return True

        key_prefix = self._get_key_prefix(request)
        keys = [f"{key_prefix}:{name}" for name, _, _ in limits]
        keys.append(f"{key_prefix}:seq")

        try:
            now = self._redis_time()
            args = [now]
            for _, limit, window in limits:
                args.extend([limit, window])
            wait = float(self._script(keys=keys, args=args))
        except redis.RedisError:
            # Fail open if Redis is unavailable to avoid blocking the API.
            return True

        self._wait = max(0.0, wait)
        return wait <= 0

    def wait(self) -> float | None:
        return self._wait if self._wait > 0 else None

    def _get_key_prefix(self, request) -> str:
        if getattr(request, "user", None) and request.user.is_authenticated:
            ident = f"user:{request.user.pk}"
        else:
            ident = f"ip:{self._get_ident(request)}"
        key_prefix = getattr(settings, "API_RATE_LIMIT_KEY_PREFIX", "api:ratelimit")
        return f"{key_prefix}:{ident}"

    def _get_ident(self, request) -> str:
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR", "")

    def _get_limits(self) -> list[tuple[str, int, int]]:
        raw_limits = [
            ("per_second", settings.API_RATE_LIMIT_PER_SECOND, 1),
            ("per_minute", settings.API_RATE_LIMIT_PER_MINUTE, 60),
            ("per_hour", settings.API_RATE_LIMIT_PER_HOUR, 3600),
        ]
        return [(name, limit, window) for name, limit, window in raw_limits if limit > 0]

    def _redis_time(self) -> float:
        seconds, microseconds = self.redis.time()
        return float(seconds) + (float(microseconds) / 1_000_000.0)
