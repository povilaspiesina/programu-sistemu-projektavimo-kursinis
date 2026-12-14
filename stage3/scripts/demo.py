"""Pagrindinio scenarijaus demonstracija per API (vietoje arba debesyje). Reikia tik Python standartinės bibliotekos.

    python scripts/demo.py --base-url http://localhost:8000 --password demo123
    python scripts/demo.py --base-url https://<pavadinimas>.onrender.com --password <DEMO_PASSWORD>

Kiekvienas žingsnis išveda HTTP būseną ir svarbiausią atsakymo dalį; pabaigoje grąžinamas pradinis nustatymas.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
GYM_CLUB = "gym-vilnius-virsuliskiu-g-40"
LEMON_CLUB = "lemon-gym-vilnius-sauletekio-al-17"


class Api:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")

    def call(self, method, path, body=None, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")

    def login(self, username, password):
        status, body = self.call("POST", "/api/login", {"username": username, "password": password})
        if status != 200:
            sys.exit(f"Nepavyko prisijungti kaip {username}: {status} {body}")
        return body["access_token"]


def sample(tenant, name):
    return (SAMPLES / tenant / name).read_text(encoding="utf-8")


def step(title, status, detail):
    print(f"\n== {title}\n   HTTP {status}: {detail}")


def club_status(api, token, club):
    clubs = api.call("GET", "/api/coverage", token=token)[1]["clubs"]
    item = next(c for c in clubs if c["club_id"] == club)
    return f"{item['status']} (archyve {item['stored']}, Maps {item['displayed']}, trūksta {item['missing']})"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--password", required=True)
    args = parser.parse_args()
    api = Api(args.base_url)

    step("Sistemos būsena", *api.call("GET", "/health"))
    gym, analyst, lemon = (api.login(name, args.password) for name in ("gym-vadovas", "gym-analitikas", "lemon-vadovas"))
    print("\nPrisijungta: gym-vadovas (manager), gym-analitikas (analyst), lemon-vadovas (manager)")

    body = {"csv": sample("gym-plius", "02-pakartotinis-rinkimas.csv"),
            "reports": json.loads(sample("gym-plius", "ataskaita-maps-2.json"))}
    status, result = api.call("POST", "/api/sync", body, gym)
    step("Gym+ vadybininkas įkelia rinkimo duomenis", status, result)
    status, result = api.call("POST", "/api/sync", body, gym)
    step("Tas pats importas pakartotas (dublikatų neturi atsirasti)", status, club_status(api, gym, GYM_CLUB))

    bad = {"csv": sample("gym-plius", "04-klaidingas-ivertinimas.csv"), "reports": {}}
    step("CSV su rating = 6 atmetamas visas", *api.call("POST", "/api/sync", bad, gym))

    step("Analitikas bando importuoti (rolė neleidžia)", *api.call("POST", "/api/sync", body, analyst))
    step("Analitikas skaito aprėptį (leidžiama)", 200, club_status(api, analyst, GYM_CLUB))

    step("Lemon Gym vadybininkas bando skaityti Gym+ klubą pakeitęs ID adrese",
         *api.call("GET", f"/api/clubs/{GYM_CLUB}/reviews", token=lemon))
    foreign = {"csv": sample("gym-plius", "01-pirmas-rinkimas.csv"), "reports": {}}
    step("Lemon Gym vadybininkas bando įrašyti Gym+ klubo atsiliepimus", *api.call("POST", "/api/sync", foreign, lemon))

    lemon_body = {"csv": sample("lemon-gym", "atsiliepimai.csv"), "reports": json.loads(sample("lemon-gym", "ataskaita.json"))}
    step("Lemon Gym vadybininkas įkelia savo duomenis", *api.call("POST", "/api/sync", lemon_body, lemon))

    empty_csv = "club_id,review_id,rating,published_at,text\n"
    # Abiem klientams sudaroma ta pati situacija: Maps rodo vienu atsiliepimu daugiau, nei yra archyve.
    api.call("POST", "/api/sync", {"csv": empty_csv, "reports": {GYM_CLUB: {"displayed_review_count": 3}}}, gym)
    api.call("POST", "/api/sync", {"csv": empty_csv, "reports": {LEMON_CLUB: {"displayed_review_count": 4}}}, lemon)
    print(f"\nPrieš nustatymo keitimą: Gym+ {club_status(api, gym, GYM_CLUB)}; Lemon Gym {club_status(api, lemon, LEMON_CLUB)}")
    step("Analitikas bando keisti nustatymą", *api.call("PUT", "/api/settings", {"complete_tolerance": 5}, analyst))
    step("Gym+ vadybininkas nustato complete_tolerance = 1", *api.call("PUT", "/api/settings", {"complete_tolerance": 1}, gym))
    print(f"\nPo nustatymo keitimo: Gym+ {club_status(api, gym, GYM_CLUB)}; Lemon Gym {club_status(api, lemon, LEMON_CLUB)}")
    print(f"Nustatymai: Gym+ {api.call('GET', '/api/settings', token=gym)[1]}, Lemon Gym {api.call('GET', '/api/settings', token=lemon)[1]}")

    api.call("PUT", "/api/settings", {"complete_tolerance": 0}, gym)
    api.call("POST", "/api/sync", {"csv": empty_csv, "reports": json.loads(sample("gym-plius", "ataskaita-maps-2.json"))}, gym)
    api.call("POST", "/api/sync", {"csv": empty_csv, "reports": json.loads(sample("lemon-gym", "ataskaita.json"))}, lemon)
    print("\nGrąžinta pradinė būsena: complete_tolerance = 0, ataskaitos kaip pavyzdžių failuose.")


if __name__ == "__main__":
    main()
