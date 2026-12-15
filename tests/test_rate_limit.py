"""Protección del login frente a fuerza bruta (429 + Retry-After)."""
from app.core.config import settings

LOGIN = "/api/v1/auth/login"


def bad(client, user="admin", ip=None):
    headers = {"X-Forwarded-For": ip} if ip else {}
    return client.post(LOGIN, data={"username": user, "password": "mala"}, headers=headers)


def test_login_blocked_after_repeated_failures(client):
    for _ in range(settings.login_max_failures):
        assert bad(client).status_code == 401
    r = bad(client)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    # incluso con la contraseña correcta, mientras dure el bloqueo
    ok = client.post(LOGIN, data={"username": "admin", "password": "admin123"})
    assert ok.status_code == 429


def test_block_is_per_ip(client):
    for _ in range(settings.login_max_failures):
        bad(client, ip="1.1.1.1")
    assert bad(client, ip="1.1.1.1").status_code == 429
    ok = client.post(LOGIN, data={"username": "admin", "password": "admin123"}, headers={"X-Forwarded-For": "2.2.2.2"})
    assert ok.status_code == 200


def test_success_resets_counter(client):
    for _ in range(settings.login_max_failures - 1):
        bad(client)
    assert client.post(LOGIN, data={"username": "admin", "password": "admin123"}).status_code == 200
    assert bad(client).status_code == 401  # el contador volvió a cero


def test_window_expires(client, monkeypatch):
    monkeypatch.setattr(settings, "login_window_seconds", 0)
    for _ in range(settings.login_max_failures + 2):
        assert bad(client).status_code == 401
