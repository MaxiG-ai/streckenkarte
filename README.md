# Streckenkarte Deutschland

Interaktive Karte des deutschen Schienennetzes: Strecken, Bauwerke, Panoramastrecken, stillgelegte Bahntrassen und ein persönliches Logbuch gefahrener Strecken.

Die Karte selbst ist eine statische Web-App (`index.html`, `app.js`, `data/*.json`, `fonts/`). Das Logbuch wird über eine kleine Python-API in einer SQLite-Datenbank gespeichert. Es gibt keine Anmeldung: alle Besucher teilen sich ein Logbuch, was für Betrieb im eigenen Netz (Tailnet) gedacht ist.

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

## Deployment

Auf dem Server als systemd-Service betreiben, zum Beispiel `/etc/systemd/system/streckenkarte.service`:

```ini
[Unit]
Description=Streckenkarte
After=network.target

[Service]
WorkingDirectory=/home/exedev/streckenkarte
ExecStart=/usr/bin/python3 server.py
Restart=always

[Install]
WantedBy=multi-user.target
```

Der Dienst lauscht lokal auf Port 8000. Für den Zugriff aus dem Tailnet reicht die Tailscale-Adresse des Rechners; der exe.dev-Proxy kann zusätzlich privat auf denselben Port zeigen.
