"""Security, anti-tamper, rate-limiting, SSRF prevention, and secret redaction utilities."""

from collections import deque
from threading import Lock
import hmac
import re
import time
from typing import Any
from urllib.parse import urlparse

from fastapi import Header, HTTPException, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings

_USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

_SENSITIVE_KEY_PARTS = (
    "secret",
    "token",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "access_token",
    "authorization",
    "cookie",
    "jwt",
    "service_role",
    "private_key",
)

_ALLOWED_ALPACA_HOSTS = frozenset({
    "paper-api.alpaca.markets",
    "api.alpaca.markets",
})


def sanitize_user_id(user_id: str) -> str:
    """Validate user_id against strict safe charset to prevent injection & path traversal."""
    cleaned = (user_id or "").strip()
    if not _USER_ID_RE.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Invalid user_id format (allowed: A-Z, a-z, 0-9, _ and -, max 64 chars).",
        )
    return cleaned


def validate_alpaca_base_url(url: str) -> str:
    """Prevent SSRF by restricting Alpaca broker URLs to official HTTPS hosts only."""
    cleaned = (url or "https://paper-api.alpaca.markets").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_ALPACA_HOSTS or parsed.port is not None:
        raise HTTPException(
            status_code=400,
            detail="Invalid Alpaca endpoint. Only official HTTPS Alpaca hosts are permitted.",
        )
    return f"https://{parsed.hostname}"


def redact_secrets(obj: Any, _depth: int = 0) -> Any:
    """Recursively mask secret fields before writing logs or returning diagnostics."""
    if _depth > 6:
        return "[REDACTED_DEPTH]"
    if isinstance(obj, dict):
        sanitized: dict[str, Any] = {}
        for k, v in obj.items():
            key_lower = str(k).lower()
            if any(part in key_lower for part in _SENSITIVE_KEY_PARTS):
                sanitized[k] = "***REDACTED***"
            else:
                sanitized[k] = redact_secrets(v, _depth + 1)
        return sanitized
    if isinstance(obj, list):
        return [redact_secrets(item, _depth + 1) for item in obj[:200]]
    if isinstance(obj, str) and len(obj) > 16 and obj.lower().startswith("bearer "):
        return "Bearer ***REDACTED***"
    return obj


class SlidingWindowRateLimiter:
    """Thread-safe per-IP sliding-window rate limiter to mitigate DoS & brute-force floods."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, key: str, max_requests: int, window_seconds: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            # Evict stale buckets opportunistically to prevent unbounded memory growth
            if len(self._buckets) > 4096:
                stale = [k for k, q in self._buckets.items() if not q or q[-1] < cutoff]
                for k in stale[:1024]:
                    self._buckets.pop(k, None)
        return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def require_operator_auth(
    x_pretell_key: str | None = Header(default=None, alias="X-Pretell-Key"),
    authorization: str | None = Header(default=None),
) -> None:
    """Require constant-time API key match on privileged routes when ENGINE_API_KEY is configured."""
    settings = get_settings()
    expected = (settings.engine_api_key or "").strip()
    if not expected:
        if settings.engine_env.lower() == "production":
            raise HTTPException(
                status_code=503,
                detail="Server misconfiguration: ENGINE_API_KEY must be set in production.",
            )
        return

    candidate = (x_pretell_key or "").strip()
    if not candidate and authorization and authorization.lower().startswith("bearer "):
        candidate = authorization[7:].strip()

    if not candidate or not hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized: valid X-Pretell-Key or Bearer token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def apply_security_headers(response: JSONResponse | Any, path: str, is_prod: bool) -> None:
    """Attach defensive HTTP security headers on every backend response."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=(), payment=(), usb=()"
    response.headers["Cross-Origin-Resource-Policy"] = "same-site"
    if path.startswith("/v1/trading"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"
    if is_prod:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


def extract_client_ip(request: Request) -> str:
    """Resolve client IP safely (only trust socket peer host for local/single-hop engine)."""
    return request.client.host if request.client else "unknown"
