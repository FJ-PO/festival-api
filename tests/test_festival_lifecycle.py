"""Ciclo de vida de festivales, cartel, tipos de entrada y códigos de descuento."""
import pytest

from app.models import UserRole

V1 = "/api/v1"
FEST = {"name": "Festival Ciclo", "start_date": "2099-08-01", "end_date": "2099-08-02"}


@pytest.fixture()
def org(client, make_user, login):
    make_user(UserRole.ORGANIZER)
    return login("organizer@example.com")


@pytest.fixture()
def admin(client):
    r = client.post(f"{V1}/auth/login", data={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def venue_id(client, admin):
    r = client.post(f"{V1}/venues", headers=admin, json={
        "name": "Recinto", "address": "s/n", "municipality": "Tarifa", "capacity": 1000})
    return r.json()["id"]


@pytest.fixture()
def draft(client, org, venue_id):
    r = client.post(f"{V1}/festivals", json={**FEST, "venue_id": venue_id}, headers=org)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def add_ticket_type(client, org, fid, **extra):
    body = {"name": "General", "price": "30.00", "quantity_total": 10, **extra}
    return client.post(f"{V1}/festivals/{fid}/ticket-types", json=body, headers=org)


def test_create_festival_unknown_venue(client, org):
    r = client.post(f"{V1}/festivals", json={**FEST, "venue_id": 999}, headers=org)
    assert r.status_code == 404


def test_publish_requires_active_ticket_type(client, org, draft):
    assert client.post(f"{V1}/festivals/{draft}/publish", headers=org).status_code == 409
    add_ticket_type(client, org, draft)
    assert client.post(f"{V1}/festivals/{draft}/publish", headers=org).status_code == 200
    # ya publicado: no se puede volver a publicar
    assert client.post(f"{V1}/festivals/{draft}/publish", headers=org).status_code == 409


def test_update_festival_rules(client, org, draft, venue_id):
    r = client.patch(f"{V1}/festivals/{draft}", json={"name": "Nombre Nuevo"}, headers=org)
    assert r.status_code == 200 and r.json()["slug"] == "nombre-nuevo"
    r = client.patch(f"{V1}/festivals/{draft}", json={"end_date": "2099-07-01"}, headers=org)
    assert r.status_code == 422
    r = client.patch(f"{V1}/festivals/{draft}", json={"venue_id": 999}, headers=org)
    assert r.status_code == 404


def test_public_catalog_filters_and_slug(client, org, draft):
    add_ticket_type(client, org, draft)
    # los borradores no son públicos
    assert client.get(f"{V1}/festivals").json()["total"] == 0
    assert client.get(f"{V1}/festivals/{draft}").status_code in (403, 404)
    client.post(f"{V1}/festivals/{draft}/publish", headers=org)

    assert client.get(f"{V1}/festivals").json()["total"] == 1
    assert client.get(f"{V1}/festivals", params={"q": "ciclo"}).json()["total"] == 1
    assert client.get(f"{V1}/festivals", params={"q": "inexistente"}).json()["total"] == 0
    assert client.get(f"{V1}/festivals", params={"municipality": "Tarifa"}).json()["total"] == 1
    assert client.get(f"{V1}/festivals", params={"municipality": "Algeciras"}).json()["total"] == 0
    assert client.get(f"{V1}/festivals", params={"date_from": "2099-08-02"}).json()["total"] == 1
    assert client.get(f"{V1}/festivals", params={"date_to": "2099-07-01"}).json()["total"] == 0
    assert client.get(f"{V1}/festivals", params={"genre": "jazz"}).json()["total"] == 0
    slug = client.get(f"{V1}/festivals/{draft}").json()["slug"]
    assert client.get(f"{V1}/festivals/slug/{slug}").json()["id"] == draft
    assert client.get(f"{V1}/festivals/slug/no-existe").status_code == 404


def test_manage_listing_and_permissions(client, org, draft, make_user, login):
    assert client.get(f"{V1}/festivals/manage", headers=org).json()["total"] == 1
    assert client.get(f"{V1}/festivals/manage", params={"status": "published"}, headers=org).json()["total"] == 0
    make_user(UserRole.ORGANIZER, email="otro@example.com")
    other = login("otro@example.com")
    assert client.get(f"{V1}/festivals/manage", headers=other).json()["total"] == 0
    assert client.patch(f"{V1}/festivals/{draft}", json={"name": "Robado"}, headers=other).status_code == 403


def test_delete_draft_only(client, org, draft):
    add_ticket_type(client, org, draft)
    client.post(f"{V1}/festivals/{draft}/publish", headers=org)
    assert client.delete(f"{V1}/festivals/{draft}", headers=org).status_code == 409


def test_delete_draft_ok(client, org, draft):
    assert client.delete(f"{V1}/festivals/{draft}", headers=org).status_code == 204


def test_finish_and_cancel(client, org, draft):
    assert client.post(f"{V1}/festivals/{draft}/finish", headers=org).status_code == 409
    add_ticket_type(client, org, draft)
    client.post(f"{V1}/festivals/{draft}/publish", headers=org)
    assert client.post(f"{V1}/festivals/{draft}/finish", headers=org).status_code == 200
    # finalizado: no se edita ni se cancela
    assert client.patch(f"{V1}/festivals/{draft}", json={"name": "X Y"}, headers=org).status_code == 409
    assert client.post(f"{V1}/festivals/{draft}/cancel", headers=org).status_code == 409


def test_cancel_published_festival(client, org, draft):
    add_ticket_type(client, org, draft)
    client.post(f"{V1}/festivals/{draft}/publish", headers=org)
    r = client.post(f"{V1}/festivals/{draft}/cancel", headers=org)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"


def test_lineup(client, org, draft):
    artist = client.post(f"{V1}/artists", json={"name": "Artista Cartel"}, headers=org).json()
    perf = {"artist_id": artist["id"], "stage": "Principal",
            "start_time": "2099-08-01T20:00:00Z", "end_time": "2099-08-01T21:30:00Z"}
    r = client.post(f"{V1}/festivals/{draft}/lineup", json=perf, headers=org)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert len(client.get(f"{V1}/festivals/{draft}/lineup", headers=org).json()) == 1

    # solapamiento en el mismo escenario
    overlap = {**perf, "start_time": "2099-08-01T21:00:00Z", "end_time": "2099-08-01T22:00:00Z"}
    assert client.post(f"{V1}/festivals/{draft}/lineup", json=overlap, headers=org).status_code == 409
    # fuera de fechas
    late = {**perf, "start_time": "2099-09-10T20:00:00Z", "end_time": "2099-09-10T21:00:00Z"}
    assert client.post(f"{V1}/festivals/{draft}/lineup", json=late, headers=org).status_code == 422
    # artista inexistente
    assert client.post(f"{V1}/festivals/{draft}/lineup", json={**perf, "artist_id": 999}, headers=org).status_code == 404

    # un artista en el cartel no se puede borrar
    r = client.post(f"{V1}/auth/login", data={"username": "admin", "password": "admin123"})
    adm = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.delete(f"{V1}/artists/{artist['id']}", headers=adm).status_code == 409

    assert client.delete(f"{V1}/festivals/{draft}/lineup/{pid}", headers=org).status_code == 204
    assert client.delete(f"{V1}/festivals/{draft}/lineup/{pid}", headers=org).status_code == 404


def test_ticket_type_rules(client, org, draft):
    tt = add_ticket_type(client, org, draft).json()
    assert len(client.get(f"{V1}/festivals/{draft}/ticket-types", headers=org).json()) == 1

    bad_window = add_ticket_type(client, org, draft, sale_start="2099-01-02T00:00:00Z", sale_end="2099-01-01T00:00:00Z")
    assert bad_window.status_code == 422

    r = client.patch(f"{V1}/ticket-types/{tt['id']}", json={"is_active": False, "price": "35.00"}, headers=org)
    assert r.status_code == 200 and r.json()["is_active"] is False
    # el público no ve los tipos inactivos
    assert client.get(f"{V1}/festivals/{draft}/ticket-types", headers=org).json()[0]["is_active"] is False
    assert client.patch(f"{V1}/ticket-types/999", json={"price": "1"}, headers=org).status_code == 404

    assert client.delete(f"{V1}/ticket-types/{tt['id']}", headers=org).status_code == 204


def test_discount_code_rules(client, org, draft):
    add_ticket_type(client, org, draft)
    client.post(f"{V1}/festivals/{draft}/publish", headers=org)

    r = client.post(f"{V1}/festivals/{draft}/discount-codes", json={"code": "verano20", "percent_off": 20}, headers=org)
    assert r.status_code == 201 and r.json()["code"] == "VERANO20"
    did = r.json()["id"]
    dup = client.post(f"{V1}/festivals/{draft}/discount-codes", json={"code": "VERANO20", "percent_off": 5}, headers=org)
    assert dup.status_code == 409
    assert client.post(f"{V1}/festivals/{draft}/discount-codes",
                       json={"code": "x", "percent_off": 5}, headers=org).status_code == 422

    assert len(client.get(f"{V1}/festivals/{draft}/discount-codes", headers=org).json()) == 1
    chk = client.get(f"{V1}/festivals/{draft}/discount-codes/check", params={"code": "verano20"})
    assert chk.status_code == 200 and chk.json()["percent_off"] == 20

    r = client.patch(f"{V1}/discount-codes/{did}", json={"is_active": False}, headers=org)
    assert r.status_code == 200
    assert client.get(f"{V1}/festivals/{draft}/discount-codes/check", params={"code": "verano20"}).status_code >= 400
    assert client.patch(f"{V1}/discount-codes/999", json={"is_active": True}, headers=org).status_code == 404
