# Citizen Core

Szuverén, lokálisan futó operatív döntési kernel. Python mag,
nyelvfüggetlen JSON-szerződésekkel, hogy a mag később Rustba
portolható legyen a szerződések mögött.

## Gyors pilotindítás szintetikus adatokkal

Tiszta, helyi adatbázis esetén:

```bash
cd core
python3 -m citizen.server
```

Nyisd meg a terminálban jelzett `http://127.0.0.1:8765` címet. Első indításkor a szerver 100+ jelölt, szintetikus CIVITAS-objektumot, kapcsolatot, hétvégi energia-idősort, eseményt és munkalapot tölt be. A belépési felhasználó `polgarmester`; az egyszer generált jelszót a szerver kiírja, és fájlba menti a DB mellé: `citizen.db.pilot-credentials.txt` (0600 jogosultság, ahol támogatott). A DB alaphelye `~/.local/share/citizen/citizen.db`. Környezeti változóval saját admin adható meg: `CITIZEN_ADMIN_USER` és `CITIZEN_ADMIN_PASSWORD` együtt. A generált fixture letiltása: `CITIZEN_DEMO_DATA=0`.

Belépés után a fő nézet műveleti összefoglalót, nyitott mintamunkalapokat, eseményeket, adatforrás-állapotot és domain-lefedettséget mutat; a gráf és térkép a CIVITAS nézetben érhető el. A „hétvégi energia-áttekintés” gomb az előző teljes hónap generált mérésén fut, ezért a cél → capability-terv → eseménykorreláció → bizonyítékos eredmény útvonal első indítás után kipróbálható. A generált rekordok `DEMO` névvel, `demo://` forrással és `assumption` státusszal vannak címkézve; ezek nem valós települési adatok. Ez helyi pilot/demo profil, nem production-ready biztonsági konfiguráció.

```bash
python3 -m unittest discover -s tests -p 'test_demo_data.py' -v
python3 -m unittest discover -s tests -p 'test_goal_http.py' -v
```

## Fázis 0 — Szerződések és modulhatárok

- `schemas/` — TaskSpec, OperationContract, eseményformátum,
  modul-manifest, tenant séma (JSON Schema).
- `citizen/contracts.py` — szerződés-validáció és modulregiszter
  ütközésvizsgálattal, csak standard könyvtárral.
- `examples/` — Nyírbátor és KKV tenant példa, minta-modul manifest.
- `tests/` — szerződés- és regisztertesztek.

Teszt: `python3 -m unittest discover -s tests -v`

## Fázis 1–7 — A teljes lánc

- `citizen/kernel.py` — ontológia, állapotgépek, akciószerződések,
  SHA-256 hash-láncolt eseménynapló, időutazás, GeoJSON.
- `citizen/data_engineer.py` — CSV/XLSX import, mértékegység-normalizálás,
  karantén hiánylistával, lineage, PII Guard.
- `citizen/analyst.py` — anomália, hiányzó időszak, SLA-rekonciliáció,
  kontrafaktuális szimuláció. Determinisztikus, LLM nélkül.
- `citizen/task_engine.py` — OperationContract regiszter, DAG-tervezés,
  magyar visszakérdezés, staged jóváhagyás módosításnál.
- `citizen/language.py` — magyar elemző tagadással és kivétellel,
  cserélhető LlmProvider szerződés guardraillel.
- `citizen/report.py` — determinisztikus magyar jelentés és reggeli brief.
- `citizen/frontline.py` — éjszakai eseményből feladat és reggeli helyzetkép.
- `citizen/app.py` — végponttól végpontig demó: magyar mondat → TaskSpec →
  elemzés → jelentés.
- `citizen/server.py` — helyi chat felület: `python3 -m citizen.server`,
  majd http://127.0.0.1:8765

Két tenant példa (Nyírbátor és KKV) ugyanazon a magon fut, kódmódosítás
nélkül: `examples/model_nyirbator.json`, `examples/model_kkv.json`.

## Robusztussági audit (2026-12-12)

Független adversarial átvizsgálás után javítva, regressziós tesztekkel
(`tests/test_hardening.py`, összesen 58 teszt):

- A kizárt telephely nem jelenhet meg a jelentésben más néven sem
  (telephely-azonosítás tenant aliasokkal, eredményre tesztelve).
- A jóváhagyó kártya szerveroldalon rögzített, kontextushoz kötött és
  egyszer használható; hamisított vagy újrajátszott jóváhagyás nem fut.
- Import: érvénytelen hónap, NaN/inf és kétértelmű számformátum
  (1.234) karanténba megy; XLSX-ben az üres cellák nem csúsztatják el
  az oszlopokat; windows-1250 CSV is olvasható.
- Kernel: ismeretlen szerepkör nem írhat, a 0 érték valós érték,
  koordináták validáltak, párhuzamos írás nem szakítja szét a
  hash-láncot, másik tenant adatbázisa nem nyitható meg.
- Magyar elemző: "nem X, hanem Y" tagadás, összetett szavak
  (energiaköltség) egy mutatóként, hónaptartomány megmarad.

Továbbra sem éles rendszer: nincs bejelentkezés/valódi jogosultság,
az XLSX-olvasó minimális, a magyar elemző kulcsszavas (eval-készlet
kell), nincs migráció/mentés/valódi térkép/offline PWA.

## Következő réteg — bejelentkezés és tartós adattárolás

- `citizen/auth.py` — PBKDF2 jelszóhash, hash-elt munkamenet-tokenek
  lejárattal, tenant szerepkörök kikényszerítése.
- `citizen/store.py` — importált rekordok tartós tárolása lineage-dzsel;
  meglévő kulcsot soha nem ír felül csendben.

## Valós adatimport és védett API

- `POST /api/login` — bejelentkezés, token visszaadása.
- `POST /api/import` — CSV/XLSX feltöltés base64-ben, vezetői szerepkörrel;
  válasz: tárolt sorok száma, karantén hiánylista, eldobott PII oszlopok.
- `POST /api/ask` — bejelentkezéssel; ha van importált adat, abból válaszol,
  különben a demó adatsorból.
- Első admin: `CITIZEN_ADMIN_USER` és `CITIZEN_ADMIN_PASSWORD`
  környezeti változókkal indítva jön létre. Adatbázis: `CITIZEN_DB`.

## Terepi API, térkép-adat, PDF

- `POST /api/frontline/event` — éjszakai esemény rögzítése bejelentkezéssel,
  feladat automatikusan létrejön, hash-láncolt naplóba kerül.
- `GET /api/frontline/brief` — reggeli helyzetkép nyitott feladatokkal.
- `GET /api/map` — GeoJSON a koordinátával rendelkező telephelyekről;
  koordináta nélküli telephely külön listában, nem kitalált pozícióval.
- `citizen/pdf_import.py` — szöveges PDF kinyerése lineage-hash-sel;
  szkennelt PDF karanténüzenetet kap, OCR később cserélhető rétegként.

## Production keményítés

- Bejelentkezési korlátozás: 5 sikertelen próbálkozás után 15 perc zárolás.
- `GET /health` állapotvégpont üzemeltetési ellenőrzéshez.
- `citizen/backup.py` — SQLite online mentés hash-sel és
  integritás-ellenőrzéssel.

## Integráció, migráció, naplózás

- Teljes HTTP integrációs teszt: health → bejelentkezés → import →
  kérdés → terepi esemény → reggeli brief → térkép-adat.
- `citizen/migrations.py` — verziózott, idempotens séma-migráció;
  újabb adatbázist a kód elutasít, visszalépés nincs.
- Szerver-naplózás metódus és útvonal szinten, kérés-törzs nélkül.

## Vizuális felület

Bejelentkezés, magyar kérdés, térképvászon telephelyekkel, adatimport,
terepi esemény rögzítése és reggeli helyzetkép egy oldalon.
A nyírbátori koordináták bemutató értékek, élesítés előtt pontosítandók.

## ChatGPT Work + Canvas felület

`citizen/work_ui.html` — teljes képernyős kétpaneles munkaterület:
bal oldalt beszélgetés indítókártyákkal, visszakérdező gyorsgombokkal,
jóváhagyó kártyával és drag-and-drop importtal; jobb oldalt térkép
(Carto Dark Matter, offline canvas-fallbackkel), jelentés és audit fül.
Mobilon Chat | Térkép kapcsoló, 100dvh, 16px betűméret.
Backend végpontok változatlanok.

## Apple-stílusú világos felület és logó

Fehér alap, SF rendszerbetűtípus, üveges fejléc, Citizen logó jobb
felül legördülő menüvel (frissítés, helyzetkép, audit, kilépés),
világos térkép-csempék.

## CIVITAS — közös városi, logisztikai és ipari ontológia

A `citizen/ontology.py` és `examples/civitas_ontology.json` definiálja a közös, típusozott, bizonyíték- és időtudatos ontológiát; a `citizen/twin.py` tartós SQLite-gráfot, tenant-szintű scope-ot, forrás-tulajdonlást és hash-láncolt auditot ad. `server.py` API-kon keresztül fogad validált graf-, Point GeoJSON- és IoT-telemetria-batch-eket; a HMAC-kapuzott connector ingress timestampet és egyszer használatos nonce-ot kér. A Térkép nézet az ontológiai gráffal és a forrás-/audit-állapottal bővült. Konkrét külső GIS/IoT/TMS/MES rendszerek nincsenek csatlakoztatva; az adapter-szerződés nem vendor-integráció és nem éles biztonsági tanúsítás.

```bash
cd core
python -m unittest discover -s tests -p 'test_ontology.py' -v
python -m unittest discover -s tests -p 'test_twin*.py' -v
```

Részletek: `docs/civitas-ontology-hu.md`. Szintén prototípus; a szenzitív mezőcímke önmagában nem jogosultsági vagy adatvédelmi kontroll.

## Citizen Core — célból ellenőrizhető munkafolyamat

A `citizen/orchestrator.py` első, determinisztikus Core-útvonala a hétvégi épületienergia-áttekintés: célfelismerés → épületfeloldás a CIVITAS gráfban → energia- és eseménybizonyíték betöltése → robusztus eltérésvizsgálat → időbeli eseménykorreláció → emberi ellenőrzést javasló munkatermék. A capability-k OperationContract alapján terveződnek és jogosultság-ellenőrzésen mennek át; az LLM nem választ függvényt és nem végez üzleti műveletet. A futások, lépések, jóváhagyások és hash-láncolt események tartósan SQLite-ba kerülnek.

Hitelesített API: `POST /api/goals/interpret`, `POST /api/goals`, `GET /api/goals`, `GET /api/goals/{run_id}`, `POST /api/goals/{run_id}/resume` és `POST /api/goals/{run_id}/approve`. A Work UI a felismert célt erre az útvonalra irányítja; más kérések továbbra is a meglévő lekérdező pipeline-ba mennek. Az eseménylánc API-n visszakapott trailje ellenőrzésre szolgál, de nem külső, aláírt vagy változtathatatlan WORM-tároló.

Ez még nem általános autonóm operációs rendszer és nem éles energiafelügyeleti szolgáltatás: jelenleg egyetlen cél/workflow van, a küszöb demonstrációs szabály, a tényleges külső adatforrások és a lefedettség nem garantált, az események közelsége nem bizonyít ok-okozatot, automatikus beavatkozás nincs. A telepítéshez még külön fenyegetésmodell, tenant/actor-scope audit, SQLite-konkurencia- és migrációs terv, valamint valódi GIS/IoT/TMS/MES adapterek és operátori validáció szükséges.

Core-integrációs és HTTP-újraindítási tesztek:

```bash
cd core
python -m unittest discover -s tests -p 'test_orchestrator.py' -v
python -m unittest discover -s tests -p 'test_goal_http.py' -v
```

## Magyar eval-készlet

`examples/eval_hu.jsonl` — 61 eset 11 kategóriában (alap, tagadás,
kivétel, telephely, időszak, szimuláció, irreleváns, hiány, több mutató,
módosítás, jelentés), rögzített eval-dátummal. `citizen/eval_hu.py`
ugyanazzal a mércével pontozza a determinisztikus elemzőt és minden
későbbi LLM-jelöltet; modell csak akkor kerül be, ha kategóriánként
veri a determinisztikus alapot.

## Helyi LLM (Qwen) bekötése

Az adapter (`citizen/llm_adapter.py`) csak loopback OpenAI-kompatibilis
végpontot hív, TaskSpec-javaslatot kér, séma- és guardrail-ellenőrzés
után használható. Modell nélkül a determinisztikus elemző áll.

Indítás llama.cpp szerverrel (Qwen3-4B Q4_K_M, 4K kontextus):

    llama-server -m qwen3-4b-q4_k_m.gguf --port 8080 -c 4096 -t 2

Eval a modellre:

    python3 -m citizen.eval_hu --llm-port 8080 --llm-model qwen3-4b

A modell csak akkor kerül éles használatba, ha kategóriánként veri a
determinisztikus alapot az eval-készleten.

## Gemini API (opcionális, adatvédelmi bástyával)

Csak opt-in módon, környezeti változókkal:

    CITIZEN_LLM_PROVIDER=gemini CITIZEN_GEMINI_API_KEY=... \
      python3 -m citizen.eval_hu --gemini

A gép csak a felhasználó mondatát küldi, tisztítva: e-mail, telefon és
hosszú számsor eltávolítva, telephelynevek átlátszatlan kódokra cserélve
(helyben visszafejtve). Importált adat, fájl, felhasználói identitás nem
megy ki. A javaslat séma- és guardrail-ellenőrzésen megy át.
Éles használathoz fizetős (billing) projekt kell, mert az ingyenes szint
adatai termékfejlesztésre használhatók; önkormányzati éles üzemben a
Vertex AI EU-régiós végpont és DPA a szerződéses út.
