# Miért nem notebook-script a Citizen predikciója

## Amit a Palantir csinál

- Az ontológia szemantikai rétege objektumokat és kapcsolatokat ír le,
  a kinetikus réteg a rajtuk végezhető műveleteket, a dinamikus réteg
  a szimulációt és a mi-lenne-ha elemzést.
- Az ontológia natívan forgatókönyv-tudatos: ágaztatható, teljes
  léptékben szimulálható, a döntések visszaszinkronizálhatók a forrás-
  rendszerekbe.
- A Vertex ok-okozati láncokat vizualizál és számszerűsít a digitális
  ikren, jövőbeli állapotokat szimulál optimális döntéshez.
- A szimulációk szabály-, fizikai, mélytanulási vagy hibrid modellekre
  épülhetnek, láncolhatók.

## Amit a versenytársak csinálnak

- Databricks, Snowflake, Microsoft Fabric: erős adat- és ML-platform,
  de nincs egységes operatív ontológia műveletekkel és döntési
  visszavezetéssel.
- C3 AI: iparági AI-alkalmazások, de gyenge az egységes döntési réteg.
- BI eszközök: vizualizáció, nem operatív döntés.

## Citizen válasz

Forgatókönyv-tudatos digitális iker magyar önkormányzati és KKV
léptékben, hardver nélkül:

1. Predikció bizonyítékkal: Theil-Sen trend, MAD sáv, küszöb-átlépési
   valószínűség, kockázati szint.
2. Beavatkozás-katalógus: kormányzott műveletek költséggel, feltételezett
   hatással és bizonytalansággal, nem szabad szöveg.
3. Forgatókönyv Monte Carlo: a beavatkozás-csomag 12 havi hatása
   eloszlással, megtakarítási valószínűséggel.
4. Optimalizáló: költségvetési korlát alatt a legjobb csomagok rangsora.
5. Döntési javaslat jóváhagyó kártyával: az ember dönt, a rendszer
   bizonyít, minden feltételezés feliratozva, a döntés replayelhető.

Ez az, amit egy notebook nem ad: ontológia, műveletek, forgatókönyv,
optimalizálás, jóváhagyás és audit egy zárt hurokban, magyarul,
helyben futva.
