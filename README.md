# Deutschland Cockpit – Proxmox-LXC

Live-Lagebild und Datenkatalog für öffentliche Quellen aus Deutschland. Ein One-Liner erstellt einen schlanken Debian-13-LXC und startet das **Deutschland Cockpit** als systemd-Service.

Die App bündelt zehn key-freie Live-Quellen (DWD, NINA, Autobahn, SMARD, PegelOnline, BfS, Lebensmittelwarnung, Auswärtiges Amt, Tagesschau, Feiertage) und katalogisiert zusätzlich alle Core- und Extra-Quellen aus [`bundesAPI/deutschland`](https://github.com/bundesAPI/deutschland) – insgesamt 51 Einträge.

## Installation

Auf dem Proxmox-VE-Host als `root`:

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/DeutschlandCockpitServer/main/install/deutschland-cockpit.sh)"
```

Mit Optionen direkt hinter dem schließenden Anführungszeichen:

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/DeutschlandCockpitServer/main/install/deutschland-cockpit.sh)" -- --id 210 --port 8795 --ip 192.168.1.50/24 --gateway 192.168.1.1
```

Der Installer prüft, ob schon ein Container mit Hostname `deutschland-cockpit` existiert, wählt automatisch ein passendes Storage und ein Debian-13/12-Template für die Host-Architektur, installiert die App, aktiviert den systemd-Service und verifiziert die Web-UI vom Host aus.

### Optionen

| Option | Bedeutung | Default |
|---|---|---|
| `--id ID` | Container-ID | nächste freie ID ab 200 |
| `--hostname NAME` | CT-Hostname | `deutschland-cockpit` |
| `--port PORT` | Web-UI/API-Port | `8795` |
| `--storage NAME` | Storage für das rootfs | automatisch (Thin-Pool bevorzugt) |
| `--rootfs GB` | Disk-Größe | `8` |
| `--cores N` | vCPUs | `1` |
| `--memory MB` | RAM | `1024` |
| `--swap MB` | Swap | `512` |
| `--bridge BR` | Netzwerk-Bridge | `vmbr0` |
| `--ip CIDR` / `--gateway GW` | statische IP statt DHCP | DHCP |
| `--password PW` | Root-Passwort des CTs | automatisch generiert |
| `--sshkey PFAD\|URL` | SSH-Public-Key für `root` im CT | – |
| `--unprivileged` / `--privileged` | Container-Modus | unprivileged |
| `--tz ZONE` | Zeitzone | `Europe/Berlin` |
| `--force` | vorhandenen CT gleichen Hostnamens neu anlegen | – |
| `--update` | Code aktualisieren, Daten und Konfiguration behalten | – |
| `--status` | Container-, Service- und Web-Status anzeigen | – |
| `--uninstall` | Container stoppen und löschen | – |
| `--yes`, `--non-interactive` | ohne Rückfragen | – |
| `--debug` | `bash -x`-Trace | – |

Nicht-interaktiv per Umgebungsvariablen: `CTID`, `CPU`, `RAM`, `DISK`, `SWAP`, `UNPRIV`, `BRIDGE`, `STATIC_IP`, `GATEWAY`, `STORAGE`, `CT_PASSWORD`, `SSHKEY`, `PORT`, `TZ_NAME`, `SOURCE_TARBALL_URL`.

### Update, Status, Deinstall

```bash
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/DeutschlandCockpitServer/main/install/deutschland-cockpit.sh)" -- --update
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/DeutschlandCockpitServer/main/install/deutschland-cockpit.sh)" -- --status
bash -c "$(wget -qLO - https://raw.githubusercontent.com/HatchetMan111/DeutschlandCockpitServer/main/install/deutschland-cockpit.sh)" -- --uninstall
```

Das Update ersetzt Backend und vorgebautes Frontend, behält aber `/var/lib/deutschland-cockpit` (SQLite-Cache) und eigene Variablen in `/opt/deutschland-cockpit/.env.runtime`.

## Was die App kann

- **Lagebild:** Karten für alle Live-Quellen mit Kennzahlen, Schweregrad, Datenstand und den wichtigsten Meldungen.
- **Deutschlandkarte:** Leaflet/OpenStreetMap mit Layern für Verkehrswarnungen, Baustellen, Pegel und BfS-Messstellen; Listen-Fallback.
- **Meldungsstrom:** Suche und Filter nach Quelle, Kategorie, Bundesland/Region, Schweregrad und Sortierung; Detail-Drawer mit Rohdaten und Original-Link.
- **Datenkatalog:** Alle 51 Quellen aus `bundesAPI/deutschland` mit Typ, Zugangsart, Lizenz, Dokumentation und Live-Status.
- **Quellenstatus:** Letzter Erfolg/Lauf, Dauer, Einträge, Fehlversuche, nächster Abruf und manueller Refresh mit Cooldown.
- **Live-Aktualisierung:** SSE-Verbindung (`/api/stream`), damit die UI neue Datenstände ohne Neuladen übernimmt; Polling-Fallback alle 60 Sekunden.
- **Mobil:** Layout für 320–430 px, Bottom-Navigation, 16-px-Inputs, kein horizontales Scrollen.

### Live-Quellen in v1

| Quelle | Inhalt | Intervall |
|---|---|---|
| DWD | Amtliche Wetter- und Unwetterwarnungen | 3 Min. |
| NINA / BBK | MOWAS-, KATWARN- und BIWAPP-Meldungen | 2 Min. |
| Autobahn GmbH | Verkehrswarnungen, Baustellen, Sperrungen | 15 Min. |
| SMARD | Netzlast und Erzeugung nach Energieträgern | 15 Min. |
| PegelOnline (WSV) | Aktuelle Wasserstände an Bundeswasserstraßen | 10 Min. |
| Lebensmittelwarnung (BVL) | Produktwarnungen | 15 Min. |
| BfS ODL | Ortsdosisleistung von ca. 1.600 Messstellen | 15 Min. |
| Auswärtiges Amt | Reise- und Sicherheitshinweise | 15 Min. |
| Tagesschau | Aktuelle Hauptmeldungen | 5 Min. |
| feiertage-api.de | Nächste gesetzliche Feiertage pro Bundesland | 6 Std. |

### Datenstrategie

`bundesAPI/deutschland` ist eine Python-Sammlung von Wrappern, kein fertiger Datendienst. Das Meta-Paket zieht schwere Abhängigkeiten (u. a. `onnxruntime`, `pandas`) und viele generierte Clients. Deshalb dient es hier als **Katalog- und Doku-Referenz**; die Live-Adapter sprechen die Upstream-APIs direkt per `httpx` an.

Der Katalog `app/backend/catalog/sources.yaml` führt:

- 10 Live-Adapter (ohne Key, in v1 aktiv)
- 10 Quellen mit API-Key/Registrierung (z. B. Destatis, Bundestag/DIP, Jobsuche)
- 25 Nachschlagewerke (z. B. Geo, Handelsregister, Klinikatlas, Hochwasserzentralen)
- 4 Datensätze (Bundeshaushalt, Deutschlandatlas, Marktstammdaten, Regionalatlas)
- 2 nicht verfügbare Einträge (`Presseportal`, `Luftqualität`)

Quellen mit Key, Lookup- oder Bulk-Charakter sind bewusst **nicht** als Live-Adapter angebunden. Lizenzen und Nutzungsbedingungen liegen beim jeweiligen Herausgeber; die UI zeigt Quelle und Lizenz an. Es gibt keinen Bulk-Spiegel, nur einen begrenzten temporären Cache.

## Architektur

```
DeutschlandCockpit-Proxmox/
├── install/deutschland-cockpit.sh      # Proxmox-One-Liner-Installer
├── deploy/deutschland-cockpit.service  # systemd-Unit
├── app/backend/
│   ├── catalog/sources.yaml            # 51 Quellen
│   ├── deutschland_cockpit/
│   │   ├── adapters/                   # 10 Live-Adapter
│   │   ├── main.py                     # FastAPI + SSE + SPA-Auslieferung
│   │   ├── scheduler.py                # Poll-Scheduler, Backoff, EventBus
│   │   ├── service.py                  # Refresh + Fehlerisolation
│   │   └── db.py                       # SQLite (WAL)
│   └── tests/                          # pytest + Fixtures
├── app/frontend/                       # React/Vite, dist/ vorab gebaut
├── tools/probe_sources.py              # Live-Bestandsaufnahme
└── harness/run.sh                      # Mock-Harness für den Installer
```

- **LXC ohne Docker:** Debian 13, unprivileged, 1 vCPU, 1 GB RAM, 8 GB Disk. Kein Node/Redis/Celery zur Laufzeit.
- **Backend:** Python-venv, FastAPI, Uvicorn, httpx, SQLite WAL, asynchroner Scheduler im Prozess.
- **Frontend:** React 18 + Vite, Leaflet, `lucide-react`; gebautes `dist/` liegt im Repo.
- **Pfade im CT:** App `/opt/deutschland-cockpit`, Service-User `deutschland`, Daten `/var/lib/deutschland-cockpit/cockpit.db`, Env `/opt/deutschland-cockpit/.env.runtime` (0600/0640, root:deutschland).
- **Scheduler:** eigenes Intervall pro Quelle, Jitter, Single-Flight, begrenzte Parallelität, exponentieller Backoff bis 1 Stunde, alte Daten bleiben bei Fehlern erhalten und werden als „veraltet“ markiert. Defekte Quelle crasht nie den Dienst.
- **Sicherheit:** Read-only-LAN-UI ohne Login; keine Secrets im Frontend; Refresh ist pro Quelle gedrosselt (Default 30 s); CSP, `nosniff`, `X-Frame-Options`; Abrufe nur gegen fest hinterlegte Upstream-URLs.

### API

| Route | Zweck |
|---|---|
| `GET /health`, `/api/health` | Healthcheck inkl. Quellenzähler |
| `GET /api/overview` | Lagebild: Live-Quellen, Kennzahlen, Top-Meldungen, Summen |
| `GET /api/catalog` | Alle 51 Quellen (Filter: `kind`, `category`, `q`) |
| `GET /api/sources/{id}` | Quellendetails, Snapshot, letzte Abrufe |
| `GET /api/items` | Meldungen (`source`, `category`, `state`, `severity`, `kind`, `q`, `include_routine`, `limit`, `offset`, `sort`) |
| `GET /api/items/{id}` | Einzelmeldung inkl. Rohdaten |
| `GET /api/map` | Koordinatenpunkte für die Karte (`sources`, `limit`) |
| `POST /api/refresh/{id}` | Manueller Abruf mit Cooldown (429/409/400/404) |
| `GET /api/stream` | SSE-Events `hello`, `source_refreshing`, `source_updated` |

### Konfiguration

`/opt/deutschland-cockpit/.env.runtime` (im CT, als root bearbeiten, danach `systemctl restart deutschland-cockpit`):

| Variable | Default | Bedeutung |
|---|---|---|
| `DC_PORT` | `8795` | Web-Port |
| `DC_SCHEDULER_ENABLED` | `1` | automatische Abrufe |
| `DC_AUTOBAHN_ROADS` | `all` | `all` oder Komma-Liste, z. B. `A1,A2,A7` |
| `DC_AUTOBAHN_CONCURRENCY` | `6` | parallele Autobahn-Abfragen |
| `DC_REFRESH_COOLDOWN_SECONDS` | `30` | Mindestabstand für manuellen Refresh |
| `DC_HTTP_TIMEOUT` | `25` | Timeout pro Upstream-Request (Sekunden) |
| `DC_MAX_ITEMS_PER_SOURCE` | `6000` | Obergrenze gespeicherter Einträge je Quelle |
| `DC_STALE_AFTER_SECONDS` | `0` | `0` = 3 × Poll-Intervall |
| `DC_LOG_LEVEL` | `INFO` | Log-Level |

## Entwicklung & Tests

```bash
# Backend
uv venv .venv
uv pip install --python .venv/bin/python -r app/backend/requirements-dev.txt
.venv/bin/pytest app/backend/tests

# Live-Bestandsaufnahme gegen die echten APIs
.venv/bin/python tools/probe_sources.py
.venv/bin/python tools/probe_sources.py --only nina,dwd,autobahn

# Frontend
cd app/frontend && npm install && npm run build

# Lokal starten (Beispiel mit Test-Datenverzeichnis)
DC_DATA_DIR=/tmp/dc DC_DB_PATH=/tmp/dc/cockpit.db \
DC_FRONTEND_DIST="$PWD/app/frontend/dist" \
DC_CATALOG_PATH="$PWD/app/backend/catalog/sources.yaml" \
.venv/bin/uvicorn deutschland_cockpit.main:app --app-dir app/backend --port 8795

# Installer prüfen
bash -n install/deutschland-cockpit.sh
shellcheck -S warning install/deutschland-cockpit.sh
bash harness/run.sh
```

### Verifikationsstand (2026-12-21)

- `pytest`: **41 passed** (Katalog, 10 Adapter mit Fixtures, SQLite, Service-Fehlerisolation, Scheduler/Cooldown/Backoff, API, SPA-Fallback, Security-Header)
- `npm run build`: **grün** (Vite 5.4.21)
- `tools/probe_sources.py`: **10/10 Quellen live erfolgreich** (u. a. 137 DWD-Warnungen, 47 Reisewarnungen, 739 Pegel, 1.562 BfS-Messstellen, 273 Lebensmittelwarnungen)
- `bash -n` + `shellcheck -S warning`: **sauber**
- Mock-Harness: **179 passed / 0 failed** (Install, Update, Status, Uninstall, Force, DNS-Fallback, Storage/Template-Wahl, Fehlerketten, Einzeiler-Muster)
- Browser-Check gegen lokalen Server mit echten Live-Daten: alle fünf Seiten, Karte (3.964 Punkte, Layer-Schalter), Suche/Filter, Meldungs- und Quellendrawer, manueller Refresh, SSE verbunden; Mobil 320/360/375/390/414/430 px ohne horizontales Scrollen und mit 16-px-Inputs.

### Live-Test auf Proxmox (2026-12-21)

- **Host:** Proxmox VE 9.1.1 „ProxSmartHome“ (`10.120.1.11`), Storage `local-lvm`, Template `debian-13-standard_13.6-1_amd64`.
- **Installation:** Der veröffentlichte One-Liner legte CT **210** (`deutschland-cockpit`, unprivileged, 1 vCPU, 1024 MB RAM, 8 GB Disk) an. Der finale Lauf mit `--force` wurde mit **Exit 0** abgeschlossen; die Weboberfläche läuft unter **http://10.120.1.197:8795**.
- **Daten:** `/health` liefert HTTP 200 mit **10/10 Live-Quellen `ok`**; `/api/overview` zeigt 4.460 Einträge und 505 Feed-Meldungen (u. a. 137 DWD-Warnungen, 1.688 Autobahn-Einträge, 739 Pegel, 1.562 BfS-Messstellen, 273 Lebensmittelwarnungen). Der Katalog enthält 51 Quellen.
- **UI:** Lagebild, Karte, Meldungen, Datenkatalog und Quellenstatus im Browser gegen die echte CT-IP geprüft; Mobil 320/390/430 px ohne horizontales Scrollen.
- **Reboot:** `pct reboot 210` → Service und `/health` nach 15 s wieder HTTP 200, Daten und 10/10 Quellen erhalten.
- **Update:** Veröffentlichter One-Liner mit `--update` → **Exit 0**, SQLite-Daten und `/opt/deutschland-cockpit/.env.runtime` erhalten, danach 10/10 Quellen `ok`; `--status` → Exit 0.

**Hinweis:** Die Live-Test-Installation läuft auf CT 210 und kann mit `--uninstall` wieder entfernt werden.

## Bekannte Hinweise

- **Erster Start:** Der Scheduler füllt die Quellen direkt nach dem Start (Autobahn braucht wegen aller Autobahnen ca. 2–5 s, BfS ca. 1 s). Bis dahin zeigt die UI „Wartet“.
- **Datenstand statt „live“:** Jede Karte zeigt das Alter des letzten erfolgreichen Abrufs. Quellen mit langsamem Rhythmus (Feiertage, SMARD) werden nicht als sekundengenau dargestellt.
- **Upstream-Änderungen:** `bundesAPI/deutschland` wurde zuletzt im August 2025 aktualisiert. Adapter nutzen deshalb direkte Upstream-Endpunkte und isolieren Fehler pro Quelle. Bricht eine API, bleibt die letzte gute Antwort sichtbar und die Quelle wird als veraltet/fehlerhaft markiert.
- **BfS:** Der alte JSON-Endpunkt ist nicht mehr erreichbar; der Adapter nutzt den neuen WFS (GeoJSON) unter `imis.bfs.de`.
- **Kein Login:** Die Oberfläche ist eine reine Lese-UI. Nur im vertrauenswürdigen LAN betreiben oder per Reverse Proxy mit Auth absichern.
- **Lizenzen:** Die App ist MIT-lizenziert; die angezeigten Daten unterliegen den Lizenzen der jeweiligen Quellen.
