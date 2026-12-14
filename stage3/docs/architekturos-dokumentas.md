# Architektūros dokumentas

**Projektas**  Lietuvos sporto klubų atsiliepimų SaaS sistema. Sporto klubų tinklų vadyboms (klientams `gym-plius` ir `lemon-gym`) ji surenka savo klubų Google Maps atsiliepimus, saugo juos be dublikatų ir be prarasto teksto, parodo kiekvieno klubo duomenų aprėptį ir leidžia peržiūrėti atsiliepimus. Kiekvienas klientas mato ir keičia tik savo klubų duomenis.

## Projektavimas galutinėje sistemoje

**Naudotojo veiksmas**  Gym+ tinklo vadybininkas (`gym-vadovas`, rolė `manager`) savo kompiuteryje paleidžia rinktuvą klubui `gym-vilnius-gedimino-pr-9` arba skydelyje įkelia rinkimo CSV su ataskaita. Įvestis yra CSV eilutės (`club_id`, `review_id`, `rating`, `published_at`, `text`, ...) ir ataskaita `{"displayed_review_count": 3, "last_error": null}`. API pagal žetoną nustato klientą `gym-plius`, pagrindinis modulis patikrina ir sujungia įrašus su archyvu ir pritaiko **kliento nustatymą** `complete_tolerance`. Rezultatas yra atsakymas `{"received": 2, "coverage": [{"status": "partial", "stored": 2, "displayed": 3, "missing": 1}]}`, o skydelio skiltyje „Aprėptis“ matoma ta pati būsena. Jei Gym+ nustatymas yra `complete_tolerance = 1`, tas pats įvesties rinkinys grąžina `complete`.

### Sistemos schema

```mermaid
flowchart LR
    subgraph PC["Naudotojo kompiuteris"]
        RK["Rinktuvas<br/>maps_scraper.js + api_client.js"]
        NR["Naršyklė<br/>valdymo skydelis"]
    end
    G["Google Maps"]
    subgraph SRV["Serveris (docker compose konteineriai)"]
        A["HTTP API<br/>api.py"]
        AU["Prisijungimas ir rolės<br/>auth.py"]
        S["ReviewSyncService<br/>pagrindinis modulis"]
        ST["Saugyklos sesija<br/>storage.py"]
        P[("PostgreSQL<br/>reviews, collection_reports,<br/>users, tenant_settings")]
    end
    RK -->|"nuskaito atsiliepimus"| G
    RK -->|"POST /api/sync<br/>Bearer žetonas, CSV + ataskaita"| A
    NR -->|"JSON + Bearer žetonas"| A
    A -->|"1. žetonas → naudotojas, klientas, rolė"| AU
    A -->|"2. sesija užklausai"| ST
    ST -->|"kliento nustatymai, saugykla su tenant_id"| A
    A -->|"3. klientas iš žetono + nustatymai"| S
    S -->|"4. validavimas, (tenant, club, review) tapatybė,<br/>pilno teksto taisyklė, complete_tolerance"| ST
    ST --> P
    A -->|"aprėptis JSON"| NR
```

Sprendimą lemiančios taisyklės taikomos dviejose vietose: teisė (rolė ir klientas) tikrinama API sluoksnyje prieš kviečiant modulį, o duomenų taisyklės ir kliento nustatymas – pagrindiniame modulyje.

| Komponentas schemoje | Atsakomybė šiame scenarijuje | Vieta galutiniame kode |
| --- | --- | --- |
| Rinktuvas | Surenka klubo atsiliepimus iš Google Maps, suformuoja CSV ir ataskaitą, prisijungia kliento vadybininku ir siunčia duomenis. Aprėpties pats nebeskaičiuoja – naudoja serverio atsakymą | `collector/maps_scraper.js` (`apiReport`, eilutė su `api.uploadClub`), `collector/api_client.js` (`ApiClient.uploadClub`) |
| Valdymo skydelis | Prisijungimas, aprėpties lentelė su miesto ir būsenos filtrais, analizės grafikai, atsiliepimai su filtrais, CSV įkėlimas ir nustatymai (tik vadybininkui). Logikos ir teisių sprendimų neturi | `gym_sync/static/app.js` |
| Filtravimo ir statistikos modulis | Iš kliento atsiliepimų skaičiuoja suvestinę: vidurkį, įvertinimų pasiskirstymą, mėnesius, miestus ir klubus | `gym_sync/analytics.py`: `summarize`; `gym_sync/export.py`; `gym_sync/api.py`: `/api/analytics`, `/api/reviews`, `/api/export/*.csv`, `selected_clubs` |
| HTTP API | Iš `Authorization` antraštės atkuria naudotoją, patikrina rolę, sukuria `ReviewSyncService` užklausai su klientu iš žetono ir to kliento nustatymais | `gym_sync/api.py`: `current_user`, `require_role`, `service_for`, `sync` |
| Prisijungimas ir rolės | Tikrina slaptažodžio maišą, išduoda ir tikrina pasirašytą žetoną su `tenant` ir `role`, `Principal.require` draudžia veiksmą netinkamai rolei | `gym_sync/auth.py`: `authenticate`, `TokenService`, `Principal.require` |
| Pagrindinis modulis | Validuoja visą CSV prieš įrašymą, tikrina, ar klubai priklauso klientui, sujungia įrašus vienoje transakcijoje, nustato aprėpties būseną pagal `complete_tolerance` | `gym_sync/sync_service.py`: `ReviewSyncService.sync`, `coverage`, `_ensure_owned`; `gym_sync/domain.py`: `merge_review`, `classify_coverage` |
| Saugyklos sesija ir saugyklos | Kiekvienai užklausai atidaro DB jungtį, pateikia vieno kliento atsiliepimų saugyklą ir nustatymus; uždaro jungtį po atsakymo | `gym_sync/storage.py`: `PostgresStorage.session`; `gym_sync/postgres_repository.py`: `PostgresReviewRepository` |
| PostgreSQL | Saugo visą būseną. Pirminis raktas `(tenant_id, club_id, review_id)`, `CHECK (rating BETWEEN 1 AND 5)` | `gym_sync/postgres_repository.py`: `SCHEMA` |

**Pasirinkimas ir jo pagrindimas**  Svarbiausias sprendimas yra priklausomybių inversija (DIP) `ReviewSyncService` konstruktoriuje (`gym_sync/sync_service.py`, `__init__`). Paslauga gauna klientą, saugyklą (`ReviewRepository` protokolas, `gym_sync/repository.py`) ir kliento nustatymus (`TenantSettings`) iš išorės, o ne pati juos susikuria. Tai išsprendė dvi III etapo problemas:

1. II etape duomenys buvo SQLite faile, o debesyje konteinerio diskas laikinas ir API turi būti be būsenos. Pridėjus `PostgresReviewRepository` su tais pačiais metodais, sinchronizavimo logika liko nepakeista. Tai matyti iš to, kad II etapo testai (`tests/test_sync_service.py`) vykdomi be pakeitimų ir praeina, o `tests/test_postgres_repository.py` tą pačią paslaugą vykdo su PostgreSQL.
2. Kliento nustatymas turėjo pakeisti modulio elgesį, bet modulis neturi žinoti, iš kur nustatymai ateina (DB, failas, testas). API juos perskaito iš `tenant_settings` ir perduoda per konstruktorių (`gym_sync/api.py`, `service_for`). Pati taisyklė yra viena gryna funkcija `classify_coverage` (`gym_sync/domain.py`), o naujas parametras `tolerance` turi numatytą reikšmę 0. Taip esamas elgesys liko toks pat ir ankstesnio kodo keisti nereikėjo (OCP).

Antras sprendimas yra rolių tikrinimas kaip FastAPI priklausomybė (`require_role` `gym_sync/api.py`). Leidžiamos rolės nurodomos maršruto parašu (`Depends(managers)`), todėl teisės matomos vienoje vietoje ir negali būti pamirštos maršruto viduje.

**Nedidelis pakeitimas ir testas**  Dabar `complete_tolerance` yra absoliutus trūkstamų atsiliepimų skaičius. Jei klientas norėtų procentinės ribos (pvz., „complete“, kai trūksta ne daugiau kaip 2 % Maps rodomų atsiliepimų), keisčiau `TenantSettings` (`gym_sync/settings.py`, naujas laukas `complete_tolerance_percent`) ir vieną sąlygą `classify_coverage` (`gym_sync/domain.py`, eilutė `elif missing <= tolerance ...`), o API ir paslauga liktų tokie patys. Testas `tests/test_settings.py`: kai Maps rodo 100, archyve 98, nustatymas 2 % → `complete`; kai archyve 97 → `partial`. Kitas klientas su numatytu nustatymu, kai archyve 98, turi likti `partial`.

> II etapo testai: `docker compose exec api python -m unittest -v` (arba `python3 -m unittest -v`). `tests/test_sync_service.py` nepakeistas ir įrodo, kad pagrindinė funkcija tebeveikia. `tests/test_settings.py::SettingAffectsOnlyOwnTenantTest` įrodo, kad III etapo nustatymas keičia tik to kliento rezultatą.

## Pagrindinis kokybės atributas

**Atributas ir įgyvendintas sprendimas**  Duomenų vientisumas, kaip ir I etape. Klubų tinklo vadybininkas lygina klubus pagal atsiliepimų vidurkius ir aprėptį, todėl dublikatai, prarasti pilni tekstai ar klaidingai pažymėta „complete“ būsena iškreiptų sprendimus. Sprendimas kode:

- Pirminis raktas `(tenant_id, club_id, review_id)` ir `CHECK (rating BETWEEN 1 AND 5)` duomenų bazėje (`gym_sync/postgres_repository.py`, `SCHEMA`). Pakartotinis importas daro `ON CONFLICT ... DO UPDATE`, o ne naują eilutę.
- Visas CSV patikrinamas prieš įrašymą (`gym_sync/csv_parser.py`, `ReviewCsvParser.parse`), o įrašymas vyksta vienoje transakcijoje (`ReviewSyncService.sync`, `with self._repository.transaction()`). Klaidinga eilutė atmeta visą failą.
- Konflikto taisyklė: tekstas, kuris baigiasi „… More“, nepakeičia anksčiau išsaugoto pilno teksto (`gym_sync/domain.py`, `keep_full_text`, `merge_review`).
- Aiškios aprėpties būsenos (`classify_coverage`): `error`, `unverified` (nežinomas Maps skaičius nelaikomas nuliu), `partial`, `complete`.

**Pakartojamas bandymas**  Bandymas vykdomas per veikiančią sistemą: HTTP API konteineryje `api` ir PostgreSQL 16 konteineryje `db` (`docker compose up --build`), atskiras bandymų klientas `bandymai` su vienu klubu, `complete_tolerance = 0` (nustatoma bandymo pradžioje). Žingsniai: 100 CSV eilučių su ID `b001`–`b100` ir ataskaita „Maps rodo 100“ → tas pats CSV dar kartą → 10 tų pačių ID su tekstu „Pilnas bandymo … More“ → 10 eilučių CSV su naujais ID, kurio 6 eilutėje `rating = 6` → ataskaita be Maps skaičiaus → ataskaita su `last_error`. Komanda (iš `stage3/`):

```bash
python3 -m gym_sync.integrity_check --base-url http://localhost:8000 --password demo123 --output docs/kokybes-bandymo-rezultatai.md
```

Kodas – `gym_sync/integrity_check.py`. Tas pats scenarijus be tinklo vykdomas automatiniame teste `tests/test_integrity.py`, kuris dar patikrina, kad pakartotinis paleidimas duoda tą patį rezultatą.

| Sėkmės kriterijus | Faktinis rezultatas | Išvada ir įrodymas |
| --- | --- | --- |
| Po pakartotinių importų lieka tiksliai 100 unikalių įrašų | Po pirmo importo 100, po pakartotinio 100, po 10 sutrumpintų tekstų 100 | Pasiekta. [docs/kokybes-bandymo-rezultatai.md](kokybes-bandymo-rezultatai.md), 1–3 eilutės |
| Nė vienas pilnas komentaras nepakeistas sutrumpintu | Pakeistų pilnų tekstų: 0 iš 10 | Pasiekta, ten pat |
| Klaidingas failas neprideda nė vieno įrašo | HTTP 422, klaida nurodo 6 eilutę, įrašų lieka 100 | Pasiekta, ten pat, 4 skyrius |
| Maps rodo 100, nėra klaidos ir sutrumpintų tekstų → `complete`; nežinomas skaičius → `unverified`; registruota klaida → `error` | `complete`; `unverified, missing=None`; `error` | Pasiekta, ten pat, 1, 5 ir 6 skyriai |

Bendras rezultatas: 10 iš 10 kriterijų pasiekta (vietinis paleidimas su PostgreSQL). Rezultatas sutampa su I etape nustatytu tikslu, tikslas ir atributas nekeisti. Bandymas debesyje neatliktas, nes sistema ten neįdiegta.

## SaaS veikimas ir paleidimas

**Prisijungimas ir klientų izoliacija**  Klientas niekada neimamas iš užklausos. `current_user` (`gym_sync/api.py`) iš žetono atkuria `Principal` su `tenant_id`, o `service_for` sukuria `ReviewSyncService` tik tam klientui. Toliau taikomi du barjerai: `ReviewSyncService._ensure_owned` ir CSV validavimas tikrina, ar klubas priklauso klientui, o kiekviena SQL užklausa filtruoja pagal `tenant_id` (`PostgresReviewRepository`). Bandymas (`tests/test_api_access.py::TenantIsolationTest`, `scripts/demo.py`): `lemon-vadovas` kviečia `GET /api/clubs/gym-vilnius-virsuliskiu-g-40/reviews` → **403** „Klubas ... nepriklauso klientui 'lemon-gym'“. Bandymas įrašyti to klubo atsiliepimą su tuo pačiu `review_id` → **422** „klubas ... nėra šio kliento kataloge“, o bandymas pakeisti to klubo rinkimo ataskaitą → **403**. Gym+ archyvas po abiejų bandymų nepakitęs (testas tikrina įrašų reikšmes ir būseną).

**Rolės**  Veiksmas – rinkimo duomenų importas `POST /api/sync`. Rolė tikrinama `require_role(Role.MANAGER)` priklausomybe (`gym_sync/api.py`), kuri kviečia `Principal.require` (`gym_sync/auth.py`). `gym-vadovas` (manager) → **200**, `{"received": 2, ...}`. `gym-analitikas` (analyst) → **403** „Rolė 'analyst' negali atlikti šio veiksmo“, nieko neįrašoma. Analitikas gali skaityti aprėptį ir atsiliepimus (200). Nustatymų analitikas neturi: `GET` ir `PUT /api/settings` → 403. Skydelis analitikui įkėlimo skilties nerodo, bet tai tik patogumas – sprendžia serveris.

**Kliento konfigūracija**  Keičiamas Gym+ nustatymas `complete_tolerance` (lentelė `tenant_settings`, `PUT /api/settings`). Abiem klientams sudaroma ta pati situacija: Maps rodo vienu atsiliepimu daugiau, nei yra archyve. Prieš pakeitimą: Gym+ `gym-vilnius-virsuliskiu-g-40` – `partial` (archyve 2, Maps 3, trūksta 1), Lemon Gym `lemon-gym-vilnius-sauletekio-al-17` – `partial` (archyve 3, Maps 4, trūksta 1). Gym+ vadybininkui nustačius `complete_tolerance = 1`: Gym+ – `complete`, Lemon Gym – vis dar `partial`. Kad pakeitimas paveikė tik Gym+, rodo ir tai, kad Lemon Gym `GET /api/settings` toliau grąžina 0. Įrodymas – `scripts/demo.py` išvestis ir `tests/test_api_access.py::TenantSettingTest`.

**API užklausa**  `GET /api/coverage` su `Authorization: Bearer <žetonas>`: (1) `TokenService.verify` patikrina parašą ir galiojimą ir iš žetono paima naudotoją, klientą ir rolę – serveris nesaugo sesijų; (2) `storage.session()` atidaro naują DB jungtį; (3) iš DB perskaitomi kliento nustatymai, sukuriama nauja `ReviewSyncService` instancija; (4) aprėptis apskaičiuojama iš DB eilučių; (5) jungtis uždaroma. Proceso atmintyje tarp užklausų nelieka jokių duomenų, todėl užklausą gali aptarnauti bet kuris procesas, turintis tą patį `AUTH_SECRET` ir `DATABASE_URL`. Patikrinta dviem būdais: `tests/test_api_access.py::StatelessApiTest` sukuria naują programos instanciją ir ji priima ankstesnės instancijos išduotą žetoną; rankiniu būdu `docker compose restart api` – tas pats žetonas ir duomenys veikia po perkrovimo.

**Vietinis paleidimas**  Paruošimas aprašytas [README](../README.md#paleidimas-vietoje): `cp .env.example .env`. Paleidimas viena komanda: `docker compose up --build`. `docker-compose.yml` perduoda `api` konteineriui `DATABASE_URL`, `AUTH_SECRET`, `TOKEN_TTL_MINUTES`, `DEMO_PASSWORD` iš `.env`, o `db` konteineriui – `POSTGRES_*`. Kodas juos skaito `gym_sync/server.py` (`config_from_env`) ir `gym_sync/seed.py`; be `AUTH_SECRET` API nepasileidžia. Paleidimo metu sukuriama schema ir demonstraciniai naudotojai, `api` laukia, kol `db` sveikatos patikra praeina.

## Architektūros dokumentas ir AI

### Kas pasikeitė nuo I etapo ir kodėl

**Pradinis projektas**  [I etapo projektavimo dokumentas](../../1-etapo-projektavimo-dokumentas.md), 2 skyrius (apimtis), 4 skyrius (kokybės atributas) ir 5 skyrius (struktūra ir technologijos).

| I etapo planas | Galutinis sprendimas | Pakeitimo priežastis ir pasekmė |
| --- | --- | --- |
| Vietinė sistema, Electron darbalaukio programa; naudotojų paskyros ir debesijos serveris į apimtį neįeina | Hibridinis SaaS: skydelis, API, pagrindinis modulis ir PostgreSQL konteineriuose (`docker compose`), rinktuvas naudotojo kompiuteryje | III etapas reikalauja kelių klientų sistemos su prisijungimu. Rinktuvas liko vietoje, nes Google Maps atsiliepimus rodė tik matomoje naršyklėje su Google prisijungimu. Pasekmė: teisės tikrinamos vienoje vietoje (serveryje), o rinktuvas tapo API klientu |
| Rinktuvas importuoja duomenis tiesiai į vietinę SQLite bazę | Rinktuvas siunčia CSV ir ataskaitą į `POST /api/sync` | Kliento izoliacija ir vientisumas turi būti užtikrinami serveryje. Rinktuve pakeista tik išsaugojimo vieta (`api_client.js`), rinkimo logika nepakito |
| SQLite duomenų bazė | PostgreSQL veikimui, SQLite – II etapo CLI ir greitiems testams | Debesyje konteinerio diskas laikinas, o API turi būti be būsenos. Dėl II etape įvesto `ReviewRepository` protokolo `ReviewSyncService` nekeistas |
| Filtravimo ir statistikos modulis su suvestinėmis | Skiltis „Analizė“ (rodikliai ir 4 grafikai) bei filtrai pagal miestą, klubą, žvaigždutes ir tekstą | Įgyvendinta kaip planuota. Filtrai veikia serveryje, todėl net filtras su svetimo kliento klubu grąžina tik savo kliento duomenis. CSV eksportas (filtruoti atsiliepimai ir klubų palyginimas) – `gym_sync/export.py` |
| HTML/CSS/JS sąsaja Electron lange | HTML/CSS/JS skydelis, tarnaujamas to paties API | Ta pati technologija, tik pasiekiama per naršyklę kiekvienam klientui; atskiro serverio nereikia |
| Aprėptis `complete` tik kai trūksta 0 | Kliento nustatymas `complete_tolerance`, numatyta reikšmė 0 | Reikalavimas turėti kliento nustatymą. Numatyta reikšmė išlaiko I etapo taisyklę ir kokybės kriterijų (bandyme naudojamas 0) |
| Node.js ir Python automatiniai testai | Python `unittest` (modulis, API, PostgreSQL) ir Node `node:test` (rinktuvas) | Kaip planuota; Node testai tikrina rinktuvo ryšį su API |
| Pasirenkama AI santraukų funkcija | Neįgyvendinta | Ne bazinis III etapo reikalavimas; pagrindinis modulis AI nenaudoja, kaip ir planuota I etape |
| Kokybės atributas – duomenų vientisumas | Nepakeistas, bandymas vykdomas per API su PostgreSQL | Pradinis sprendimas (sudėtinis raktas, validavimas prieš įrašymą, pilno teksto taisyklė, aiškios būsenos) pasiteisino: visi 10 kriterijų pasiekti |

### AI panaudojimas

AI naudojau projekto struktūrai, kodavimui, dokumentacijai ir auditui. Pasiūlymus vertinau ir galutinius sprendimus priėmiau pats.

| Įrankis ir užduotis | Kas sugeneruota ir panaudota | Ką atmetėte ar perrašėte ir kodėl | Kaip patikrinote |
| --- | --- | --- | --- |
| Claude Opus 5.5: architektūros pasiūlymas ir projekto struktūra | Pasiūlymai, kaip sujungti sistemas ir modulius bei kaip juos įgyvendinti, ir sugeneruota bendra projekto struktūra. Panaudota labai panaši arba identiška struktūra, kokia buvo pasiūlyta | Esminių struktūros dalių neatmečiau, nes pasiūlymas tiko projektui | Pats peržiūrėjau struktūrą ir tikrinau ją derindamas (debug) kūrimo eigoje |
| Claude Sonnet 5.5: kodavimas | Kodas ir atskirų klaidų pataisymai | Pats dalyvavau visame procese ir sprendžiau, kuriuos pakeitimus palikti | Tikrinau, ar kodas veikia ir ar nesikerta su testais bei kitomis klasėmis |
| Claude Sonnet 5.5 (atskirai nuo kodavimo): programos auditas | Pastabos ir pakeitimų pasiūlymai, darbo tikslų ir atitikties užduočiai patikra | Ne visus pasiūlymus įgyvendinau, nes ne visi jie esminiai šiam etapui | Pasiūlymus vertinau ir sprendimus priėmiau pats pagal užduoties reikalavimus |
| Sol 6.2: programos auditas | Pastabos ir pakeitimų pasiūlymai, darbo tikslų ir atitikties užduočiai patikra | Ne visus pasiūlymus įgyvendinau, nes ne visi jie esminiai šiam etapui | Pasiūlymus vertinau ir sprendimus priėmiau pats pagal užduoties reikalavimus |
| Claude Opus 5.5: III užduoties dokumentų generavimas (architektūros dokumentas ir README) | Padėjo sugeneruoti README (paleidimo, testų ir demonstravimo aprašymą) ir architektūros dokumentą, taip pat suredaguoti šį skyrių | Iš architektūros dokumento pašalinti teiginiai apie veikimą debesyje, nes diegimas ten neatliktas | Viską tikrinau pats |
| Claude Opus 5.5: III etapo auditas | Reikalavimų kontrolinis sąrašas, pastabos ir pasiūlymai | Kol kas neįgyvendinau apsaugos nuo lygiagrečių to paties atsiliepimo importų, 422 atsakymo vietoje 500 kai kuriai netinkamai įvesčiai ir prisijungimo bandymų ribojimo, nes nelaikau jų esminiais šiam etapui | Pasiūlymus vertinau pats. Audito metu paleisti 58 Python testai praėjo, kokybės bandymas davė 10/10 |

**AI kaip sistemos funkcija**  Sistema AI nenaudoja. Pagrindinio modulio sprendimai (įrašų priėmimas, sujungimas, aprėpties būsena) yra deterministinės taisyklės.

## Diegimas debesyje

Diegimas debesyje neatliktas, todėl į papildomus balus už jį nepretenduoju. Sistema veikia vietoje konteineriuose. Repozitorijoje yra tik paruošta, bet neišbandyta Render konfigūracija [`render.yaml`](../../render.yaml).
