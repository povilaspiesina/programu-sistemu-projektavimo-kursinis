"""Kokybės atributo (duomenų vientisumo) bandymas per HTTP API pagal I etapo scenarijų.

Paleidimas prieš veikiančią sistemą (vietoje arba debesyje):
    python -m gym_sync.integrity_check --base-url http://localhost:8000 --password demo123 \
        --output docs/kokybes-bandymo-rezultatai.md

Bandymas naudoja atskirą klientą `bandymai`, todėl nemaišo demonstracinių duomenų. Jį galima kartoti:
tie patys ID neprideda naujų įrašų, o ataskaitos būsena kiekvieną kartą nustatoma iš naujo.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, List, Tuple

CLUB = "bandymo-klubas"
USERNAME = "bandymu-vadovas"
HEADER = "club_id,review_id,rating,published_at,text,author,owner_reply_text\n"
TOTAL = 100
SHORTENED = 10

Transport = Callable[[str, str, dict, str], Tuple[int, dict]]


@dataclass
class Check:
    criterion: str
    expected: str
    actual: str

    @property
    def passed(self) -> bool:
        return self.expected == self.actual


def full_text(number: int) -> str:
    return f"Pilnas bandymo atsiliepimas Nr. {number}: erdvi salė, tvarkingi treniruokliai, malonus personalas."


def review_csv(numbers, text=full_text, rating=lambda number: 1 + number % 5, prefix="b"):
    rows = (f'{CLUB},{prefix}{number:03d},{rating(number)},2026-10-{1 + number % 28:02d},"{text(number)}",Bandytojas,'
            for number in numbers)
    return HEADER + "".join(row + "\n" for row in rows)


class IntegrityScenario:
    def __init__(self, transport: Transport, password: str):
        self._send = transport
        self._password = password
        self._token = None
        self.checks: List[Check] = []

    def call(self, method, path, body=None):
        return self._send(method, path, body, self._token)

    def sync(self, csv_text, report):
        return self.call("POST", "/api/sync", {"csv": csv_text, "reports": {CLUB: report}})

    def coverage(self):
        status, body = self.call("GET", "/api/coverage")
        return next(item for item in body["clubs"] if item["club_id"] == CLUB)

    def reviews(self):
        return self.call("GET", f"/api/clubs/{CLUB}/reviews")[1]["reviews"]

    def check(self, criterion, expected, actual):
        self.checks.append(Check(criterion, str(expected), str(actual)))

    def run(self) -> List[Check]:
        status, body = self._send("POST", "/api/login", {"username": USERNAME, "password": self._password}, None)
        if status != 200:
            raise RuntimeError(f"Nepavyko prisijungti kaip {USERNAME}: {status} {body}")
        self._token = body["access_token"]
        self.call("PUT", "/api/settings", {"complete_tolerance": 0})  # I etapo taisyklė: be nuolaidos
        maps_100 = {"displayed_review_count": TOTAL, "last_error": None}

        self.sync(review_csv(range(1, TOTAL + 1)), maps_100)
        coverage = self.coverage()
        self.check("1. Importuota 100 žinomų ID: unikalių įrašų", TOTAL, coverage["stored"])
        self.check("1. Maps rodo 100, klaidų ir sutrumpinimų nėra: būsena", "complete", coverage["status"])

        self.sync(review_csv(range(1, TOTAL + 1)), maps_100)
        self.check("2. Tas pats CSV pakartotas: unikalių įrašų", TOTAL, self.coverage()["stored"])

        self.sync(review_csv(range(1, SHORTENED + 1), text=lambda number: "Pilnas bandymo … More"), maps_100)
        reviews = {item["review_id"]: item["text"] for item in self.reviews()}
        replaced = sum(1 for number in range(1, SHORTENED + 1) if reviews[f"b{number:03d}"] != full_text(number))
        self.check("3. 10 tų pačių ID su „… More“: unikalių įrašų", TOTAL, len(reviews))
        self.check("3. Pilnų tekstų, pakeistų sutrumpintais", 0, replaced)
        self.check("3. Būsena po sutrumpintų tekstų importo", "complete", self.coverage()["status"])

        bad_csv = review_csv(range(1, 11), prefix="x", rating=lambda number: 6 if number == 5 else 4)
        status, body = self.sync(bad_csv, maps_100)
        self.check("4. CSV su rating = 6: HTTP atsakymas ir klaidos eilutė", "422, eilutė 6",
                   f"{status}, eilutė {body.get('line')}")
        self.check("4. Po klaidingo CSV: unikalių įrašų (pridėta 0)", TOTAL, self.coverage()["stored"])

        self.sync(HEADER, {"displayed_review_count": None, "last_error": None})
        coverage = self.coverage()
        self.check("5. Maps skaičius nežinomas: būsena ir trūkstamų skaičius", "unverified, missing=None",
                   f"{coverage['status']}, missing={coverage['missing']}")

        self.sync(HEADER, {"displayed_review_count": TOTAL, "last_error": "Maps sąrašas neįkeltas"})
        self.check("6. Užregistruota rinkimo klaida: būsena", "error", self.coverage()["status"])

        self.sync(HEADER, maps_100)  # grąžinama pradinė būsena, kad bandymą būtų galima kartoti
        return self.checks


def to_markdown(checks: List[Check], target: str, database: str) -> str:
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    passed = sum(check.passed for check in checks)
    lines = [
        "# Kokybės atributo bandymo rezultatai: duomenų vientisumas", "",
        f"- Paleista: {when}",
        f"- Sistema: {target} (duomenų bazė: {database})",
        "- Komanda: `python -m gym_sync.integrity_check --base-url <adresas> --password <DEMO_PASSWORD> --output <failas>`",
        f"- Rezultatas: **{passed}/{len(checks)} kriterijų pasiekta**", "",
        "| Kriterijus | Laukta | Gauta | Rezultatas |", "| --- | --- | --- | --- |",
    ]
    lines += [f"| {c.criterion} | {c.expected} | {c.actual} | {'PASS' if c.passed else 'FAIL'} |" for c in checks]
    return "\n".join(lines) + "\n"


def http_transport(base_url: str) -> Transport:
    def send(method, path, body, token):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(base_url.rstrip("/") + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read() or b"{}")
    return send


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Duomenų vientisumo bandymas per API")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--password", required=True, help="DEMO_PASSWORD reikšmė")
    parser.add_argument("--output", help="kur įrašyti Markdown rezultatų lentelę")
    args = parser.parse_args(argv)
    transport = http_transport(args.base_url)
    database = transport("GET", "/health", None, None)[1].get("database", "?")
    checks = IntegrityScenario(transport, args.password).run()
    report = to_markdown(checks, args.base_url, database)
    print(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as output:
            output.write(report)
    return 0 if all(check.passed for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
