import time
from typing import Callable

import redis
from django.conf import settings

RATE_LIMIT_LUA = """
local now = tonumber(ARGV[1])
local max_wait_seconds = 0
local window_count = #KEYS - 1

for i = 1, window_count do
  local limit = tonumber(ARGV[2 + (i - 1) * 2])
  local window = tonumber(ARGV[3 + (i - 1) * 2])
  local key = KEYS[i]

  redis.call("ZREMRANGEBYSCORE", key, "-inf", now - window)
  local count = redis.call("ZCARD", key)
  if count >= limit then
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")[2]
    if oldest then
      local wait = (tonumber(oldest) + window) - now
      if wait > 0 then
        local wait_seconds = math.ceil(wait)
        if wait_seconds > max_wait_seconds then
          max_wait_seconds = wait_seconds
        end
      end
    end
  end
end

if max_wait_seconds <= 0 then
  local seq_key = KEYS[#KEYS]
  local seq = redis.call("INCR", seq_key)
  local member = tostring(now) .. ":" .. tostring(seq)
  for i = 1, window_count do
    local window = tonumber(ARGV[3 + (i - 1) * 2])
    local key = KEYS[i]
    redis.call("ZADD", key, now, member)
    redis.call("EXPIRE", key, window)
  end
end

return max_wait_seconds
"""


class MFAPIRateLimiter:
    LIMITS = [
        ("per_second", settings.API_RATE_LIMIT_PER_SECOND, 1),
        ("per_minute", settings.API_RATE_LIMIT_PER_MINUTE, 60),
        ("per_hour", settings.API_RATE_LIMIT_PER_HOUR, 3600),
    ]

    def __init__(
        self,
        redis_client: redis.Redis | None = None,
        key_prefix: str = "mfapi:ratelimit",
        sleep_func: Callable[[float], None] | None = None,
    ) -> None:
        self.redis = redis_client or redis.Redis.from_url(settings.REDIS_URL)
        self.key_prefix = key_prefix
        self.sleep_func = sleep_func or time.sleep
        self._script = self.redis.register_script(RATE_LIMIT_LUA)
        self._keys = [f"{self.key_prefix}:{name}" for name, _, _ in self.LIMITS]
        self._keys.append(f"{self.key_prefix}:seq")

    def _redis_time(self) -> float:
        seconds, microseconds = self.redis.time()
        return float(seconds) + (float(microseconds) / 1_000_000.0)

    def acquire(self) -> None:
        while True:
            now = self._redis_time()
            args = [now]
            for _, limit, window in self.LIMITS:
                args.extend([limit, window])
            wait = float(self._script(keys=self._keys, args=args))
            if wait <= 0:
                return
            self.sleep_func(wait)
