# Citizen üzemeltetés

## HTTPS fordított proxy (Caddy)

A Citizen szerver csak loopbacken figyel (127.0.0.1:8765). Éles üzemben
Caddy vagy nginx terminálja a TLS-t:

    citizen.pelda.hu {
        reverse_proxy 127.0.0.1:8765
    }

A Caddy automatikusan kér Let's Encrypt tanúsítványt. A Citizen portja
soha ne legyen közvetlenül kitéve az internetre.

## Mentés

Napi ütemezett SQLite-mentés a citizen/backup.py modullal, SHA-256
ellenőrzéssel, a mentést külön gépre másolva. Visszaállítási próba
negyedévente kötelező.

## Jelszó-visszaállítás

Rendszergazda állít ki egyszer használható, 30 perces, hash-elt
visszaállító tokent. Sikeres visszaállítás minden munkamenetet
érvénytelenít.

## Offline terepi szinkron

A terepi kliens minden eseményhez client_event_id azonosítót ad.
Újraküldéskor a szerver az eredeti eseményt adja vissza, duplikátum
nem keletkezik.

## Terheléspróba

    python3 tools/loadtest.py http://127.0.0.1:8765 200
