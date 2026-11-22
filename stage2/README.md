# Sporto klubų atsiliepimų sinchronizavimas ir aprėptis

Kursinio darbo II dalis: veikiantis prototipas. Įgyvendintas I etape suplanuotas pagrindinis modulis –
atsiliepimų sinchronizavimo ir aprėpties vertinimo modulis ([I etapo dokumentas](1-etapo-projektavimo-dokumentas.md)).

Prototipas gauna klubo atsiliepimų CSV ir rinkimo ataskaitą, patikrina įrašus, sujungia juos su vietiniu
SQLite archyvu pagal `(club_id, review_id)`, neleidžia sutrumpintam tekstui („… More“) pakeisti pilno teksto
ir nustato klubo aprėpties būseną. Duomenys atskirti pagal klientą (tenant).

## Reikalingi įrankiai

| Įrankis | Versija | Pastaba |
| --- | --- | --- |
| Python | 3.9 ar naujesnė (tikrinta su 3.13) | Naudojama tik standartinė biblioteka: `sqlite3`, `csv`, `json`, `argparse`, `unittest` |

Papildomų paketų, API raktų ar interneto ryšio nereikia.

## Konfigūracija

| Aplinkos kintamasis | Numatyta reikšmė | Paskirtis |
| --- | --- | --- |
| `GYM_SYNC_DB` | `data/archive.sqlite3` | SQLite archyvo kelias (sukuriamas automatiškai, į Git neįtraukiamas) |
| `GYM_SYNC_TENANTS` | `config/tenants.json` | Iš anksto paruoštų klientų ir jų klubų sąrašas |

Iš anksto paruošti du klientai (`config/tenants.json`):

| Klientas | Pavadinimas | Klubai |
| --- | --- | --- |
| `gym-plius` | Gym+ vadyba | `gym-vilnius-mokslininku-g-6a`, `gym-vilnius-gedimino-pr-9`, `gym-vilnius-ozo-g-18` |
| `lemon-gym` | Lemon Gym vadyba | `lemon-gym-vilnius-ozo-g-25`, `lemon-gym-vilnius-vienuolio-g-4` |

## Paleidimas

Visos komandos vykdomos iš repozitorijos šaknies. Prototipas paleidžiamas viena komanda:

```bash
python3 -m gym_sync --tenant gym-plius sync --csv samples/gym-plius/02-pakartotinis-rinkimas.csv --report samples/gym-plius/ataskaita-maps-2.json
```

Komandos (visada nurodomas klientas `--tenant`):

| Komanda | Ką daro |
| --- | --- |
| `sync --csv FAILAS [--report JSON]` | Importuoja CSV, išsaugo rinkimo ataskaitą ir parodo paliestų klubų aprėptį |
| `coverage` | Parodo visų kliento klubų aprėptį |
| `reviews --club KLUBO_ID` | Parodo klubo atsiliepimus archyve |

Windows sistemoje vietoje `python3` gali reikėti rašyti `python` arba `py`.

## Testai

```bash
python3 -m unittest -v
```

Testai (`tests/test_sync_service.py`) naudoja SQLite duomenų bazę atmintyje, todėl nepriklauso nuo failų ir vienas nuo kito.

| Testų grupė | Kas tikrinama |
| --- | --- |
| `NormalScenarioTest` | I etapo įprastas atvejis: archyve `r1`, CSV su `r1` ir `r2`, Maps rodo 2 → 2 įrašai, `missing = 0`, `complete`; pakartotinis importas skaičiaus nekeičia |
| `BoundaryScenarioTest` | I etapo ribinis atvejis: `r1` su tekstu `Short … More` nepakeičia pilno teksto; Maps skaičius nežinomas → `missing = null`, `unverified` |
| `ErrorScenarioTest` | I etapo klaidos atvejis: 2 eilutėje `rating = 6` → klaida nurodo 2 eilutę, archyve lieka tik ankstesnis įrašas |
| `CoverageRulesTest` | Aprėpties taisyklės: užregistruota rinkimo klaida → `error`; trūkstami ar sutrumpinti įrašai → `partial` |
| `TenantIsolationTest` | Klientų izoliacija: `lemon-gym` negali perskaityti ar perrašyti `gym-plius` klubo duomenų; saugykla grąžina tik savo kliento eilutes |

## Pavyzdiniai duomenys

| Failas | Paskirtis |
| --- | --- |
| `samples/gym-plius/01-pirmas-rinkimas.csv` | Pirmas rinkimas: atsiliepimas `r1` |
| `samples/gym-plius/02-pakartotinis-rinkimas.csv` | Pakartotinis rinkimas: `r1` ir naujas `r2` |
| `samples/gym-plius/03-sutrumpintas-tekstas.csv` | `r1` su sutrumpintu tekstu ir savininko atsakymu („… More“) |
| `samples/gym-plius/04-klaidingas-ivertinimas.csv` | Klaidingas failas: 2 eilutėje `rating = 6` |
| `samples/gym-plius/ataskaita-maps-2.json` | Rinkimo ataskaita: Maps rodo 2 atsiliepimus, klaidos nėra |
| `samples/gym-plius/ataskaita-klaida.json` | Rinkimo ataskaita su užregistruota klaida |
| `samples/lemon-gym/atsiliepimai.csv`, `ataskaita.json` | Antro kliento duomenys; vienas įrašas be `review_id` (ID sudaromas iš turinio) |

CSV antraštė: `club_id,review_id,rating,published_at,text,author,owner_reply_text`.
Privalomi stulpeliai: `club_id`, `rating`, `published_at`, `text`.
Ataskaitos JSON: `{"<club_id>": {"displayed_review_count": 2 | null, "last_error": null | "tekstas", "checked_at": "ISO laikas"}}`.

## Demonstravimo žingsniai

Prieš demonstraciją galima išvalyti archyvą: ištrinti katalogą `data/`.

```bash
# 1. Pirmas rinkimas be ataskaitos: Maps skaičius nežinomas → unverified
python3 -m gym_sync --tenant gym-plius sync --csv samples/gym-plius/01-pirmas-rinkimas.csv

# 2. Pagrindinis scenarijus: r1 + naujas r2, Maps rodo 2 → 2 įrašai, missing 0, complete
python3 -m gym_sync --tenant gym-plius sync --csv samples/gym-plius/02-pakartotinis-rinkimas.csv --report samples/gym-plius/ataskaita-maps-2.json

# 3. Tas pats importas dar kartą → vis dar 2 įrašai (dublikatų nėra)
python3 -m gym_sync --tenant gym-plius sync --csv samples/gym-plius/02-pakartotinis-rinkimas.csv --report samples/gym-plius/ataskaita-maps-2.json

# 4. Konfliktas: sutrumpintas tekstas nepakeičia pilno teksto
python3 -m gym_sync --tenant gym-plius sync --csv samples/gym-plius/03-sutrumpintas-tekstas.csv
python3 -m gym_sync --tenant gym-plius reviews --club gym-vilnius-mokslininku-g-6a

# 5. Klaida: rating = 6 → „CSV 2 eilutė: ...“, archyvas nepakinta
python3 -m gym_sync --tenant gym-plius sync --csv samples/gym-plius/04-klaidingas-ivertinimas.csv

# 6. Rinkimo klaida ataskaitoje → error
python3 -m gym_sync --tenant gym-plius sync --csv samples/gym-plius/01-pirmas-rinkimas.csv --report samples/gym-plius/ataskaita-klaida.json

# 7. Antras klientas: Maps rodo 5, archyve 3 → partial, trūksta 2
python3 -m gym_sync --tenant lemon-gym sync --csv samples/lemon-gym/atsiliepimai.csv --report samples/lemon-gym/ataskaita.json

# 8. Klientų atskyrimas: lemon-gym negali skaityti ir rašyti gym-plius klubo duomenų
python3 -m gym_sync --tenant lemon-gym reviews --club gym-vilnius-mokslininku-g-6a
python3 -m gym_sync --tenant lemon-gym sync --csv samples/gym-plius/02-pakartotinis-rinkimas.csv
python3 -m gym_sync --tenant lemon-gym coverage
```

Klaidos atveju programa išveda pranešimą `Klaida: ...` ir grąžina išėjimo kodą 1.

## Verslo taisyklės

1. Įrašas priimamas tik tada, kai `club_id` yra dabartinio kliento kataloge, `rating` yra sveikas skaičius nuo 1 iki 5,
   o `published_at` yra ISO data. Viena klaidinga eilutė atmeta visą CSV dar prieš įrašymą į bazę.
2. Atsiliepimą identifikuoja `(club_id, review_id)` (bazėje – kartu su `tenant_id`). Jei `review_id` nepateiktas,
   jis sudaromas iš klubo, datos, įvertinimo, autoriaus ir teksto (`sha256:...`).
3. Jei naujas komentaras ar savininko atsakymas baigiasi „… More“ / „... Daugiau“, išlaikomas anksčiau išsaugotas pilnas tekstas.
4. Aprėpties būsena:

| Būsena | Kada |
| --- | --- |
| `error` | Rinkimo ataskaitoje užregistruota klaida |
| `unverified` | Maps rodomas skaičius nežinomas; `missing` neskaičiuojamas |
| `complete` | Maps skaičius žinomas, archyve bent tiek įrašų ir nėra sutrumpintų tekstų |
| `partial` | Maps skaičius žinomas, bet trūksta įrašų arba lieka sutrumpintų tekstų (reikia rinkti pakartotinai) |

## Kodo struktūra

```
gym_sync/
  domain.py         Domeno objektai ir grynosios taisyklės: merge_review, keep_full_text, classify_coverage
  csv_parser.py     CSV validavimas ir Review objektų sudarymas, fallback ID
  sync_service.py   ReviewSyncService – pagrindinio scenarijaus eiga (validuoti → sujungti → išsaugoti → įvertinti)
  repository.py     ReviewRepository sąsaja ir SQLite įgyvendinimas, apribotas vienu tenant_id
  tenants.py        Klientai ir jų klubų katalogas
  report_file.py    Rinkimo ataskaitos JSON nuskaitymas
  cli.py            Komandinės eilutės sąsaja (argumentai, failai, išvedimas)
tests/              Automatiniai testai
config/             Iš anksto paruošti klientai
samples/            Pavyzdiniai duomenys
```

**Projektavimo sprendimai:**

- **Logikos atskyrimas.** Verslo taisyklės (`domain.py`) nežino apie SQLite, failus ar CLI, todėl jas galima testuoti tiesiogiai.
  `cli.py` tik nuskaito argumentus ir failus, o visą darbą perduoda `ReviewSyncService`.
- **Repository šablonas ir priklausomybių injekcija (DIP).** `ReviewSyncService` gauna klientą ir saugyklą per konstruktorių
  ir priklauso nuo `ReviewRepository` sąsajos, ne nuo konkrečios bazės. Testuose perduodama SQLite bazė atmintyje.
- **Viena atsakomybė (SRP).** Validavimas, sujungimas, aprėpties vertinimas, saugojimas ir sąsaja yra atskiruose moduliuose.
  Sutrumpinto teksto taisyklė aprašyta vienoje vietoje (`is_shortened`) ir naudojama ir sujungimui, ir aprėpčiai.
- **Klientų izoliacija sistemos logikoje.** Kiekviena eilutė turi `tenant_id`, kuris yra pirminio rakto dalis.
  `SqliteReviewRepository` sukuriamas vienam klientui ir kiekvienoje užklausoje filtruoja pagal `tenant_id`,
  o paslauga papildomai tikrina, ar klubas priklauso klientui (`AccessDeniedError`, validavimo klaida).
- **Atomiškumas.** Visas CSV patikrinamas prieš įrašymą, o įrašymas vyksta vienoje transakcijoje.

## Pakeitimai nuo I etapo

- Pridėtas bazinis kelių klientų palaikymas: klientas yra sporto klubų tinklo vadyba, turinti savo klubų katalogą.
- Pridėta būsena `partial` (I etapo rizikų lentelėje minima „dalinė aprėptis“), kai Maps skaičius žinomas, bet trūksta įrašų arba lieka sutrumpintų tekstų.
- Sąsaja šiame etape – komandinė eilutė; rinkimo modulis (Playwright), filtravimas, eksportas ir AI analizė neįtraukti,
  nes II etapui jų nereikia. Įvestis – CSV ir rinkimo ataskaita, kokias formuoja rinktuvas.
- Testai rašomi tik Python (`unittest`), nes pagrindinis modulis įgyvendintas Python.
