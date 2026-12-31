# Streckenkarte DACH

Interaktive Karte der Bahnstrecken in Deutschland, Österreich und der Schweiz: Strecken, Bauwerke, Panoramastrecken, stillgelegte Bahntrassen, Bahntrassenradwege, Museumsbahnen und ein persönliches Logbuch gefahrener Strecken.

Die Karte ist eine statische Web-App (`index.html`, `app.js`, `data/*.json`, `fonts/`). Das Logbuch wird über eine kleine Python-API in einer SQLite-Datenbank gespeichert. Es gibt keine Anmeldung: alle Besucher teilen sich ein Logbuch, was für Betrieb im eigenen Netz (Tailnet) gedacht ist.

## Daten

- **Deutschland:** Netz nach „Personenverkehr Deutschland“ (Stand 2015), ergänzt um Bahntrassenradwege und ausgewählte Museumsbahnen.
- **Österreich und Schweiz:** Linien, Bahnhöfe und Verläufe aus OpenStreetMap (Stand Dezember 2026), vereinfacht. Dazu kommen ausgewählte Panoramastrecken. Grenzüberschreitende Lücken bei Andermatt–Göschenen, Basel SBB–Basel Bad Bf und Locarno–Domodossola–Brig wurden aus OpenStreetMap-Relationen ergänzt.
- **Stillgelegt, Radwege und Museumsbahnen:** Radwegdaten überwiegend nach bahntrassenradeln.de; Museumsbahnen aus OpenStreetMap (`railway:preserved=yes`).
- **Kartenhintergrund:** Natural Earth, Stationsdaten u. a. DB InfraGO (CC BY 4.0), ÖBB, SBB und OpenStreetMap-Mitwirkende.

Die Verläufe sind vereinfacht und eignen sich nicht zur Navigation. OpenStreetMap-Daten stehen unter ODbL.

## Starten

Voraussetzungen: Python 3.10 oder neuer. Keine Abhängigkeiten.

```bash
python3 server.py
# http://localhost:8000
```

Konfiguration über Umgebungsvariablen:

| Variable | Standard | Bedeutung |
| --- | --- | --- |
| `PORT` | `8000` | HTTP-Port |
| `HOST` | `0.0.0.0` | Bind-Adresse |
| `DB_PATH` | `./streckenkarte.db` | Pfad zur SQLite-Datei |

Die Datenbank und ihr WAL-Journal werden beim ersten Start automatisch angelegt und sind per `.gitignore` ausgeschlossen.

## API

| Methode | Pfad | Beschreibung |
| --- | --- | --- |
| `GET` | `/api/trips` | Alle Logbuch-Einträge |
| `POST` | `/api/trips` | Eintrag anlegen oder per `id` aktualisieren |
| `DELETE` | `/api/trips/<id>` | Eintrag löschen |
| `GET` | `/api/health` | Health-Check |

Ein Eintrag sieht so aus:

```json
{"id":"t...","t":"Hamburg Hbf – Berlin Hbf","s":["8002549","8011160"],"km":284.5,"d":"2026-12-31","n":"ICE","c":1798723200000}
```

`t` ist der Titel, `s` die Liste der Bahnhof-IDs entlang der Fahrt, `km` die Distanz, `d` ein optionales Datum, `n` eine Notiz, `r` optional die ID eines Bahntrassenradwegs und `c` ein Erstellungszeitstempel in Millisekunden.

Für `d` akzeptiert die API gültige Kalendertage im Format `YYYY-MM-DD` (Anzeige: `DD.MM.YYYY`). Fehlendes Feld, `null` und `""` stehen für undatierte Fahrten. Andere Werte führen zu HTTP 400. Alte Einträge bleiben lesbar; beim erneuten Speichern muss das Datum gültig oder leer sein.

## Tests

`python3 -m unittest discover` prüft die Datumsvalidierung und die Dateifreigabe mit einer temporären Datenbank und lokalen HTTP-Anfragen.

## Deployment

Der Python-Server liefert nur die in `server.py` unter `PUBLIC_FILES` aufgeführten Webdateien aus. Neue Karten- oder Schriftdateien dort ergänzen. Symbolische Links werden nicht ausgeliefert. Für den Dauerbetrieb die Datenbank inklusive SQLite-Begleitdateien getrennt vom Webverzeichnis ablegen. Das folgende Beispiel lässt systemd das beschreibbare Verzeichnis anlegen:

`/etc/systemd/system/streckenkarte.service` (bei bestehender Installation vor der Umstellung den Dienst stoppen und die Datenbank per SQLite-Backup übernehmen oder den bisherigen `DB_PATH` beibehalten):

```ini
[Unit]
Description=Streckenkarte
After=network.target

[Service]
User=exedev
StateDirectory=streckenkarte
Environment=DB_PATH=/var/lib/streckenkarte/streckenkarte.db
WorkingDirectory=/home/exedev/streckenkarte
ExecStart=/usr/bin/python3 server.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Der Dienst lauscht auf Port 8000. Für den Zugriff aus dem Tailnet reicht die Tailscale-Adresse des Rechners; der exe.dev-Proxy kann zusätzlich privat auf denselben Port zeigen.
