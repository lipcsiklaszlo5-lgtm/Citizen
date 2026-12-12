# Citizen pilot csomag

## Kétbérlős bizonyítás

Ugyanaz a mag, kódmódosítás nélkül szolgálja ki a nyírbátori
önkormányzati bérlőt és a magyar logisztikai KKV bérlőt. Csak a
tenant konfiguráció és az adatcsomag különbözik. Ezt automata teszt
bizonyítja minden futásban (tests/test_two_tenant_pilot.py).

## 5 napos bootcamp forgatókönyv

1. nap: adatfeltárás. Meglévő exportok (CSV/XLSX/PDF) összegyűjtése,
   telephelyek és felelősök rögzítése, adatkezelési megállapodás.
2. nap: import és adatminőség. Karantén, ellentmondások emberi
   döntéssel, lineage minden rekordra.
3. nap: elemzés. Anomáliák, hiányzó időszakok, szerződés-egyeztetés,
   első vezetői jelentés magyarul.
4. nap: terepi hurok. Éjszakai események, reggeli helyzetkép,
   jóváhagyó kártyák, eszkaláció.
5. nap: döntési nap. Eredmények, mérhető hatás, folytatási ajánlat
   telephelyenkénti nyilvános árazással, kilépési garanciával és
   teljes adatexporttal.

## Nem-célok

Nincs tömeges megfigyelés, arcfelismerés, állampolgári kockázati
profilozás vagy munkavállalói kontrolltermék. Az ember dönt, a
rendszer bizonyítékot ad.
