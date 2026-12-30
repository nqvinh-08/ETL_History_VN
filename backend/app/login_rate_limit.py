from collections import defaultdict, deque
from threading import Lock
from time import monotonic


class LoginRateLimiter:
    def __init__(
        self,
        *,
        account_max_attempts: int,
        ip_max_attempts: int,
        window_seconds: int,
        block_seconds: int,
    ) -> None:
        self.account_max_attempts = account_max_attempts
        self.ip_max_attempts = ip_max_attempts
        self.window_seconds = window_seconds
        self.block_seconds = block_seconds
        self._failures: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._blocked_until: dict[tuple[str, str], float] = {}
        self._lock = Lock()

    def _key(self, scope: str, identifier: str) -> tuple[str, str]:
        return scope, identifier

    def _prune(self, key: tuple[str, str], now: float) -> deque[float]:
        failures = self._failures[key]
        while failures and failures[0] <= now - self.window_seconds:
            failures.popleft()
        return failures

    def _is_limited(self, key: tuple[str, str], limit: int, now: float) -> bool:
        blocked_until = self._blocked_until.get(key)
        if blocked_until is not None:
            if blocked_until > now:
                return True
            self._blocked_until.pop(key, None)
        failures = self._prune(key, now)
        if len(failures) >= limit:
            self._blocked_until[key] = now + self.block_seconds
            return True
        return False

    def is_limited(self, ip: str, username: str) -> bool:
        now = monotonic()
        with self._lock:
            ip_limited = self._is_limited(
                self._key("ip", ip),
                self.ip_max_attempts,
                now,
            )
            account_limited = self._is_limited(
                self._key("account", username.strip().casefold()),
                self.account_max_attempts,
                now,
            )
            return ip_limited or account_limited

    def record_failure(self, ip: str, username: str) -> None:
        now = monotonic()
        with self._lock:
            for key, limit in (
                (self._key("ip", ip), self.ip_max_attempts),
                (self._key("account", username.strip().casefold()), self.account_max_attempts),
            ):
                failures = self._prune(key, now)
                failures.append(now)
                if len(failures) >= limit:
                    self._blocked_until[key] = now + self.block_seconds

    def record_success(self, ip: str, username: str) -> None:
        with self._lock:
            for key in (
                self._key("ip", ip),
                self._key("account", username.strip().casefold()),
            ):
                self._failures.pop(key, None)
                self._blocked_until.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._blocked_until.clear()
