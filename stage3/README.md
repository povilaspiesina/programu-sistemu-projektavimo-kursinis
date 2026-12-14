# Sporto klubų atsiliepimų SaaS sistema

Kursinio darbo III dalis: galutinis keliems klientams skirtas sprendimas. Klientai yra sporto klubų tinklų vadybos
(`gym-plius`, `lemon-gym`). Kiekvienas klientas mato ir keičia tik savo klubų atsiliepimus.

- **Architektūros dokumentas:** [docs/architekturos-dokumentas.md](docs/architekturos-dokumentas.md)
- **Kokybės atributo (duomenų vientisumo) rezultatai:** [docs/kokybes-bandymo-rezultatai.md](docs/kokybes-bandymo-rezultatai.md), pakartojimas – skyrius [Kokybės atributo bandymas](#kokybės-atributo-bandymas)
- **Ankstesni etapai:** [I etapo dokumentas](../1-etapo-projektavimo-dokumentas.md), [II etapo prototipas](../stage2/)

## Kas kur veikia

| Dalis | Kur veikia | Aplankas |
| --- | --- | --- |
| Valdymo skydelis (naršyklėje), HTTP API, pagrindinis sinchronizavimo ir aprėpties modulis | Konteineryje `api` (vietoje) arba Render debesyje | `gym_sync/` |
| PostgreSQL duomenų bazė | Konteineryje `db` (vietoje) arba valdoma Render DB | – |
| Google Maps rinktuvas | Naudotojo kompiuteryje (reikia matomos Chrome ir Google prisijungimo), duomenis siunčia į API | `collector/` |

## Reikalingi įrankiai

| Įrankis | Kam |
| --- | --- |
| Docker su Docker Compose v2 | Sistemos paleidimas konteineriuose |
| Python 3.10+ | Demonstracijos ir kokybės bandymo scenarijai (tik standartinė biblioteka); testai be Docker |
| Node.js 18+ ir Google Chrome | Tik rinktuvui |

## Paleidimas vietoje

Visos komandos vykdomos iš aplanko `stage3/`.

Paruošimas (vieną kartą):

```bash
cp .env.example .env
```

Paleidimas viena komanda:

```bash
docker compose up --build
```

Atidarykite <http://localhost:8000> ir prisijunkite vienu iš demonstracinių naudotojų (slaptažodis – `DEMO_PASSWORD` iš `.env`, numatyta `demo123`):

| Naudotojas | Klientas | Rolė | Leidžiama |
| --- | --- | --- | --- |
| `gym-vadovas` | `gym-plius` | `manager` | Įkelti rinkimo duomenis, keisti nustatymus, skaityti |
| `gym-analitikas` | `gym-plius` | `analyst` | Tik skaityti |
| `lemon-vadovas` | `lemon-gym` | `manager` | Kaip `gym-vadovas`, bet tik Lemon Gym klubams |
| `lemon-analitikas` | `lemon-gym` | `analyst` | Tik skaityti |
| `bandymu-vadovas` | `bandymai` | `manager` | Atskiras klientas kokybės bandymui |

Sustabdyti: `docker compose down` (duomenys lieka tome `db-data`; `docker compose down -v` juos ištrina).

### Konfigūracija iš aplinkos kintamųjų

`docker-compose.yml` perduoda konteineriams reikšmes iš `.env`. Kodas jas skaito `gym_sync/server.py` (`config_from_env`) ir `gym_sync/seed.py`.

| Kintamasis | Paskirtis |
| --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | DB konteinerio paskyra; iš jų sudaromas `api` kintamasis `DATABASE_URL` |
| `DATABASE_URL` | DB jungtis (`postgresql://...`); be jo naudojamas vietinis SQLite failas `data/api.sqlite3` |
| `AUTH_SECRET` | Žetonų parašo raktas, bent 32 simboliai |
| `TOKEN_TTL_MINUTES` | Žetono galiojimas minutėmis (numatyta 60) |
| `DEMO_PASSWORD` | Demonstracinių naudotojų iš `config/users.json` slaptažodis |
| `SEED_REVIEWS` | `1` (numatyta) – paleidžiant įkelti surinktus atsiliepimus iš `seed/` į tuščią archyvą; `0` – neįkelti |
| `GYM_SYNC_TENANTS` | Klientų ir jų klubų sąrašas (numatyta `config/tenants.json`) |
| `PORT`, `API_PORT` | Prievadas konteineryje / kompiuteryje |
| `DB_PORT` | PostgreSQL prievadas tik šiam kompiuteriui (`127.0.0.1`), numatyta 5432 |

### Demonstracinis scenarijus

Kai sistema veikia, kitame terminale:

```bash
python3 scripts/demo.py --base-url http://localhost:8000 --password demo123
```

Scenarijus per API atlieka importą, pakartotinį importą, klaidingo CSV atmetimą, rolės draudimą, svetimo kliento
draudimą ir kliento nustatymo palyginimą abiem klientams. Tą patį galima padaryti ir skydelyje.

### Jau surinkti duomenys

`seed/` yra tikri Google Maps atsiliepimai, surinkti rinktuvu 2026 m. spalį (`reviews.sqlite3.gz` ir
`scrape-report.json` iš lithuanian-gym-reviews). Konteineris paleidžiamas komanda `python -m gym_sync.seed`, kuri juos
įkelia į PostgreSQL automatiškai (`gym_sync/seed_reviews.py`): Gym+ 9 616 atsiliepimų, Lemon Gym 6 585. Kitų tinklų
klubai praleidžiami. Duomenys įkeliami tik į tuščią kliento archyvą, todėl kiti paleidimai jų nekeičia, o duomenys išlieka
Docker tome `db-data` (dingsta tik po `docker compose down -v`). Debesyje tas pats įvyksta pirmo diegimo metu.

Jau veikiančią sistemą tais pačiais duomenimis galima papildyti ir per API, kaip tai daro rinktuvas:

```bash
python3 scripts/import_seed.py --base-url http://localhost:8000 --password demo123
```

### Prieiga prie duomenų bazės

```bash
docker compose exec db psql -U gym gym_sync      # pvz.: \dt ; SELECT tenant_id, count(*) FROM reviews GROUP BY 1;
```

Grafine programa (TablePlus, DBeaver): `localhost:5432`, naudotojas `gym`, slaptažodis `gym-slaptazodis`, DB `gym_sync`
(reikšmės iš `.env`). Prievadas atvertas tik šiam kompiuteriui.

## Rinktuvas

```bash
cd collector
npm ci
node maps_scraper.js login          # atsidariusioje Chrome prisijunkite prie Google Maps, tada Enter
export GYM_SYNC_API_URL=http://localhost:8000      # arba debesies adresas
export GYM_SYNC_USER=gym-vadovas GYM_SYNC_PASSWORD=demo123
node maps_scraper.js run --club gym-vilnius-gedimino-pr-9 --max-reviews 20
node maps_scraper.js run --all      # visi atidaryti prisijungusio kliento klubai
```

Rinktuvas surenka atsiliepimus, išsaugo CSV kopiją `collector/data/` ir siunčia CSV su rinkimo ataskaita į `POST /api/sync`.
Aprėpties būseną nustato serveris. Svetimo tinklo klubo rinktuvas nepradeda, o serveris tokių duomenų nepriimtų.
Google Maps naudojimo sąlygos riboja automatizuotą rinkimą; jei Maps neveikia, tą patį rezultatą duoda
`samples/` CSV įkėlimas skydelio skiltyje „Įkėlimas“.

## Testai

```bash
docker compose exec api python -m unittest -v     # visi Python testai, įskaitant PostgreSQL saugyklos testus
cd collector && npm test                           # rinktuvo testai
```

Be Docker: `python3 -m pip install -r requirements.txt && python3 -m unittest -v` (PostgreSQL testai praleidžiami, jei nenustatytas `TEST_DATABASE_URL`).

| Testų failas | Kas tikrinama |
| --- | --- |
| `tests/test_sync_service.py` | II etapo testai be pakeitimų: I etapo įprastas, ribinis ir klaidos scenarijai, aprėpties taisyklės, izoliacija modulyje |
| `tests/test_settings.py` | Kliento nustatymas `complete_tolerance`: taisyklė ir tai, kad keičia tik to kliento rezultatą |
| `tests/test_auth.py` | Slaptažodžių maišos, žetonai (galiojimas, parašas, kitas procesas), rolės |
| `tests/test_api_access.py` | Per HTTP: prisijungimas, rolės, svetimo kliento skaitymas ir rašymas, nustatymo poveikis, API be būsenos |
| `tests/test_analytics.py` | Analizės suvestinė, filtrai pagal miestą, įvertinimą ir tekstą, CSV eksportas (ir jo pakartotinis importas); filtras nepasiekia svetimo kliento klubo |
| `tests/test_seed_reviews.py` | Pradiniai duomenys: kiekvienas klientas gauna tik savo klubus, antras paleidimas nieko nekeičia |
| `tests/test_integrity.py` | Kokybės atributo bandymas per API (SQLite atmintyje) ir jo pakartojamumas |
| `tests/test_postgres_repository.py` | PostgreSQL saugykla: unikalumas, pilno teksto išsaugojimas, transakcijos atšaukimas, izoliacija |
| `collector/test_api_client.js`, `collector/test_maps_scraper.js` | Rinktuvo ryšys su API ir rinkimo taisyklės |

## Kokybės atributo bandymas

Duomenų vientisumas tikrinamas I etape aprašytu scenarijumi per veikiančią sistemą (API + PostgreSQL):

```bash
python3 -m gym_sync.integrity_check --base-url http://localhost:8000 --password demo123 \
    --output docs/kokybes-bandymo-rezultatai.md
```

Scenarijus importuoja 100 žinomų ID, pakartoja importą, pateikia 10 sutrumpintų tekstų ir CSV su `rating = 6`, tada
patikrina būsenas, kai Maps skaičius žinomas, nežinomas ir kai užregistruota klaida. Išvedama lentelė „laukta – gauta –
PASS/FAIL“. Bandymą galima kartoti. Tą patį galima paleisti prieš debesį pakeitus `--base-url`.

## Diegimas debesyje (Render)

Debesies infrastruktūra aprašyta repozitorijos šaknies faile [`../render.yaml`](../render.yaml): Docker web servisas
(šis `Dockerfile`) ir valdoma PostgreSQL. `DATABASE_URL` Render įrašo pats, `AUTH_SECRET` sugeneruojamas.

Pirmas diegimas:

1. <https://dashboard.render.com> → **New** → **Blueprint** → pasirinkti šią GitHub repozitoriją ir šaką `main`.
2. Kai Render paprašo, įvesti `DEMO_PASSWORD`. Patvirtinti – sukuriami servisas `gym-reviews-saas` ir DB `gym-reviews-db`.
3. Kai diegimas baigtas, atidaryti `https://<serviso-adresas>.onrender.com/health`, tada skydelį.
4. Patikrinti visą scenarijų debesyje:

   ```bash
   python3 scripts/demo.py --base-url https://<serviso-adresas>.onrender.com --password <DEMO_PASSWORD>
   python3 -m gym_sync.integrity_check --base-url https://<serviso-adresas>.onrender.com --password <DEMO_PASSWORD>
   GYM_SYNC_API_URL=https://<serviso-adresas>.onrender.com node collector/maps_scraper.js run --club ...
   ```

Pakartotinis diegimas:

- Kiekvienas `git push` į `main`, keičiantis `stage3/`, perdiegia servisą automatiškai.
- Rankiniu būdu: serviso puslapyje **Manual Deploy** → **Deploy latest commit**.
- Iš naujo: ištrinti servisą ir DB, pakartoti 1–2 žingsnius su tuo pačiu `render.yaml`.

Nemokamas servisas „užmiega“ po ~15 min. neveikimo, todėl pirmoji užklausa gali užtrukti iki minutės.
Nemokama Render PostgreSQL galioja ribotą laiką. Jei ji nebetinka, `DATABASE_URL` galima nukreipti į kitą PostgreSQL
(pvz., Neon) serviso nustatymuose **Environment**.

## API

Interaktyvi dokumentacija: <http://localhost:8000/docs>. Visi `/api/*` maršrutai, išskyrus prisijungimą, reikalauja
antraštės `Authorization: Bearer <žetonas>`.

| Metodas ir kelias | Rolė | Ką daro |
| --- | --- | --- |
| `GET /health` | – | API ir DB būsena |
| `POST /api/login` | – | `{username, password}` → žetonas, klientas, rolė |
| `GET /api/me` | abi | Prisijungęs naudotojas |
| `GET /api/coverage` | abi | Kliento klubų aprėptis su klubo pavadinimu ir miestu |
| `GET /api/analytics?city=` | abi | Analizės suvestinė: įvertinimai, mėnesiai, miestai, klubai |
| `GET /api/reviews?city=&club=&rating=&q=&limit=` | abi | Visų kliento klubų atsiliepimai su filtrais, naujausi pirmi |
| `GET /api/export/reviews.csv?city=&club=&rating=&q=` | abi | Visi filtrus atitinkantys atsiliepimai CSV (galima vėl importuoti) |
| `GET /api/export/clubs.csv?city=` | abi | Klubų palyginimas CSV: skaičius, vidurkis, atsakymų dalis |
| `GET /api/clubs/{club_id}/reviews` | abi | Klubo atsiliepimai; svetimas klubas → 403 |
| `POST /api/sync` | `manager` | `{csv, reports}` → importas ir aprėptis; klaidingas CSV → 422 su eilute, nieko neįrašoma |
| `GET /api/settings` | manager | Kliento nustatymai (analitikas nustatymų nemato) |
| `PUT /api/settings` | `manager` | `{complete_tolerance}` keitimas |

## Kodo struktūra

```
gym_sync/
  domain.py, csv_parser.py, sync_service.py   Pagrindinis modulis (II etapas + kliento nustatymas)
  settings.py              Kliento nustatymai (TenantSettings)
  auth.py                  Slaptažodžiai, žetonai, rolės
  api.py                   HTTP API ir skydelio tarnavimas
  storage.py               Saugyklos pasirinkimas pagal DATABASE_URL, vienos užklausos DB sesija
  repository.py            Saugyklų sąsajos ir SQLite įgyvendinimas (CLI, testai)
  postgres_repository.py   PostgreSQL įgyvendinimas
  server.py, seed.py       Konfigūracija iš aplinkos, schema ir demonstraciniai naudotojai
  seed_reviews.py          Tikri atsiliepimai iš seed/ į tuščią archyvą paleidžiant
  analytics.py             Filtravimo ir statistikos modulis (I etapo schema): analizės suvestinė
  export.py                CSV eksportas: filtruoti atsiliepimai ir klubų palyginimas
  club_directory.py        Klubų katalogas (pavadinimas, adresas, miestas) iš config/clubs.json
  integrity_check.py       Kokybės atributo bandymas per API
  static/                  Valdymo skydelis (HTML, CSS, JS)
  cli.py                   II etapo komandinė eilutė (veikia ir toliau su SQLite)
collector/                 Google Maps rinktuvas ir jo ryšys su API
scripts/demo.py            Demonstracinis scenarijus per API
config/                    Klientai, klubai, demonstraciniai naudotojai
docs/                      Architektūros dokumentas ir bandymo rezultatai
```
