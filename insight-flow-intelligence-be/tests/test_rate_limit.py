from app.rate_limit import RateLimiter


def test_limits_each_key_separately():
    limiter = RateLimiter(limit=2, window_seconds=60)
    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("a") > 0
    assert limiter.retry_after("b") == 0


def test_window_expires(monkeypatch):
    import app.rate_limit as module

    now = [1000.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    limiter = RateLimiter(limit=1, window_seconds=10)
    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("a") == 10
    now[0] += 10
    assert limiter.retry_after("a") == 0


def test_zero_turns_the_limit_off():
    limiter = RateLimiter(limit=0)
    assert all(limiter.retry_after("a") == 0 for _ in range(100))


def test_old_keys_are_pruned(monkeypatch):
    import app.rate_limit as module

    now = [0.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    limiter = RateLimiter(limit=1, window_seconds=1, max_keys=2)
    limiter.retry_after("a")
    limiter.retry_after("b")
    now[0] = 5
    limiter.retry_after("c")
    assert set(limiter._hits) == {"c"}
