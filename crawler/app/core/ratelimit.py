"""令牌桶限流器：按平台控制 QPS，避免触发风控。"""
import threading
import time


class TokenBucket:
    """简单的令牌桶，阻塞式获取。

    rate: 每秒补充的令牌数（即目标 QPS）
    burst: 桶容量，默认取 max(1, rate)
    """

    def __init__(self, rate: float, burst: float | None = None):
        self.rate = max(rate, 0.01)
        self.capacity = burst if burst is not None else max(1.0, rate)
        self._tokens = self.capacity
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, n: float = 1.0) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self._last
                self._last = now
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
                if self._tokens >= n:
                    self._tokens -= n
                    return
                need = n - self._tokens
                wait = need / self.rate
            time.sleep(min(wait, 2.0))


_buckets: dict[str, TokenBucket] = {}
_buckets_lock = threading.Lock()


def bucket_for(name: str, qps: float) -> TokenBucket:
    """按名字复用令牌桶，qps 变化时重建。"""
    with _buckets_lock:
        b = _buckets.get(name)
        if b is None or abs(b.rate - qps) > 1e-6:
            b = TokenBucket(qps)
            _buckets[name] = b
        return b
