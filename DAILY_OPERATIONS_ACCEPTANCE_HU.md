# Citizen V0.35 – Hétköznapi működési és átvételi mátrix

Ez **nem kész funkcionalitási lista**, hanem a jelenlegi kód és tesztek alapján felállított kockázati munkaterv. A „motor” státusz helyi, szintetikus Python-tesztekkel igazolt részfunkciót jelent; nem jelenti azt, hogy az adott művelet a Work felületen vagy egy valódi nyírbátori intézményben használható. A „hiány” átvételi feltétel, nem megvalósított képesség. A prioritások fejlesztői javaslatok, helyi munkatársakkal ellenőrizendők. Veszélyhelyzetben nem a Citizen helyettesíti a személyes intézkedést vagy a segélyhívót.

## 1. Vagyonvédelem, recepció és vendégforgalom

| Hétköznapi helyzet | Jelenlegi állapot | Átvételi feltétel / banális hiba elkerülése |
|---|---|---|
| Szolgálat átvétele | Motor: `test_security_ops.py` | Két külön személy, pontos helyszín, átadás előtt megváltozott napló blokkolja a régi ajánlatot. |
| Szolgálat átadása nyitott kulcsokkal | Motor: snapshot és handover | A ténylegesen kint lévő kulcsok külön listája látható; nincs automatikus visszavétel. Felületi átvétel hiányzik. |
| Kulcs kiadása és visszaadása | Motor: `test_confirm_issue_return` | Külön birtokos és őr, sikeres visszaigazolás nélkül nincs állapotváltás. |
| Téves személy vagy kétszeres kulcskiadás | Motor: `test_wrong_return`, `test_double_issue` | Egy kulcs egy birtokos, jogosulatlan megerősítés visszautasítva. |
| Félbehagyott kulcskiadás műszakváltáskor | Motor: `test_handover_invalidates_pending_key` | A régi ajánlat megszűnik, de a valóban átadott kulcs státusza megmarad. |
| Elveszett, törött, le nem adott kulcs | Hiány | Külön incidens, nincs hamis visszaadás, ideiglenes hozzáférési eljárás és emberi intézkedés. |
| Őr késik / helyettesítés | Hiány | Megerősített műszak, helyettes jogköre, valós lefedetlenség, nem automatikus fiktív jelenlét. |
| Szolgálati napló és hibajelzés | Motor: `note`, `route` | Forrás és helyszín megőrzése, az illetéktelen olvasó ne kapjon személyes részleteket. |
| Külsős vállalkozó érkezés/távozás | Motor: külön naplóesemény | Nincs párosított látogatói állapot; ugyanaz a személy többszöri látogatása és elmaradt távozás külön kezelendő. |
| Szállító, csomag, ideiglenes behajtás | Hiány | Célhely, jogosultság, idő, kézi kivétel, távozás; minimális személyes adat. |
| Kemping be- és kijelentkezés | Hiány | Egyetlen rögzítés, foglalásazonosító, vendég/egység/tartózkodás, hosszabbítás és törlés; jogszerű hivatalos nyilvántartásokkal egyeztetendő. |
| Talált tárgy / eltűnt tárgy | Hiány | Átvétel, tárolási hely, átadás, jogosultság, megőrzési idő. |
| Rendkívüli esemény, baleset, tűz | Hiány: nincs életvédelmi diszpécser | Elsődlegesen emberi vészhelyzeti protokoll; rendszerhiba esetén is működőképes. |

## 2. Városrendészet, diszpécser, közterület

| Helyzet | Állapot | Átvételi feltétel |
|---|---|---|
| Illegális hulladék bejelentése | Motor: `test_security_ops`, `test_dispatch` | Rendészeti ellenőrzés előzze meg a szükséges elszállítást; nincs automatikus bírság. |
| Egy hibáról több bejelentés | Motor: `test_verified_duplicate`, `test_no_unverified_merge` | Csak bizonyított egyezésnél összekapcsolás, eredeti források megmaradnak. |
| Azonos helyszín, két külön hiba | Motor: `test_distinct_episode`, `test_different_asset` | Ne olvassza össze a külön eseményeket. |
| Bizonytalan szabad szöveg | Motor: `test_free_text_only_proposal` | Kézi ellenőrzés; az LLM ne kezdeményezzen önálló hatósági intézkedést. |
| Közvilágítás, úthiba, vízszivárgás, játszótér | Részben: általános routing-motor | Helyi kategóriák, illetékesség és sürgősség helyszíni validációja hiányzik. |
| Lejárt határidő | Motor: `test_overdue_once`, V0.35 `test_due_boundary` | Határidő pillanata nem túllépés; ne küldjön ugyanarra végtelen jelzést. |
| Helyszín tévesen más intézményhez tartozik | Motor: `test_shared_site_allowlist` | Csak megosztott helyszín és jogosultság alapján továbbítható. |
| Kiosztott feladat nincs elvégezve | Motor: elfogadás és független lezárás | Ne legyen automatikusan kész; visszaadás, áthelyezés, hosszabbítás UI hiányzik. |
| Újranyitás hibás lezárás után | Hiány | Új revízió, régi lezárás megmarad, ok és bizonyíték. |
| Lakossági visszajelzés | Hiány | Ne szivárogjon ki személyes adat; státusz csak jogosult bejelentőnek. |

## 3. Létesítmény, üzemeltetés és közös kapacitás

| Helyzet | Állapot | Átvételi feltétel |
|---|---|---|
| Mérőóra rendes leolvasása | Motor: `test_facility.py` | Egység, időszak, mérőazonosító, dokumentumforrás. |
| Elmaradt leolvasás | Motor: `test_gap` | Ne becsülje a hiányt nullának. |
| Mérőcsere / számláló visszaesése | Motor: `test_reset` | Ne számoljon negatív fogyasztást; ellenőrzés kell. |
| Fogyasztási kiugrás | Motor: `test_spike` | Kevés előzmény mellett nincs bizonyított anomália. |
| Díjváltozás, többtarifás számla | Hiány | Érvényességi idő, díjtétel, nettó/bruttó és számlázási időszak. |
| Időszakos kötelező felülvizsgálat | Motor: `test_obligation` | Esedékesség és bizonyíték; nem megfelelőségi tanúsítás. |
| Ugyanaz a szerelő két helyszínre kell | V0.35: `test_competing_priority_no_mutation` | Egy erőforrás egy kiosztás; külön műszak és utazási idő még nincs. |
| Már foglalt karbantartó | V0.35: `test_occupied_and_dependency` | Nem kínálhatja újra; az aktuális feladat lezárásáig foglalt. |
| Nincs megfelelő szakképzettség | V0.35: `test_no_compatible` | Ne jelöljön inkompatibilis dolgozót vagy erőforrást. |
| Sürgős és normál ügy verseng | V0.35: `test_competing_priority_no_mutation` | Meglévő prioritás, határidő, beérkezés sorrendje; ember ellenőrzi a sürgősséget. |
| Szerszám, alkatrész vagy jármű hiánya | Hiány | Raktárkészlet, foglalás, fizikai rendelkezésre állás; nincs kitalált készlet. |
| Tervszerű karbantartás vs. sürgős hiba | Részben: `urban`, `optimization` | Üzemszüneti ablak, munkavédelmi korlátozás, több erőforrás együttes igénye hiányzik. |
| Fürdő és kemping közös költsége | Hiány | Elfogadott felosztási kulcs, közös számla és allokáció egyeztetése; nincs dupla költség. |
| Fürdő saját nyitott ügyei | V0.35: `test_site_jobs_real_and_hidden` | Csak a jogosultan látható, azonos létesítményhez rendelt, nem lezárt ügyek. |
| Eltérő nyitvatartás, szezon, ünnepnap | Hiány | Naptár, műszak, látogatói terhelés és üzemszünet külön modell. |

## 4. Gazdasági és dokumentumkezelési feladatok

| Helyzet | Állapot | Átvételi feltétel |
|---|---|---|
| Havi költségek és bevételek | Motor: `test_analyst`, `test_site_intelligence` | Időszak, mértékegység, létesítmény, forrás, egyenleg nem számviteli eredmény. |
| Hibás időszak / pénznem | Motor: `test_mixed_metrics`, `test_site_intelligence` | Ne kerüljön másik hónaphoz vagy forintra váltás nélkül a számításba. |
| Hiányzó és ellentmondó adat | Motor: `test_site_intelligence`, `test_corrections` | Hiány nem nulla, konfliktus nem átlagolható önkényesen. |
| Hibás dokumentum javítása | Motor: `test_replace_and_history` | Eredeti megőrzése, külön jóváhagyó; létesítményszintű korrekció még hiányzik. |
| Kép, PDF, Excel, Word csatolása | Motor: `test_ocr_input`, `test_mixed_metrics` | OCR mindig felülvizsgálandó, képlet nem aktív forrás; nem támogatott/sérült fájl látható. |
| Üres, túl nagy vagy túl sok csatolmány | V0.35: UI jelzés és korábbi szerverkorlát | Ne vesszen el csendben a kiválasztott fájl; teljes böngészős teszt még szükséges. |
| Elszámolási időszak választása | V0.35: UI | Egyetlen explicit YYYY-MM esetén előtöltés; egyébként választás kötelező, eltérő dokumentumok külön hónapja ellenőrzendő. |
| Vagyonvédelmi teljesítés és órák | Motor: `test_contract_ops` | Lefedetlen, átfedő, párhuzamos vagy meg nem erősített idő kezelése. |
| Ugyanaz a számla kétszer | Motor: `test_duplicate_invoice` | Ismételt import nem új pénzügyi teljesítés. |
| Kerekítés | Motor: `test_rounding` | Konfigurált, egységes, ellenőrizhető szabály. |
| Számla módosítása, sztornó, jóváírás | Hiány | Dokumentumkapcsolat és lezárt időszak korrekciója, nem felülírás. |
| Áfa, költséghely, pénztárzárás | Hiány | Nem könyvelési rendszer; hivatalos rendszerrel egyeztetett adatok. |
| Szállítói határidő, követelés | Részben: elemzési motor | Esedékes tételek egyedi nyilvántartása és fizetési állapot integrációja szükséges. |
| Költségcsökkentési terv | Motor: `test_strategic`, `test_economic` | Szerződéses minimumok, feltételezések, stresszhelyzet, jóváhagyás; valós megtakarítás nem igazolt. |

## 5. Work és Dot – hétköznapi használhatóság és megbízhatóság

| Helyzet | Állapot | Átvételi feltétel |
|---|---|---|
| Megbízás beküldése / újrapróbálása | V0.35: `test_retry_across_clock_and_same_result` | Ugyanaz a kérésazonosító és tartalom nem hoz létre új feladatot; változtatás ütközés. |
| Böngésző bezárása | Motor: `test_responsibility` | Összetett szerveroldali munkafolyamat folytatódik, amíg a program fut. |
| Áramszünet / újraindítás | Motor: `test_server_without_browser_and_restart` | Mentett munkalépések helyreállnak; valós áramkimaradás és adathordozó-hiba tesztje hiányzik. |
| Adat megváltozik a munka alatt | Motor: `test_new_event_during_work`, `test_stale_strategic` | Elavult terv nem hagyható jóvá. |
| Jogosultság megszűnik | V0.35: `test_revoked_scope_history_and_dot` | Városi jelentés és időzített figyelő letiltva, többi jogosult előzmény elérhető. |
| Megbízás ismétlődése | Motor: `test_watch_clock_backwards`, `test_no_feedback_loop_and_coalesce` | Nincs visszamenőleges feladatvihar, nincs saját jelentésből újabb ciklus. |
| Feladat leállítása | Részben: figyelő megáll | Már sorban lévő vagy aktív munka külön törlési/megszakítási protokollja hiányzik. |
| Ismeretlen kérés / félreérthető név | Részben: szabályalapú tisztázás | Általános magyar nyelvi megértés és helyi LLM-benchmark hiányzik. |
| Mobiltelefon, nagy betű, billentyűzet | Hiány: teljes felületi átvétel | Valós böngészővel ellenőrizni; JavaScript-szintaxis nem elég. |
| Valódi belépés / szerepkör / őri felület | Hiány | Demo szereplőválasztó nem hitelesítés; személyhez és helyszínhez kötött jogosultság. |
| Hálózat nélkül helyszíni adatbevitel | Hiány | Helyi központ offline működik, de kliensoldali offline sor és szinkron nincs. |
| Mentés, visszaállítás, lemezbetelés | Hiány: éles üzem | Automatikus mentés, visszaállítási gyakorlat, ellenőrzött tárhely, figyelmeztetés, napló. |
| Téli/nyári időszámítás, éjfél, ünnepnap | Hiány: naptármodell | Logikai percalap nem elég; Europe/Budapest és időzóna-szabályok, munkanaptár. |
| Adatmegőrzés / hozzáférés naplózása | Részben: hash-lánc és források | Jogalap, törlési/megőrzési szabályok és külső biztonsági validáció szükséges. |

## Következő átvételi sorrend (javaslat)

P0: valódi hitelesítés és szerepkörök; napi szolgálati/recepciós Work felület; kint lévő kulcsok, helyettesítés, vissza nem adott kulcsok; megszakítás és hibás lezárás visszavonása; helyi adatmentés és helyreállítás; fájlok és elszámolási időszak ellenőrzése. 

P1: vendég és vállalkozó életciklus, közös műszak- és erőforrásnaptár, feladat áthelyezése, létesítményadat-korrekció, valós helyi nyelvi modell és magyar tesztek, kezelhető eredmények és jóváhagyások egyetlen felületen.

P2: költségallokáció hiteles kulcsokkal, szezonális műszaki és gazdasági optimalizálás, hivatalos rendszerek opcionális integrációja, városi pilot alapján mérhető eredmény.

Nem cél a teljes ERP, könyvelés, segélyhívás, hatósági döntéshozatal vagy vendégnyilvántartó kötelező rendszer kiváltása. Citizen ezek fölötti munkavégzési és koordinációs réteg.

## V0.36 frissítés

- Bejelentkezés és munkamenet: hitelesített helyi Work prototípus, 18 célzott teszt. A demonstrációs identitásválasztó csak a külön, hitelesítés nélküli demóban marad. A szerepkör- és intézményhamisítás elutasítva; a fiók letiltása szünetelteti a Work/Dot munkavégzést. Újraengedélyezés folytathatja a régi megbízásokat; ez nem végleges visszavonás.
- P0 nyitott: egyedi személyazonosság több intézményi tagsággal, helyszínszintű szerepkörök, őri/recepciós hitelesített felület, biztonságos adatmentés és helyreállítás, feladatmegszakítás és átadás. A városszintű összesítés a hitelesített prototípusban addig blokkolt, amíg az intézményközi személyazonosság explicit módon nem igazolt.
- A helyi HTTP prototípus nem éles hálózati bevezetés. A teljes böngészős interakciós teszt és a biztonsági felülvizsgálat továbbra is hiányzik.

## V0.37 kiegészítés

- Több intézményi munkatér, eltérő szerepkör, lejáró másodlagos jogosultság és visszavonás: helyi hitelesített Work prototípus, 20 célzott teszt. Nem jelent igazolt fizikai helyettesítést vagy őrzési lefedettséget. A lejárat a Work/Dot feladatokat szünetelteti; korábban elkészült külső export nem vonható vissza.
- Városi kapacitásjelentés: hitelesített módban kizárólag ugyanazon fiók valamennyi szükséges vezetői jogosultságával. Egyetlen szükséges jogosultság visszavonása után a korábbi jelentés sem kérhető le.
- Továbbra is nyitott: valós személyek felvétele az operációs törzsbe, intézményen belüli helyettesítés, őrök helyszíni jogosultságai, lejárt hozzáférés újraadása, felelősségátadás, időzóna-barát adminisztráció, teljes böngészős és termelési biztonsági teszt. Következő P0: napi vagyonvédelmi és recepciós életciklus, elveszett/vissza nem adott kulcs, külsősök távozása és műszakátadás.

## V0.38 kiegészítés – portaszolgálat

Az eredeti mátrix történeti állapotjelentés. Az alábbi tételek állapota változott:

| Helyzet | Új állapot / még hiányzó feltétel |
|---|---|
| Külsős érkezés, távozás | Tesztelt párosított Python-motor, azonosító és határidő; valódi őri rögzítőfelület hiányzik. |
| Elfelejtett kijelentkezés | Work és időzített Dot jelentés; nem igazol fizikai jelenlétet, nem zárja le automatikusan. |
| Le nem adott kulcs | Kiadási revízióhoz kötött határidő, jelentés. |
| Elveszettként jelentett kulcs | Kiadási tiltás, függő kiadás érvénytelenítése, külön ellenőrzői lezárás; csere és zárcsere eljárás nincs. |
| Késő műszakváltás | Revízióhoz kötött határidő; nincs jelenlétigazolás, tényleges helyettesítés még nincs. |
| Éjfél | UTC perces életciklus-teszt; helyi naptári műszaktervezés és DST feloldás még hiányzik. |
| Work és Dot | Hitelesített HTTP-jelentés, időzített ellenőrzés, letiltott fiók nem fér hozzá. Kézi Python-rögzítés maradt, teljes böngészős teszt hiányzik. |

27 új célzott teszt, 849 regressziós teszt két sikeres csoportban. 30 szintetikus ciklus; nem éles helyszíni átvétel.

## V0.39 – Frontline Work Experience

| Helyzet | Új állapot / nyitott kérdés |
|---|---|
| Őr, átvevő, koordinátor, ellenőrző bejelentkezése | Szintetikus fiókok, hitelesített HTTP; a szerepkör és a helyszín szerveroldali ellenőrzése. |
| Látogató érkezése, távozása | Gyors rögzítőlap, egyedi látogatás-azonosító, UTC határidő. Azonos kérés újrapróbálható. |
| Kulcskiadás, visszavétel | Két külön hitelesített fiók; 30 perces függő kezdeményezés; új, ütköző függő kezdeményezés elutasítva. |
| Műszakátadás | Két fiók, pillanatkép-ellenőrzés; az átadás után a régi őr nem rögzíthet új szolgálati eseményt. |
| Késedelmes kulcs, hiány, helyettesítési határidő | Külön jogosultságú rögzítés; nem fizikai jelenlét vagy tényleges zárcsere igazolása. |
| Hálózati válasz elvesztése | Szerveroldali tartós, hashhez kötött visszaigazolás; azonos kérésazonosítóval nincs új bejegyzés. A nyitva maradt űrlap megőrzi a kérést; böngésző-újratöltés és kijelentkezés után nem állítja vissza automatikusan. |
| Adatbázis-írás megszakadása | Művelet és visszaigazolás közös tranzakcióban; szimulált visszaigazolás-írási hiba után egyik sem maradt meg. |
| Óraátállítás | Explicit UTC/eltolás, két azonos falióra-időpont különböző eltolással 60 perc eltérést ad. Nem teljes helyi műszaknaptár. |
| Több látogató/kulcs egyszerre, tartózkodás hosszabbítása, téves rögzítés korrekciója, látogató önkiszolgáló beléptetése | Továbbra is nyitott; V0.39 egyesével rögzít, nem szabad szöveges műveletvégrehajtás. |

868 automatizált teszt két sikeres csoportban, 19 új teszt, 9 külön JS időpont-ellenőrzés. A 30 ciklusos benchmarkban 240 eredeti és 240 ismételt kérés, nulla duplikált visszaigazolás. A valódi böngészős kattintásos teszt a helyi cím adminisztrátori blokkolása miatt nem futott le; az UI nem tekinthető felhasználói átvételen átmentnek.

### V0.40 – Portai PIN-es kulcsátadás

| Helyzet | Állapot / korlát |
|---|---|
| Kiadás: őr kiválasztja a kulcsot és átvevőt, átvevő beüti saját PIN-jét | Motor és tényleges hitelesített HTTP teszt sikeres; felület JS szintaxis ellenőrizve. |
| Visszavétel: kulcs kiválasztása, birtokos saját PIN-je | A birtokos szerveroldalon azonosított, nincs másik bejelentkezés. |
| Hibás PIN, letiltott jogosultság, elavult kulcsverzió | Blokkolás; öt hibás PIN után ötperces intézményi korlátozás, újraindítás után is. |
| Megszakadt válasz, ismételt kérés | Ugyanaz a visszaigazolás; nincs új állapotváltozás; a PIN nincs a megőrzött újrapróbálkozási kérésben. |
| Elfelejtett PIN | Helyi adminisztrátori új PIN, illetve korábbi külön fiókos út; valódi személyazonosság ellenőrzésének helyi eljárása szükséges. |
| Ellopott adatbázis, megfigyelt vagy megosztott PIN, összejátszás | Nem megoldott pusztán négy számjeggyel; éles használat előtt fizikai/OS-védelem és biztonsági validáció szükséges. |
| Több kulcs egyidejű átadása, kulcsonkénti jogosultság, helyettesítő visszavétel | Továbbra is nyitott. |

### V0.41 – Többkulcsos PIN és egyedi hozzáférés

| Helyzet | Ellenőrzés |
|---|---|
| Egy munkatárs több kulcsot vesz fel / ad le | Új motorteszt és szintetikus benchmark sikeres. |
| Egyetlen hibás, elavult vagy nem engedélyezett kulcs | A teljes művelet elutasítva; a második kulcsnál szimulált írási hiba is teljes visszagörgetést okoz. |
| Különböző kulcsbirtokosok együttes visszaadása | Elutasítva. Külön művelet szükséges. |
| Kulcsonkénti, lejáró és visszavont jogosultság | Opt-in helyszíni szabály, utána alapértelmezett tiltás; tesztelt mindkét kiadási út. Lejárt kulcsengedély mellett a jogosult, aktív birtokos visszaadhatja a kulcsot. |
| Többkulcsos felület | JavaScript szintaktikai ellenőrzés sikerült; teljes HTTP/böngészős elfogadási teszt és teljes regresszió még nincs lezárva. |
| Másik munkatárs kivételes visszaadása, elveszett PIN, letiltott birtokos | Külön eljárás még szükséges; nem kerülhető meg automatikusan a személyes hitelesítés. |

### V0.42 – Strand és kemping, recepció és pénztár

| Helyzet | Állapot / korlát |
|---|---|
| Nyitópénz, pénztárnyitás, tényleges zárópénz | Motor és hitelesített HTTP teszt sikeres; egy nyitott pénztár létesítményenként. |
| Készpénz/kártya eltérő zárása, hiány és többlet | Külön eltérések, nem kompenzálják egymást; független ellenőrzés megőrzi a számlált értéket. |
| Strandjegy, csoportos mennyiség, külön belépés/kilépés | Tesztelt; az eladás nem bizonyít belépést, a rögzített bent létszám nem fizikai igazolás. |
| Elhasznált vagy lejárt jegy ismételt belépése | Blokkolás; fel nem használt jegy teljes visszatérítése külön jóváhagyással, külső bizonylattal. |
| Külső fizetés sikeres, Citizen-válasz elveszett | Azonos Citizen-kérés visszajátszható; a valódi fizetést nem szabad automatikusan megismételni. Külső bizonylat alapján egyeztetni. |
| Kempingfoglalás ütközése, egymást követő foglalások | Tesztelt, dátumtartományok félig nyíltak; lejárt, de ki nem jelentkeztetett vendég foglaltsága külön blokkolhatja a következő érkezést. |
| Késve érkező vendég, hosszabbítás | Tesztelt a foglaláson belül és szabad kapacitással. |
| Részfizetés, elutazó tartozással | Tesztelt; fizikai távozás rögzíthető, fennmaradó egyenleg külön. Jövőbeli foglalási összeg nem azonos lejárt követeléssel. |
| Lemondás előleggel, korábbi távozás díjkorrekciója, többféle kedvezmény | Fejlesztendő; fizetett foglalás nem mondható le automatikusan, rövidebb tartózkodás nem írja át a díjat. |
| Pénztári váltás, több kassza, váltópénz kivétele, kerekítés, vegyes fizetés | Fejlesztendő; jelenleg egy kassza helyszínenként, egész forintos nettó rögzített összegek. |
| Személyes adatok, szálláshelyi bejelentés, nyugta/számla, bankkártya-terminál, beléptetőkapu | Nincs integrálva; csak szintetikus foglalási és külső bizonylatazonosítók, nem hivatalos nyilvántartás. |
| Pénztáros, recepciós, helyettes, külön létesítményhez rendelt hozzáférés | Külön szerepkörök még szükségesek; prototípusban turisztikai koordinátor és független ellenőrző. |
| Work és időzített Dot pénztár- és recepciójelentés | Tesztelt, ugyanazon eseménylánc, nincs automatikus pénzmozgás. |

### V0.43 – Több kassza, vegyes fizetés és napi áttekintés

| Helyzet | Állapot / korlát |
|---|---|
| Két pénztáros külön kasszán | Motor és hitelesített HTTP teszt sikeres; két konfigurált kassza létesítményenként, pénztárosonként egy nyitott műszak helyszínenként. |
| Készpénz + bankkártya | Atomi nyilvántartási művelet; külön, egyedi külső bizonylatazonosítók, összegellenőrzés, azonos kassza. Külső fizetés nem része a tranzakciónak. |
| Vegyes fizetés teljes visszatérítése | Csak fel nem használt strandjegyhez, független jóváhagyással, eredeti fizetési megoszlással. |
| Egy kassza hiánya és másik többlete | A nettó eltérés mellett külön hiány/többlet és eltérő műszakok száma. |
| Éjfélkor átnyúló műszak | Napi pénzmozgás a rögzítés naptári napjához tartozik, a műszakzárás külön. Budapest időzóna. |
| Új hitelesített munkatárs | A merev demóazonosító-lista már nem akadályozza; intézményi szerepkör-ellenőrzés megmarad. |
| Work és Dot napi jelentés | Tesztelt; az eladott jegy, rögzített belépés és tényleges pénzmozgás külön adat. Nem számviteli bevétel vagy hitelesített fizikai létszám. |
| Előleg visszatérítése, fizetett foglalás lemondása, kasszák közti pénzátadás, kedvezmény és bérlet | Még fejlesztendő. |

### V0.44 – Iránykorrekció: operációs intelligencia, párhuzamos könyvelés nélkül

| Helyzet | Állapot / korlát |
|---|---|
| Kézi pénztári nyilvántartás, duplikált adatbevitel | Alapértelmezett HTTP termékben parkoltatva: felület, végpontok, korábbi Work/Dot jelentés és ütemezés. A szintetikus kód és korábbi rekordok megmaradnak. |
| Meglévő kassza, SZÉP-kártya, kedvezmények, mágneses óra | Élő adatkapcsolat hiányában nem fejlesztjük a kézi adminisztrációt; nincs tényleges integráció. |
| Több létesítmény költségvetési stressztesztje | Tesztelt; azonos százalékos keretvágás és korlátozás nélküli elméleti átcsoportosítás összevetése. |
| Hiányzó, ellentmondó vagy jövőben rögzített költségadat | Nincs városi összeg vagy forgatókönyv; lefedettség és konkrét adathiány. |
| Teljes intézményi jogosultság megszűnik | Work/Dot blokkolva, korábbi jelentés nem látható a felületen. |
| Közös költségek átfedése, kötött keret, szolgáltatási minimum, szerződéses kötelezettség | Nem igazolt; a szimuláció nem engedélyezett átcsoportosítás és nem bizonyít megtakarítást vagy szolgáltatásbiztonságot. |

## V0.45 – Egységes vezetői intelligencia

- PASS (motorteszt és HTTP): több létesítményt tartalmazó intézményi CSV forráshű feldolgozása, ismételt import, intézményi hatókör, részleges írás elkerülése.
- PASS (motorteszt és HTTP): városvezetői döntési jelentés, hiányzó adatoknál pontosítás, új adatokra intézményközi Dot újrafuttatás, időzített figyelés létrehozása.
- PASS (motorteszt): jogosultság visszavonása után a jelentés és a figyelés blokkolása, irreleváns hónap figyelmen kívül hagyása, LLM-javaslat nem hajtódik végre.
- HIÁNYZIK: önálló sémafelismerés és új formátumok több létesítményre, élő adatkapcsolatok, valós LLM-nyelvértés, általános munkatervezés, jogi megfelelőség és éles biztonsági validáció.
