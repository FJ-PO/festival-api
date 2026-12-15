"""CRUD de artistas, recintos y usuarios (admin): casos felices, permisos y conflictos."""
import pytest

from app.models import UserRole

V1 = "/api/v1"


@pytest.fixture()
def admin_headers(client):
    r = client.post(f"{V1}/auth/login", data={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------- Artistas ----------
def test_artist_crud_and_filters(client, admin_headers, make_user, login):
    for name, genre in [("Melendi", "Pop"), ("Mala Rodríguez", "Hip hop"), ("Zahara", "Pop")]:
        r = client.post(f"{V1}/artists", json={"name": name, "genre": genre}, headers=admin_headers)
        assert r.status_code == 201, r.text
    artist_id = r.json()["id"]

    page = client.get(f"{V1}/artists").json()
    assert page["total"] == 3
    assert client.get(f"{V1}/artists", params={"q": "melen"}).json()["total"] == 1
    assert client.get(f"{V1}/artists", params={"genre": "pop"}).json()["total"] == 2
    assert client.get(f"{V1}/artists", params={"limit": 1}).json()["items"][0]["name"] == "Mala Rodríguez"

    assert client.get(f"{V1}/artists/{artist_id}").json()["name"] == "Zahara"
    r = client.patch(f"{V1}/artists/{artist_id}", json={"country": "España"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["country"] == "España"

    make_user(UserRole.CUSTOMER)
    customer = login("customer@example.com")
    assert client.post(f"{V1}/artists", json={"name": "X"}, headers=customer).status_code == 403
    assert client.delete(f"{V1}/artists/{artist_id}", headers=customer).status_code == 403

    assert client.delete(f"{V1}/artists/{artist_id}", headers=admin_headers).status_code == 204
    assert client.get(f"{V1}/artists/{artist_id}").status_code == 404
    assert client.patch(f"{V1}/artists/{artist_id}", json={"name": "Y"}, headers=admin_headers).status_code == 404


def test_artist_validation(client, admin_headers):
    assert client.post(f"{V1}/artists", json={"name": ""}, headers=admin_headers).status_code == 422
    assert client.get(f"{V1}/artists", params={"limit": 1000}).status_code == 422


# ---------- Recintos ----------
VENUE = {"name": "Estadio Nuevo Mirador", "address": "Av. del Mar 1", "municipality": "Algeciras", "capacity": 5000}


def test_venue_crud(client, admin_headers):
    r = client.post(f"{V1}/venues", json=VENUE, headers=admin_headers)
    assert r.status_code == 201, r.text
    venue_id = r.json()["id"]

    client.post(f"{V1}/venues", json={**VENUE, "name": "Plaza Alta", "municipality": "Tarifa"}, headers=admin_headers)
    assert client.get(f"{V1}/venues").json()["total"] == 2
    assert client.get(f"{V1}/venues", params={"municipality": "Tarifa"}).json()["total"] == 1
    assert "Algeciras" in client.get(f"{V1}/venues/municipalities").json()
    assert client.get(f"{V1}/venues/{venue_id}").json()["capacity"] == 5000

    r = client.patch(f"{V1}/venues/{venue_id}", json={"capacity": 6000}, headers=admin_headers)
    assert r.json()["capacity"] == 6000
    assert client.patch(f"{V1}/venues/999", json={"capacity": 1}, headers=admin_headers).status_code == 404
    assert client.delete(f"{V1}/venues/{venue_id}", headers=admin_headers).status_code == 204
    assert client.get(f"{V1}/venues/{venue_id}").status_code == 404


def test_venue_validation_and_permissions(client, admin_headers):
    assert client.post(f"{V1}/venues", json={**VENUE, "capacity": 0}, headers=admin_headers).status_code == 422
    assert client.post(f"{V1}/venues", json={**VENUE, "municipality": "Madrid"}, headers=admin_headers).status_code == 422
    assert client.post(f"{V1}/venues", json=VENUE).status_code == 401


# ---------- Usuarios (admin) ----------
NEW_USER = {"email": "Staff@Example.com", "full_name": "Persona Staff", "password": "Password123",
            "username": "staff.uno", "role": "staff"}


def test_admin_user_management(client, admin_headers):
    r = client.post(f"{V1}/users", json=NEW_USER, headers=admin_headers)
    assert r.status_code == 201, r.text
    user = r.json()
    assert user["email"] == "staff@example.com" and user["role"] == "staff"

    # duplicados
    assert client.post(f"{V1}/users", json=NEW_USER, headers=admin_headers).status_code == 409
    dup_username = {**NEW_USER, "email": "otro@example.com"}
    assert client.post(f"{V1}/users", json=dup_username, headers=admin_headers).status_code == 409

    # listado y filtros
    assert client.get(f"{V1}/users", headers=admin_headers).json()["total"] >= 2
    assert client.get(f"{V1}/users", params={"role": "staff"}, headers=admin_headers).json()["total"] == 1
    assert client.get(f"{V1}/users", params={"q": "staff.uno"}, headers=admin_headers).json()["total"] == 1

    # cambio de rol y desactivación
    r = client.patch(f"{V1}/users/{user['id']}", json={"role": "organizer", "is_active": False}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["role"] == "organizer" and r.json()["is_active"] is False
    assert client.patch(f"{V1}/users/9999", json={"role": "staff"}, headers=admin_headers).status_code == 404


def test_admin_cannot_modify_self_and_customer_has_no_access(client, admin_headers, make_user, login):
    me = client.get(f"{V1}/auth/me", headers=admin_headers).json()
    r = client.patch(f"{V1}/users/{me['id']}", json={"role": "customer"}, headers=admin_headers)
    assert r.status_code == 400

    make_user(UserRole.CUSTOMER)
    customer = login("customer@example.com")
    assert client.get(f"{V1}/users", headers=customer).status_code == 403
    assert client.post(f"{V1}/users", json=NEW_USER, headers=customer).status_code == 403
