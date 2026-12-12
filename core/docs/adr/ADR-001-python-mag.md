# ADR-001: Python mag, Rustra kész szerződésekkel

*Döntés: 2026. december 12., Lipcsik jóváhagyásával.*

## Kontextus

A Citizen master specifikációja szuverén, lokálisan futó, bérlőfüggetlen operatív döntési kernelt ír le 7 pillérrel. A fejlesztés pillérenként, lépésenként történik: Kisfiu kódol és tesztel, Lipcsik dönt és emberi tesztelést végez (LLM, frontend). A rendelkezésre álló hardver korlátozott: Codespace 8 GB RAM, 2 vCPU. A rendszernek később megbízói kérésekkel és új modulokkal bővíthetőnek kell lennie mag-átírás nélkül, az LLM cserélhető réteg.

## Döntés

- **Python mag** készül, moduláris monolitként, SQLite adatbázissal, könnyű stackkel.
- **Nyelvfüggetlen szerződések** rögzítik a határokat JSON-sémával: TaskSpec, OperationContract, eseményformátum, modul-manifest, tenant séma.
- Szigorú típusozás és modulhatárok, hogy a mag később Rustba portolható legyen a szerződések mögött, modulok és sablonok érintése nélkül.
- **LLM cserélhető szolgáltatás** a nyelvi interfész mögött (LlmProvider szerződés): determinisztikus elemző alapból, helyi kis modell vagy OpenAI-kompatibilis API kapcsolhatóan, guardrail és eval-készlet minden esetben.
- Erőforrás-fegyelem: a rendszer CPU-n, néhány száz MB RAM-mal fut; nem méretezzük túl a hardvert.

## Indok

A Rust jobb végtermék-alap lenne (egyetlen bináris, típusbiztonság), de 2 vCPU-n a fordítási ciklusok minden fejlesztési lépést lassítanak. Pythonban azonnali futtatás, gyors tesztek, kész adatfeldolgozó eszközök, és a meglévő Citizen Kernel logikája átmenthető. A szerződéses határok miatt a Python-választás nem zsákutca.

## Következmények

- A telepítés Python-környezetet igényel, amíg Rust-port nem készül; ezt csomagolással kell egyszerűsíteni.
- A modulhatárokat és szerződéseket fegyelmezetten tartani kell, különben a portolhatóság elvész.
- Új megbízói kérés kezelése: konfiguráció, sablon, új modul, vagy ritkán magbővítés – ebben a sorrendben vizsgálva.
