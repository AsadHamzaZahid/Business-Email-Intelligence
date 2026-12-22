
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import monotonic


MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60


@dataclass
class LoginAttemptState:
    attempts: int = 0
    blocked_until: float = 0.0


_attempts: dict[str, LoginAttemptState] = {}
_lock = Lock()


def get_login_block_seconds(ip_address: str) -> int:
    now = monotonic()

    with _lock:
        state = _attempts.get(ip_address)

        if state is None:
            return 0

        if state.blocked_until > now:
            return ceil(state.blocked_until - now)

        if state.blocked_until:
            _attempts.pop(ip_address, None)

        return 0


def record_failed_login(ip_address: str) -> None:
    now = monotonic()

    with _lock:
        state = _attempts.get(ip_address)

        if state is None or (
            state.blocked_until and state.blocked_until <= now
        ):
            state = LoginAttemptState()
            _attempts[ip_address] = state

        state.attempts += 1

        if state.attempts >= MAX_FAILED_ATTEMPTS:
            state.blocked_until = now + LOCKOUT_SECONDS


def reset_login_attempts(ip_address: str) -> None:
    with _lock:
        _attempts.pop(ip_address, None)
