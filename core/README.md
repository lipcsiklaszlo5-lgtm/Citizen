# Citizen Core

Szuverén, lokálisan futó operatív döntési kernel. Python mag,
nyelvfüggetlen JSON-szerződésekkel, hogy a mag később Rustba
portolható legyen a szerződések mögött.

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
