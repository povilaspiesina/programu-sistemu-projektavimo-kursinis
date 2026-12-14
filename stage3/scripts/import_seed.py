"""Įkelia jau surinktus Google Maps atsiliepimus (seed/) į sistemą per API, kaip tai daro rinktuvas.

Paprastai to daryti nereikia: konteineris juos įkelia pats paleidžiant (gym_sync/seed_reviews.py).
Skriptas skirtas debesies ar kitos jau veikiančios sistemos papildymui per API.

    python3 scripts/import_seed.py --base-url http://localhost:8000 --password demo123
    python3 scripts/import_seed.py --base-url https://<pavadinimas>.onrender.com --password <DEMO_PASSWORD>

Duomenys: seed/reviews.sqlite3.gz ir seed/scrape-report.json iš lithuanian-gym-reviews repozitorijos.
Kiekvienas klientas įkeliamas savo vadybininko vardu, po vieną klubą (POST /api/sync).
Svetimų tinklų klubai praleidžiami. Kartoti saugu: tie patys review_id nedubliuojami.
"""

import argparse
import json
import sys
from pathlib import Path

from demo import Api

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gym_sync.seed_reviews import load_seed_reviews, to_csv  # noqa: E402


def managers_by_tenant():
    users = json.loads((ROOT / "config" / "users.json").read_text(encoding="utf-8"))["users"]
    return {user["tenant"]: user["username"] for user in users if user["role"] == "manager"}


def import_tenant(api, token, clubs, reviews, report):
    total = 0
    for club in clubs:
        if club not in report and club not in reviews:
            continue
        rows = reviews.get(club, [])
        status, body = api.call("POST", "/api/sync", {"csv": to_csv(rows), "reports": {club: report.get(club, {})}},
                                token=token)
        if status != 200:
            sys.exit(f"   {club}: HTTP {status} {body}")
        coverage = body["coverage"][0]
        print(f"   {club}: įkelta {len(rows)}, archyve {coverage['stored']}, Maps {coverage['displayed']}, "
              f"būsena {coverage['status']}")
        total += len(rows)
    return total


def main():
    parser = argparse.ArgumentParser(description="Įkelti surinktus atsiliepimus iš seed/ per API")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--password", required=True, help="DEMO_PASSWORD reikšmė")
    parser.add_argument("--tenant", action="append", help="tik šis klientas (galima kartoti)")
    args = parser.parse_args()

    reviews = load_seed_reviews(ROOT / "seed" / "reviews.sqlite3.gz")
    report = json.loads((ROOT / "seed" / "scrape-report.json").read_text(encoding="utf-8"))
    tenants = json.loads((ROOT / "config" / "tenants.json").read_text(encoding="utf-8"))["tenants"]
    managers = managers_by_tenant()
    api = Api(args.base_url)

    for tenant_id in args.tenant or ["gym-plius", "lemon-gym"]:
        token = api.login(managers[tenant_id], args.password)
        print(f"\n== {tenants[tenant_id]['name']} ({managers[tenant_id]})")
        total = import_tenant(api, token, tenants[tenant_id]["clubs"], reviews, report)
        print(f"   Iš viso įkelta: {total}")


if __name__ == "__main__":
    main()
