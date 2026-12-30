from app.login_rate_limit import LoginRateLimiter


def test_account_and_ip_failures_trigger_limit_and_success_resets():
    limiter = LoginRateLimiter(
        account_max_attempts=3,
        ip_max_attempts=5,
        window_seconds=900,
        block_seconds=900,
    )

    limiter.record_failure("192.0.2.1", "admin")
    limiter.record_failure("192.0.2.1", "admin")
    assert not limiter.is_limited("192.0.2.1", "admin")

    limiter.record_failure("192.0.2.1", "admin")
    assert limiter.is_limited("192.0.2.1", "admin")

    limiter.record_success("192.0.2.1", "admin")
    assert not limiter.is_limited("192.0.2.1", "admin")


def test_identifiers_are_normalized_and_separate():
    limiter = LoginRateLimiter(
        account_max_attempts=2,
        ip_max_attempts=10,
        window_seconds=900,
        block_seconds=900,
    )

    limiter.record_failure("192.0.2.2", "  ADMIN ")
    limiter.record_failure("192.0.2.2", "admin")

    assert limiter.is_limited("192.0.2.2", "Admin")
    assert not limiter.is_limited("192.0.2.3", "other")
