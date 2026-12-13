# Citizen V0.46 – első privát Codespaces-demó

Kizárólag mesterséges adatok, nem éles környezet. A V0.45 forráskódja megmarad, a kiválasztott pajzsos logó és a világos frontend beépítve. Az új kód nem igazolja a jogszabályi megfelelést. A modell még nincs telepítve.

1. `python3 -m venv .venv`
2. `.venv/bin/python -m pip install --only-binary=:all: --no-cache-dir numpy`
3. `.venv/bin/python codespaces_demo.py init` (saját, legalább 12 karakteres demójelszó; nem jelenik meg gépelés közben).
4. `.venv/bin/python codespaces_demo.py serve`
5. VS Code Ports: 8765, Private, Open in Browser. Felhasználó: `polgarmester`.
6. Work: `Készíts városvezetői döntési jelentést 2026-11`. Kilenc mesterséges létesítmény.
7. Work: `Szimuláld a városi létesítmények költségvetési változását 2026-11`.

A `.demo/` könyvtárban vannak az adatbázis és az előkészített CSV-források. Az importhoz külön koordinátori fiók szükséges. A dokumentumfeldolgozók külön függőségeinek telepítése és ellenőrzése következő lépés. Az eredeti `artifact_tool` Excel-olvasó hordozhatósága nem igazolt. Az LLM egyelőre OFF; a privát porttovábbítás valós Codespaces-tesztje és a böngészős kattintásos teszt a felhasználó környezetében szükséges.

A backend továbbra is 127.0.0.1-re köt. Az explicit, Codespaces által képzett HTTPS origin és a szerver helyi/megadott Host értéke engedélyezett, a többi Origin elutasítva. Secure, HttpOnly, SameSite=Strict cookie. A port maradjon Private. Ez nem éles hálózati biztonsági audit. Ne tölts fel valódi önkormányzati adatokat. Ctrl+C leállítja a szervert, a Dot is leáll.

## CIVITAS digitálisiker-prototípus (core)

A központi fejlesztői prototípus külön szerver a `core/` könyvtárból. SQLite-ban tárol tenant-szintű, bizonyítékkal ellátott ontológiai gráfot; a térképnézethez forrás- és auditállapot, valamint interaktív kapcsolati gráf tartozik. A felületen jelentkezz be a saját, korábban beállított admin jelszavaddal; ne használd az alábbi mintát valódi rendszerben.

```bash
cd core
mkdir -p ../.demo
export CITIZEN_DB="$PWD/../.demo/civitas.db"
export CITIZEN_ADMIN_USER=polgarmester
export CITIZEN_ADMIN_PASSWORD='SAJAT-LEGALABB-16-KARAKTERES-DEMO-JELSZO'
python -m citizen.server
```

Nyisd meg `http://127.0.0.1:8765` címen. Tesztadatokkal a `GET /api/twin/graph` és `/api/map` bejelentkezést kér. Külső adapterekhez a `CITIZEN_CONNECTOR_SECRETS` környezeti változóban lehet külön, legalább 32 karakteres HMAC-kulcsokat beállítani; részletek: `core/docs/civitas-ontology-hu.md`.

**Fontos:** ez még nem éles és nem „Palantir-szintű” kész platform. Az induló városi helyadat tenant-demó konfigurációból származik, alacsony bizalmi státusszal. A GIS-bemenet jelenleg Point GeoJSON, az IoT pedig szerződéses mintavételi batch; tényleges városi, TMS- vagy MES-rendszer nincs csatlakoztatva. Éles adat előtt kell a valós forráskapcsolat, TLS/reverse proxy, adatgazdai jóváhagyás, mezőszintű adatvédelmi szabályok és független biztonsági audit. A térképcsempe-szolgáltató felé térbeli csempekérések mennek.
