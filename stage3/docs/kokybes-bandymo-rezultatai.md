# Kokybės atributo bandymo rezultatai: duomenų vientisumas

- Paleista: 2026-12-12 11:11 UTC
- Sistema: http://localhost:8000 (duomenų bazė: postgresql)
- Komanda: `python -m gym_sync.integrity_check --base-url <adresas> --password <DEMO_PASSWORD> --output <failas>`
- Rezultatas: **10/10 kriterijų pasiekta**

| Kriterijus | Laukta | Gauta | Rezultatas |
| --- | --- | --- | --- |
| 1. Importuota 100 žinomų ID: unikalių įrašų | 100 | 100 | PASS |
| 1. Maps rodo 100, klaidų ir sutrumpinimų nėra: būsena | complete | complete | PASS |
| 2. Tas pats CSV pakartotas: unikalių įrašų | 100 | 100 | PASS |
| 3. 10 tų pačių ID su „… More“: unikalių įrašų | 100 | 100 | PASS |
| 3. Pilnų tekstų, pakeistų sutrumpintais | 0 | 0 | PASS |
| 3. Būsena po sutrumpintų tekstų importo | complete | complete | PASS |
| 4. CSV su rating = 6: HTTP atsakymas ir klaidos eilutė | 422, eilutė 6 | 422, eilutė 6 | PASS |
| 4. Po klaidingo CSV: unikalių įrašų (pridėta 0) | 100 | 100 | PASS |
| 5. Maps skaičius nežinomas: būsena ir trūkstamų skaičius | unverified, missing=None | unverified, missing=None | PASS |
| 6. Užregistruota rinkimo klaida: būsena | error | error | PASS |
