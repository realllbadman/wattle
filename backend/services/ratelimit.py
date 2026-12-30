"""Small per-visitor limit on forms that send email (one server process)."""
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[str, deque] = defaultdict(deque)
LIMIT, WINDOW = 30, 600


def limit_forms(request: Request) -> None:
    ip = request.client.host if request.client else "?"
    if ip in ("127.0.0.1", "::1"):                 # behind our own nginx
        ip = request.headers.get("x-real-ip", ip)
    now = time.monotonic()
    if len(_hits) > 5000:
        _hits.clear()
    q = _hits[ip]
    while q and now - q[0] > WINDOW:
        q.popleft()
    if len(q) >= LIMIT:
        raise HTTPException(429, "Too many tries. Please wait a few minutes and try again.")
    q.append(now)
