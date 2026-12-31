"""Small per-visitor limit on forms that send email (one server process)."""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[str, deque] = defaultdict(deque)
LIMIT, LOGIN_LIMIT, WINDOW = 30, 10, 600


def _visitor(request: Request) -> str:
    ip = request.client.host if request.client else "?"
    if ip in ("127.0.0.1", "::1"):                 # behind our own nginx
        ip = request.headers.get("x-real-ip", ip)
    return ip


def _recent(key: str, limit: int) -> deque:
    """This visitor's recent tries; stops them when they reach the limit."""
    now = time.monotonic()
    if len(_hits) > 5000:
        _hits.clear()
    q = _hits[key]
    while q and now - q[0] > WINDOW:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many tries. Please wait a few minutes and try again.")
    return q


def limit_forms(request: Request) -> None:
    _recent(_visitor(request), LIMIT).append(time.monotonic())


def login_tries(request: Request) -> deque:
    """Wrong admin passwords from this visitor. Append to it after each wrong one."""
    return _recent(f"login {_visitor(request)}", LOGIN_LIMIT)
