"""Limitador de intentos de login fallidos (ventana deslizante, en memoria).

Protege frente a fuerza bruta y credential stuffing: tras `max_failures` intentos
fallidos en `window_seconds` desde la misma IP, responde 429 con `Retry-After`.
Es por proceso (válido para una sola instancia, como el despliegue actual).
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import settings

_failures: dict[str, deque[float]] = defaultdict(deque)
_lock = threading.Lock()


def client_ip(request: Request) -> str:
    """IP del cliente; detrás del proxy de Render viene en X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _prune(bucket: deque[float], now: float) -> None:
    while bucket and now - bucket[0] > settings.login_window_seconds:
        bucket.popleft()


def check_login_allowed(key: str) -> None:
    """Lanza 429 si `key` ya agotó sus intentos fallidos."""
    now = time.monotonic()
    with _lock:
        bucket = _failures[key]
        _prune(bucket, now)
        if len(bucket) >= settings.login_max_failures:
            retry = max(1, int(settings.login_window_seconds - (now - bucket[0])) + 1)
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Demasiados intentos fallidos. Inténtalo de nuevo más tarde.",
                headers={"Retry-After": str(retry)},
            )


def register_login_failure(key: str) -> None:
    with _lock:
        _failures[key].append(time.monotonic())


def reset_login_failures(key: str | None = None) -> None:
    with _lock:
        if key is None:
            _failures.clear()
        else:
            _failures.pop(key, None)
