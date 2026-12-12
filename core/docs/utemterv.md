# Citizen fejlesztési ütemterv

*Összeállította: Kisfiu, 2026. december 12. Alap: master specifikáció + ADR-001 (Python mag, Rustra kész szerződésekkel). Lipcsik nem fejlesztő: a sorrend, a kódolás és a tesztelés Kisfiu felelőssége; Lipcsik dönt és emberi tesztelést végez.*

## Működési szabályok minden fázisra

- Egy fázis egy tesztelhető szelet. Következő fázis csak zöld tesztek után.
- Kisfiu a saját gépén fejleszt és tesztel, az eredményt ágban/pull requestben mutatja, Lipcsik jóváhagyásával kerül a fő ágra.
- Minden fázis végén rövid, közérthető összefoglaló: mi készült, mit bizonyít a teszt, mi a következő lépés.
- Emberi tesztpont jelölve: ahol Lipcsik ítélete kell (nyelv, felület, jelentés olvashatósága).
- Erőforrás-fegyelem: minden fut a 8 GB RAM / 2 vCPU keretben.

## Fázis 0 — Szerződések és modulhatárok (az alap alapja)

Miért ez az első: ha a határok rosszak, minden későbbi modul mag-átírást igényel. Ez a fázis dönti el, hogy a rendszer bővíthető-e.

- JSON-sémák: TaskSpec, OperationContract, eseményformátum, modul-manifest, tenant séma.
- Modulhatárok: mag (Kernel, Task Engine, Report Engine, jogosultság), modulok (importerek, elemzések, jelentésszakaszok, terepi funkciók), sablonok (tenant csomagok).
- Repószerkezet és tesztkeret, döntési napló (ADR) helye.
- **Elfogadási teszt:** egy minta-modul manifest alapján betöltődik, ütköző modul elutasításra kerül; a sémák érvényesítik a jó és elutasítják a rossz példákat.
- Emberi tesztpont: nincs, ez mérnöki alap. Lipcsik csak az összefoglalót kapja.

## Fázis 1 — Ontológia és kinetikus Kernel (1. pillér magja)

- Objektumtípusok, kapcsolatok, tulajdonságok deklaratív regisztrálása tenant sémából.
- Állapotgépek és Action szerződések: validáció, szerepkör, előfeltétel.
- SHA-256 hash-láncolt eseménynapló, állapot-visszajátszás időpontra.
- Térbeli mezők (lat/lon, GeoJSON) az objektumokon, térkép nélkül még.
- **Elfogadási teszt:** két különböző tenant séma (önkormányzati és KKV minta) ugyanazon a magon, kódmódosítás nélkül; jogosulatlan akció elutasítva; eseménylánc integritása ellenőrizve; múltbeli állapot visszajátszva.
- Emberi tesztpont: nincs.

## Fázis 2 — Data Engineer (2. pillér)

- CSV és XLSX import, magyar/angol oszlopnév- és mértékegység-normalizálás.
- Karantén: ütköző, duplikált, hiányzó rekordok pontos hiánylistával, csendes javítás nélkül.
- Lineage soronként: fájlnév, sorszám, SHA-256. PII Guard a kapuban.
- **Elfogadási teszt:** szándékosan rendetlen minta-Excel (ezer Ft/Ft keveredés, hiányzó hónap, duplikátum) helyes karanténlistát ad, a jó sorok lineage-dzsel betöltődnek.
- Emberi tesztpont: Lipcsik átnézi, érthető-e a hiánylista magyar szövege.

## Fázis 3 — Business Analyst (3. pillér)

- Kereszt-telephelyi eltérés- és anomáliaelemzés determinisztikus metrikákkal.
- Szerződéses/SLA-rekonciliáció: előírt vs. igazolt teljesítmény.
- Kontrafaktuális szimulátor keret- és ársokkra.
- **Elfogadási teszt:** ismert bemenetre kézzel ellenőrzött számok; minden eredmény forrás-sorokra vezethető vissza.
- Emberi tesztpont: Lipcsik ellenőrzi, üzletileg értelmesek-e a kiemelt eltérések.

## Fázis 4 — Task Engine és TaskSpec (4. pillér)

- OperationContract regiszter, DAG-tervezés függőségfeloldással.
- Clarification Gate: hiányzó időszak, üres eredmény, végrehajthatatlan kérés esetén magyar visszakérdezés.
- RBAC minden lépésnél, ellenőrzőpontok, staged proposal módosításnál.
- **Elfogadási teszt:** összetett kérés helyes lépéssorrendben fut; hiányos kérés visszakérdez, nem számol rosszul; módosítás jóváhagyás nélkül nem rögzül.
- Emberi tesztpont: Lipcsik átnézi a visszakérdezések magyar szövegét.

## Fázis 5 — Magyar nyelvi interfész (5. pillér)

- Determinisztikus elemző: entitás, tagadás („ne X, hanem Y”), kivétel („X kivételével”), időszak.
- LlmProvider szerződés cserélhető implementációkkal, guardrail-ellenőrzéssel.
- Eval-készlet magyar mondatokkal és elvárt TaskSpec-kel.
- **Elfogadási teszt:** eval-készleten mért pontosság, külön a tagadás/kivétel esetekre; LLM-javaslat guardrail által elutasítva, ha kizárást hagy figyelmen kívül.
- Emberi tesztpont: **Lipcsik teszteli** saját megfogalmazású magyar mondatokkal.

## Fázis 6 — Report Engine és chat UI térképpel (6. pillér)

- Determinisztikus magyar jelentésgenerálás bizonyított tényekből, forrás-jelvényekkel.
- Mobilbarát beszélgetőfelület, GeoJSON térképkiemelés, szimulációs csúszka, jóváhagyó kártyák.
- **Elfogadási teszt:** jelentés számai egyeznek az elemző kimenetével; térkép a problémás telephelyeket emeli ki; felület telefonon használható.
- Emberi tesztpont: **Lipcsik teszteli** a felületet és a jelentések olvashatóságát.

## Fázis 7 — Frontline hurok (7. pillér)

- Terepi eseményrögzítés (porta, kulcs, műszak, éjszakai hiba), offline sorba állással.
- Kapcsolódás karbantartási munkalaphoz és vezetői helyzetképhez, reggeli brief.
- **Elfogadási teszt:** éjszakai eseménysor reggelre briefben, nyitott feladatokkal és felelősökkel.
- Emberi tesztpont: Lipcsik teszteli a terepi rögzítés gyorsaságát telefonon.

## Fázis 8 — Két bérlős bizonyítás és pilotcsomag

- Nyírbátor tenant csomag és ipari/logisztikai KKV tenant csomag, ugyanazon a magon.
- Bootcamp-forgatókönyv, árazási modell, megállapodás-minták, bemutató.
- **Elfogadási teszt:** második bérlő nulla kódmódosítással működik, csak tenant.json és adatcsomag cserével.
- Emberi tesztpont: Lipcsik dönt a pilot ajánlatról.

## Amit tudatosan későbbre hagyunk

PDF/Word mély feldolgozás, helyi LLM finomhangolása, Rust-port, szenzorintegráció, natív mobilapp. Ezek cserélhető rétegek, nem alapok; a szerződések miatt később beilleszthetők.
