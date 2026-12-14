"""Sukuria DB schemą, demonstracinius naudotojus iš config/users.json ir pradinius atsiliepimus iš seed/
(python -m gym_sync.seed).

Kartojant nieko nedubliuoja: naudotojas atnaujinamas pagal vardą, o atsiliepimai įkeliami tik į tuščią kliento
archyvą. Slaptažodis imamas iš DEMO_PASSWORD. SEED_REVIEWS=0 išjungia atsiliepimų įkėlimą.
"""

import json
import os
import sys
from pathlib import Path

from .auth import Role, User, hash_password
from .server import PROJECT_ROOT
from .seed_reviews import seed_all
from .storage import storage_from_url
from .tenants import load_tenants

DEFAULT_USERS = PROJECT_ROOT / "config" / "users.json"
SEED_DIR = PROJECT_ROOT / "seed"


def load_users(path, password, tenants):
    users = []
    for entry in json.loads(Path(path).read_text(encoding="utf-8"))["users"]:
        if entry["tenant"] not in tenants:
            raise ValueError(f"Naudotojo {entry['username']!r} klientas {entry['tenant']!r} nėra tenants.json")
        users.append(User(entry["username"], hash_password(password), entry["tenant"], Role(entry["role"])))
    return users


def main(environ=os.environ) -> int:
    password = environ.get("DEMO_PASSWORD")
    if not password:
        print("Klaida: nenustatytas DEMO_PASSWORD", file=sys.stderr)
        return 1
    storage = storage_from_url(environ.get("DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'data' / 'api.sqlite3'}"))
    tenants = load_tenants(environ.get("GYM_SYNC_TENANTS", PROJECT_ROOT / "config" / "tenants.json"))
    users = load_users(environ.get("GYM_SYNC_USERS", DEFAULT_USERS), password, tenants)
    storage.create_schema()
    with storage.session() as session:
        for user in users:
            session.users.save(user)
    print(f"Paruošta naudotojų: {len(users)} ({', '.join(user.username for user in users)})")
    if environ.get("SEED_REVIEWS", "1") != "0" and (SEED_DIR / "reviews.sqlite3.gz").exists():
        for tenant_id, count in seed_all(storage, tenants, SEED_DIR).items():
            print(f"Pradiniai atsiliepimai {tenant_id}: " + (f"įkelta {count}" if count else "praleista (jau yra duomenų)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
