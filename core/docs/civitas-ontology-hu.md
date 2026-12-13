# CIVITAS — bizonyítékvezérelt operatív ontológia

A Citizen digitális iker közös szemantikai rétegének első implementációja. A **CIVITAS** itt termék-/munkanév, nem szabvány és nem Palantir-kompatibilitási állítás. Célja, hogy a város, a logisztikai terület és az ipari park ugyanazokat a hely-, eszköz-, esemény-, mérés- és munkafolyamat-fogalmakat használja, miközben a domain-specifikus fogalmak külön bővíthetők.

## A modell sajátossága: idő + bizonyíték + működési kapcsolat

- **Közös mag és bővíthető domain-csomagok:** `core` (Thing, Place, Organization, Asset, Event, Observation, WorkOrder), valamint `city`, `logistics` és `industrial`. Az öröklés újrahasznosítja a mezőket és az eszközállapotokat.
- **Típusozott, irányított ontológiai kapcsolatok:** minden kapcsolat megadja a megengedett forrás- és céltípusokat, és opcionálisan a forrás/cél oldali minimumot vagy maximumot. A grafvalidátor kiszűri a lógó éleket, ismétléseket és hibás típuskombinációkat.
- **Két időtengely:** az objektum `provenance.observed_at` értéke azt rögzíti, mikor ismerte meg az adatot a rendszer; a `valid_time.from/to` azt, hogy a tény a valóságban mikor érvényes. A dátum/idő zónája kötelező. Ez lehetővé teszi a későn beérkező adat és az érvényességi idő elkülönítését.
- **Bizonyítéki státusz:** minden objektumon kötelező a forráshivatkozás, a 0–1 közötti megbízhatósági érték és az explicit `unverified / observed / derived / assumption / human_verified` státusz. A `human_verified` csak állítás-metaadat; nem bizonyít automatikusan semmit.
- **Mértékegység és kontrollált értékek:** a típusdefiníció opcionális egységet és enumerációt rögzít. A numerikus típus a végtelen/NaN értékeket elutasítja, a logikai értéket nem fogadja el számként.
- **Adatminimalizáló metaadat:** a mező `sensitive: true` jelölést kaphat (például szállítmányhivatkozás). Ez figyelmeztető ontológiai címke, **nem** hozzáférés-vezérlés vagy titkosítás.

## Kipróbálás

```python
import json
from pathlib import Path
from citizen.ontology import validate_graph, validate_ontology

spec = json.loads(Path("core/examples/civitas_ontology.json").read_text(encoding="utf-8"))
validate_ontology(spec)  # telepíthető ontológia-kontraktus
result = validate_graph(spec, {"objects": [...], "relationships": [...]})
```

A gráf objektum formája:

```json
{
  "id": "city.pump-01",
  "type": "Facility",
  "state": "operational",
  "props": {"name": "Szivattyútelep", "facility_kind": "water"},
  "provenance": {
    "source_ref": "asset-register://demo/12",
    "observed_at": "2026-12-13T08:15:00Z",
    "valid_time": {"from": "2026-12-01T00:00:00Z", "to": null},
    "confidence": 0.98,
    "verification": "observed"
  }
}
```

## Tartós gráf, forráskapuk és felület

A `citizen/twin.py` SQLite-ban, tenant-szintű kulcsokkal tárolja a CIVITAS objektumokat, irányított éleket, forrástörzset és audit-eseményeket. A batch validálás és upsert tranzakcióban történik; objektumtípus nem cserélhető csendben, egy másik forrás tulajdonában lévő objektumot nem írhat felül egy új connector. A napló tenantonként SHA-256 hash-láncot használ, és a `/api/twin/graph` válaszban ellenőrizhető a lánc aktuális épsége. Ez manipulációt jelző hash-lánc, nem külső, letagadhatatlan bizalmi horgony.

A már meglévő bejelentkezés és szerepkörök elé írható olvasási, írási és audit-kapuk kerültek. A gráf végpont besorolás szerint szűr, a séma `sensitive` mezőit a nem vezetői szerepkörök elől elhagyja, és a térképi végpont sem ad vissza rejtett objektumot. A `sensitive` címke nem helyettesít mezőszintű engedélyezést, titkosítást, tenant-tagged identity provider-t, incidenskezelést vagy adatvédelmi hatásvizsgálatot. A jelenlegi HTTP szerver alapértelmezetten csak loopbacken figyel; éles használathoz TLS, erős kulcskezelés, keményített reverse proxy, külső IAM/MFA, naplómegőrzési és mentési terv szükséges.

A `GET /api/twin/graph`, `/api/twin/sources`, `/api/twin/audit` és a CIVITAS-alapú `/api/map` bejelentkezést kér. Az `/api/twin/ingest` vezetői szerepkörrel fogad kézi gráf-, GIS- vagy telemetria-batch-et. A `/api/twin/connectors/ingest` külső forráskapu HMAC-SHA256 aláírást, friss timestampet és egyszer használatos nonce-ot vár. A titkok JSON mapként a `CITIZEN_CONNECTOR_SECRETS` környezeti változóban adhatók meg (`source_id` → legalább 32 karakteres egyedi kulcs). Aláírás: `sha256=HMAC-SHA256(secret, timestamp + "." + nonce + "." + raw_request_body)`. Titkot ne tárolj forráskódban.

Az első forrásadapterek: GeoJSON `FeatureCollection` **Point** objektumok, valamint időbélyeges IoT megfigyelések meglévő ikerobjektumhoz. A TMS/MES-adat ugyanazon típusozott gráfszerződésen át érkezhet, de konkrét szállítói connector, hitelesítési mód, mezőmapping, ütemezés és visszajelzés még nincs implementálva. A térkép Leaflet-kódja lokálisan csomagolt (licenc: `citizen/static/leaflet/LICENSE`), de a demó CARTO csempéket kér az internetről; a csempekérések a megtekintett térbeli területet felfedhetik a szolgáltatónak. Éles, érzékeny használathoz jóváhagyott önhostolt vagy szerződéses csempe-szolgáltatás kell. A demo tenant koordinátái nem tekintendők ellenőrzött földmérési adatnak. A térkép mellett az objektumok, forrásbizonyítékok és kapcsolatok kliensoldali gráfnézete jelenik meg; nagy gráfokhoz API-oldali lapozás és dedikált gráf-adatbázis kell.

Ezek valós, futtatható prototípus-adatfolyamok, de **nem csatlakoztatott városi rendszerek**. Élő adatkapcsolat csak az adott önkormányzat adatgazdájának jóváhagyásával, dokumentált API-val, hálózati hozzáféréssel, kiadott titokkal és elfogadott mezőmappinggel tehető élessé.

## Bővítés új szektorral

Új domain felvételekor először a közös fogalmakat használd (Place, Asset, Event, Observation, Organization, WorkOrder), és csak valóban szükséges esetben hozz létre új típust. A típusokat `extends` kapcsolattal lehet bővíteni; a kapcsolatvégek explicit felsorolása megőrzi a sémakorlátokat. A fogalomkészlet bővítése előtt egyeztetni kell az azonosítók névterét, fizikai mértékegységeket, időzóna/óra kezelést, törlési és visszavonási szabályokat, forrásrendszer-azonosítókat, adatgazdát, megőrzést és adatvédelmi besorolást.

Validációs tesztek:

```bash
cd core
python -m unittest discover -s tests -p 'test_ontology.py' -v
python -m unittest discover -s tests -p 'test_twin*.py' -v
```

Ez egy integrált, futtatható digitálisiker-prototípus; nem kész Palantir-szintű termék, nem éles önkormányzati bevezetés, nem tényleges külső GIS/IoT/TMS/MES-kapcsolat és nem jogi/adatvédelmi megfelelőségi igazolás. Éles önkormányzati vagy üzleti adatot csak a szükséges infrastruktúra, adatgazdai engedélyek és független biztonsági felülvizsgálat után szabad bekötni.
