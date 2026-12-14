"""Bendra API testų aplinka: SQLite atmintyje, du klientai ir keturi naudotojai."""

from fastapi.testclient import TestClient

from gym_sync.api import create_app
from gym_sync.auth import Role, TokenService, User, hash_password
from gym_sync.storage import SqliteStorage
from gym_sync.tenants import Tenant

PASSWORD = "demo123"
SECRET = "testu-raktas-bent-32-simboliu-ilgio"
GYM_CLUB = "gym-vilnius-mokslininku-g-6a"
LEMON_CLUB = "lemon-gym-vilnius-ozo-g-25"
TEST_CLUB = "bandymo-klubas"
TENANTS = {
    "gym-plius": Tenant("gym-plius", "Gym+ vadyba", frozenset({GYM_CLUB})),
    "lemon-gym": Tenant("lemon-gym", "Lemon Gym vadyba", frozenset({LEMON_CLUB})),
    "bandymai": Tenant("bandymai", "Bandymai", frozenset({TEST_CLUB})),
}
USERS = [("gym-vadovas", "gym-plius", Role.MANAGER), ("gym-analitikas", "gym-plius", Role.ANALYST),
         ("lemon-vadovas", "lemon-gym", Role.MANAGER), ("lemon-analitikas", "lemon-gym", Role.ANALYST),
         ("bandymu-vadovas", "bandymai", Role.MANAGER)]
HEADER = "club_id,review_id,rating,published_at,text,author,owner_reply_text\n"


def create_storage():
    storage = SqliteStorage(":memory:")
    password_hash = hash_password(PASSWORD)
    with storage.session() as session:
        for username, tenant_id, role in USERS:
            session.users.save(User(username, password_hash, tenant_id, role))
    return storage


def client_for(storage):
    return TestClient(create_app(storage, TENANTS, TokenService(SECRET)))


def login(client, username):
    response = client.post("/api/login", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def csv_text(*rows):
    return HEADER + "".join(row + "\n" for row in rows)


def row(club, review_id, rating=5, text="Puiki salė"):
    return f'{club},{review_id},{rating},2026-10-02,"{text}",Jonas,'
