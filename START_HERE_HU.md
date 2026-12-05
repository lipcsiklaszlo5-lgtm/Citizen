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
