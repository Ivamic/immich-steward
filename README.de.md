<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Logo von Steward for Immich">
</p>

<h1 align="center">Steward for Immich</h1>

<p align="center">
  Bring deine Fotos ohne GPS zurück auf die Karte — mehrere unabhängige Hinweise, eine Karte, du entscheidest.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-steward/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-steward?include_prereleases&sort=semver" alt="Release"></a>
  <a href="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-steward" alt="Lizenz: AGPL-3.0"></a>
  <img src="https://img.shields.io/badge/self--hosted-Docker%20Compose-2496ED?logo=docker&logoColor=white" alt="Selbst gehostet mit Docker Compose">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Deutsch</b> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/images/time-neighbors-route.webp" alt="Fotokarte: die Route zwischen kurz davor und danach aufgenommenen Fotos, mit drei vorgeschlagenen Orten auf der Karte und in der Liste">
</p>

> Dies ist eine mit Hilfe von KI erstellte Übersetzung der [englischen README](README.md), die
> maßgeblich bleibt. Die Dokumentation und der Teil für Entwickler sind vorerst nur auf Englisch.
> Verbesserungen der Übersetzung sind sehr willkommen.

> [!IMPORTANT]
> **Update auf 0.6 von 0.5 oder älter: ein Schritt von Hand, einmalig.**
>
> **Warum.** Bis 0.5 nannte `compose.yaml` die genaue Version der App, darum brauchte jedes
> Update auch `git pull`. Ab 0.6 folgt `compose.yaml` der Hauptversion und liest alle
> Einstellungen aus `.env`: Die Datei bleibt gleich, und jedes weitere Update ist nur noch
> `docker compose pull` und `docker compose up -d`.
>
> **Wie.** Im Ordner der App; deine `.env` und deine Daten bleiben, wie sie sind.
>
> Ohne Worker:
>
> ```sh
> curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
> docker compose pull
> docker compose up -d
> ```
>
> Mit dem Worker auf dem Server:
>
> ```sh
> curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
> docker compose --profile worker pull
> docker compose --profile worker up -d
> ```
>
> Steht in `.env` eine Zeile `STEWARD_VERSION=…`, entferne sie vorher: Sie würde die alte Version festhalten. [Details](docs/updating.md#coming-from-05-or-older) (Englisch).

> [!NOTE]
> **Ab 0.15.1 führt der Worker einen Cache** dessen, was die Modelle in deinen Fotos gefunden haben
> (ihre Punkte und Karten von Menschen und Tieren, keine Fotos): Der Abgleich der Details läuft
> dadurch um ein Vielfaches schneller. Bis zu 512 MB Arbeitsspeicher und 8 GB Platz im Volume der
> Modelle, nie mehr als ein Drittel des freien Platzes. Fotos aus dem gesperrten Ordner kommen nie
> auf die Platte. Zum Abschalten in `.env` `STEWARD_WORKER_CACHE_DISK_MB=0` (Platte) und
> `STEWARD_WORKER_CACHE_MEMORY_MB=0` (Speicher) setzen. [Details](docs/updating.md#the-cache-of-the-worker-from-0151) (Englisch).

> **Status: in aktiver Entwicklung.** Eine frühe Version: Die Durchsicht von Fotos ohne Standort,
> Vorschläge aus zeitlich nahen Fotos, GeoCLIP und ähnliche Fotos deiner eigenen Mediathek
> funktionieren bereits; die anderen Module folgen noch. Rechne mit Fehlern und Änderungen
> zwischen den Versionen und lege eine Sicherung deiner Immich-Mediathek an, bevor du Standorte
> hineinschreibst.

Eine selbst gehostete Begleit-App für [Immich](https://immich.app). Für jedes Foto ohne Standort
schlagen mehrere Module — zeitlich nahe Fotos, das neuronale Netz GeoCLIP und ähnliche Fotos
desselben Ortes aus deiner eigenen Mediathek — vor, wo es aufgenommen wurde, alle auf einer
Karte. Du wählst mit einem Klick oder einer Taste oder setzt den Standort vieler Fotos auf
einmal. In Immich wird nichts geschrieben, bevor du das tust, und jede Änderung lässt sich
rückgängig machen.

Typischer Fall: ein Familienfotoarchiv mit eingescannten Abzügen, alten Digitalkameras ohne GPS
oder Downloads aus Messengern, die ihre Metadaten verloren haben.

## Idee

### Den Ort finden

Die App vereint mehrere unabhängige **Module zur Standortbestimmung**. Jedes Modul schlägt einen
oder mehrere mögliche Orte vor, und alle Vorschläge werden zusammen auf einer Karte gezeigt,
farblich nach Modul und nummeriert nach Rang. Du siehst sie dir an, wählst einen aus oder setzt
einen Punkt von Hand.

Verfügbare Module:

- **Zeitliche Nachbarn** — kurz davor und danach aufgenommene Fotos, die schon einen Standort
  haben. Die Route zwischen ihnen wird auf der Karte gezeichnet, nach Zeit eingefärbt; Kameras
  mit falsch gehender Uhr lassen sich ausschließen, oder nur die Kamera des Fotos behalten.
- **GeoCLIP** *(optionaler Worker)* — weltweite Bild-Geolokalisierung durch ein neuronales Netz,
  lokal auf der CPU des Servers oder auf der GPU eines anderen Computers. Mit Konfidenz
  angezeigt, mit einem Galeriefilter für seine sicheren Schätzungen. Es kann sich auch nur einen
  Teil des Fotos ansehen: ein Gebäude hinter einer Menschenmenge, ein Schild, einen Berg am
  Horizont.
- **Ähnliche Fotos** *(optionaler Worker)* — Fotos desselben Ortes aus deiner eigenen Mediathek,
  mit Standort: dieselbe Straße, dasselbe Haus, derselbe Blick oder Raum, aus einem anderen
  Winkel oder zu einer anderen Jahreszeit. Nutzt [MegaLoc](https://github.com/gmberton/MegaLoc),
  ein Modell zum Wiedererkennen von Orten; in einer echten Familienmediathek liegt etwa die
  Hälfte seiner Vorschläge auf 1 km genau richtig, bei den sicheren mehr als acht von zehn. Wie
  sicher ein Vorschlag ist, hängt auch davon ab, wie weit die ähnlichsten Fotos auseinanderliegen.
  Die Suche berücksichtigt immer auch die Standorte, die du inzwischen gesetzt hast.
- **Detailabgleich** *(optionaler Worker)* — sieht sich genauer an, was die ähnlichen Fotos
  gefunden haben: Er vergleicht das Foto Punkt für Punkt mit den ähnlichsten
  ([ALIKED](https://github.com/Shiaoming/ALIKED) und
  [LightGlue](https://github.com/cvg/LightGlue)). Ein Vorschlag, dessen Foto hundert Details mit
  deinem gemeinsam hat, wird als bestätigt markiert und zuerst gezeigt: In einer echten
  Familienmediathek lag ein solcher Vorschlag in 95 von 100 Fällen auf 1 km genau richtig. Ein
  Klick zeigt beide Fotos nebeneinander, mit Linien zwischen den gemeinsamen Details.
  Menschen und Tiere bleiben beim Vergleich außen vor, damit dieselbe Person oder derselbe Hund
  auf zwei Fotos keinen Ort bestätigt.

Um einen Ort mit eigenen Augen zu prüfen, lassen sich Satellitenbilder unter der Karte
anzeigen: Sentinel-2 von EOX (ohne Schlüssel), Esri World Imagery oder MapTiler Satellite (mit
eigenem Schlüssel). Alle sind aus, bis du einen einschaltest.

**Straßenbilder** *(Beta)*: Fotos der Straße von anderen Leuten, von
[Panoramax](https://panoramax.fr) und [Mapillary](https://www.mapillary.com) (mit eigenem
Token), im Umkreis von 100 m um den Punkt, in einem Streifen unter der Karte. Nur die Koordinaten
des Punkts gehen an sie, und erst wenn du eine Quelle einschaltest. Ein Worker vergleicht sie mit
deinem Foto: Bilder derselben Szene kommen zuerst, mit Linien zwischen den gemeinsamen Details,
und aus ihnen ermittelt die App, wohin die Kamera blickte, als Kegel auf der Karte. Dein Foto
bleibt zu Hause.

**Gruppen** fassen Fotos derselben Ansicht von selbst zusammen, mit und ohne Standort: Liegen die
Fotos mit Standort an einer Stelle, lässt sich dieser Ort in einem Schritt auf die übrigen
übertragen, nachdem du ihn auf der Karte geprüft hast. Was im Lauf der Jahre umgezogen ist, zeigt
sich Monat für Monat, eine unpassende Stelle fällt auf, und Gruppen eines Ortes lassen sich in einem
Ordner zusammenhalten. Fotos ohne Ortsmerkmale (ein Haustier, ein Dokument) lassen sich markieren,
damit sie nichts vorschlagen; die App markiert auch solche, die deinen Markierungen ähneln, und
findet weitere zum Ansehen, nach einer Beschreibung über die intelligente Suche von Immich.

Die Galerie zeigt deine Fotos nach Monat und Tag und markiert die mit einer leichten Antwort: ein
Foto mit Standort wenige Minuten davor oder danach, eine sichere GeoCLIP-Schätzung, ein ähnliches
Foto mit Standort. Videos spielen in der Galerie und in der Fotokarte. Alles funktioniert auch
auf dem Handy.

Zwei Modi, umgeschaltet in der Kopfzeile: **Ansehen**, um die Mediathek anzusehen — alle Fotos,
die Fotokarte groß mit einer kleinen Karte — und **Arbeiten**, um Orte zu finden. Ein Worker-Modul
findet einmal die Menschen und Tiere auf jedem Foto und Video; die Galerie
filtert nach Menschen, Tieren und Fahrzeugen. Die Filter stehen in einem Bereich links, in
Abschnitten, jeder mit drei Stellungen: *ohne*, *mit* oder *nur*; Filtersätze werden unter einem
Namen gespeichert. Ähnliche Fotos und der Detailabgleich sehen auch Videos an, über ihr
Titelbild.

Die Seite **Karte** zeigt deine Fotos mit Standort, auf dem Server nach Orten gezählt; aus der Nähe
zeigen die Orte ein Foto, und die Fotos im Ausschnitt stehen neben der Karte.

**Der Tag auf der Karte** *(Beta)* legt die Fotos aller Kameras eines Tages auf eine gemeinsame
Zeit: Das Telefon, das aufgezeichnet hat, wo du warst, zeichnet den Weg, und die Fotos einer Kamera
ohne GPS bekommen darauf einen Punkt nach ihrer Zeit, gesetzt per Taste oder durch Ziehen auf die
Karte. Eine Kamera mit falsch gehender Uhr (noch auf der Zeit von zu Hause, ein paar Minuten vor)
wird mit einer Verschiebung ihrer Uhr ausgerichtet, sofort auf der Karte und auf einer Zeitleiste
ausprobiert; die Zeit mit der Verschiebung lässt sich per Knopf in Immich schreiben, mit Vorschau
vorher und Rückgängig danach. Ein nur ungefähr bekanntes Datum oder ein ungefährer Ort lässt sich
so markieren und führt dann kein anderes Foto mehr in die Irre; ein falsches Datum lässt sich
korrigieren, so genau es bekannt ist.

**GPS-Tracks** *(Beta)*: Dateien eines Loggers, einer Uhr, einer Handy-App oder von Google Timeline
(GPX, TCX, KML, GeoJSON, der Timeline-Export des Telefons und das ältere Takeout) werden auf deinem
Server gelesen, nach dem Gerät, das sie aufgezeichnet hat, ohne einen Punkt doppelt. Auf dem Tag
erscheint ein Track als Spur und Linie, und ein Foto ohne Ort bekommt den Punkt des Tracks zu seiner
Zeit; die Verschiebung der Uhr einer Kamera wird aus dem Track selbst gefunden. Die an einem Tag
mitgenommenen Kameras lassen sich dem Gerät für diesen Tag zuordnen. Die Tage eines Tracks öffnen den
Tag, mit den Fotos, die noch einen Ort brauchen. Ein Track mit falscher Zeit wird wie die Uhr einer
Kamera verschoben.

**Deine Fotos in der Nähe** *(Beta)*: deine eigenen Fotos mit Standort nahe einem Punkt werden auf
einem Worker Detail für Detail mit dem Foto verglichen, sodass eine Aufnahme derselben Stelle von
einer anderen Seite oder in einer anderen Jahreszeit gefunden wird, auch wo ähnliche Fotos sie
verfehlen.

### Fotos bearbeiten

Ein Foto lässt sich in der App drehen, um es besser zu sehen; die Module arbeiten mit dem
gedrehten Foto, und die Drehung kann in Immich gespeichert werden. Fotos, die auf der Seite
liegen, findet ein Worker-Modul und listet sie gesammelt auf (auf Wunsch so gezeigt, wie sie
gedreht aussähen), um sie in einem Schritt in Immich zu drehen.

**Alben** von Immich lassen sich aus der Galerie füllen: Wähle Fotos mit beliebigen Filtern und in
beliebiger Reihenfolge (alle Videos einiger Jahre, älteste zuerst) und füge sie einem vorhandenen
oder neuen Album hinzu, in einem Schritt, der sich rückgängig machen lässt. Die Seite **Alben**
zeigt deine und die geteilten Alben; ein Album öffnet sich in der Galerie mit all ihren Filtern,
eigene lassen sich umbenennen oder löschen.

### Außerdem

Fotos, die ein **Partner** in Immich mit dir teilt, dienen ebenfalls als Vorschläge für deine, wenn
er die App auf demselben Server nutzt: als zeitliche Nachbarn, ähnliche Fotos und beim Abgleich der
Details. Sie werden nur gelesen, nie geändert.

Auch Fotos im **gesperrten Ordner** von Immich können mitmachen: einmal mit deinem Immich-Passwort
verbunden, öffnet sich der Ordner in der App mit deiner PIN; seine Fotos werden nur angezeigt und
verarbeitet, solange er offen ist. Jeder Punkt öffnet sich mit einem Klick in **Google Maps**
(Satellit oder Street View).

**Sicherungen** dessen, was du entschieden hast (die geschriebenen Orte und ihr Verlauf,
Markierungen, Gruppen, Einstellungen), entstehen jede Nacht in einem Ordner neben `compose.yaml`
und lassen sich jederzeit herunterladen.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/images/confirmed-by-details.webp" alt="Fotokarte: ähnliche Fotos desselben Ortes, zu 98 % sicher und durch übereinstimmende Details bestätigt, auf einer Satellitenkarte"></td>
    <td width="50%"><img src="docs/images/shared-details.webp" alt="Gemeinsame Details zweier Fotos einer Kirche, an einem sonnigen Tag und im Schnee, durch Linien verbunden"></td>
  </tr>
  <tr>
    <td>Ähnliche Fotos aus deiner eigenen Mediathek finden den Ort, und der Detailabgleich bestätigt ihn: ein Foto einer Uferstraße ohne GPS.</td>
    <td>Warum es sicher ist: die Details, die beide Fotos teilen, durch Linien verbunden – über Jahreszeiten und Kameras hinweg.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/several-modules.webp" alt="Ähnliche Fotos, GeoCLIP und zeitliche Nachbarn auf einer Satellitenkarte von Grenoble: Gebiete, die Route zwischen den Fotos davor und danach, eine Heatmap"></td>
    <td width="50%"><img src="docs/images/group.webp" alt="Eine Gruppe aus 52 Fotos einer Ansicht: 46 mit Standort liegen an einer Stelle, der Ort lässt sich den übrigen 6 zuweisen"></td>
  </tr>
  <tr>
    <td>Mehrere Module zugleich: das GeoCLIP-Gebiet, die Route zwischen den davor und danach aufgenommenen Fotos und die Heatmap der Orte in der Nähe.</td>
    <td>Gruppen: Fotos einer Ansicht finden sich von selbst; stimmen die Fotos mit Standort überein, bekommen die anderen den Ort in einem Schritt.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/gallery.webp" alt="Galerie mit der Filterleiste links: Fotos ohne Menschen, mit und ohne Standort, die Zeichen der Hinweise darauf, die aktiven Filter als Chips darüber, rechts die Zeitleiste"></td>
  </tr>
  <tr>
    <td colspan="2">Die Galerie: die Filter in einer Leiste nach Abschnitten, mit ohne / mit / nur für jede Markierung; aktive Filter sind Chips über den Fotos, rechts die Zeitleiste.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/map.webp" alt="Europakarte mit Foto-Clustern und derselben Filterleiste: Querformat-Fotos ohne Personen, rechts die Fotos im sichtbaren Bereich"></td>
  </tr>
  <tr>
    <td colspan="2">Die Karte nutzt dieselben Filter: hier Querformat-Fotos ohne Personen, daneben die Fotos des sichtbaren Bereichs.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/processing.webp" alt="Seite Status: der Server, die Mediathek, die Worker (einer mit Grafikkarte) und der Fortschritt jedes Moduls"></td>
  </tr>
  <tr>
    <td colspan="2">Status: die Mediathek und ihre Synchronisierung, die Worker und was sie tun, der Fortschritt jedes Moduls und eine Pause für die Hintergrundläufe.</td>
  </tr>
</table>

## Grundsätze

- **Nichts wird automatisch in Immich geschrieben.** Koordinaten werden erst gesendet, nachdem du
  einen Standort bestätigt hast, Alben ändern sich nur auf deinen Klick. Jede Änderung lässt sich
  rückgängig machen. Eines geht von selbst mit einem Standort mit: bei einem Foto, dessen Kamera
  keine Zeitzone gespeichert hat, sein Datum mit dem Versatz des Ortes, damit Immich weiter die
  Zeit der Kamera zeigt, statt sie zu verschieben.
- **Lokal zuerst.** Die Standardmodule laufen auf deiner eigenen Hardware. Module, die Bilder an
  Dienste Dritter senden, laufen nie automatisch — nur auf ausdrücklichen Wunsch, mit einem
  klaren Hinweis, was wohin gesendet wird.
- **Suche in einem Bildbereich.** Führt das ganze Bild in die Irre (zum Beispiel eine
  Menschenmenge vor einem Denkmal), wähle einen Teil des Bildes und führe die Erkennung nur
  darauf aus.
- **Markierung „Kein Standort sinnvoll“.** Markiere Fotos, bei denen ein Standort keinen Sinn
  ergibt, damit sie nie wieder in deiner Aufgabenliste auftauchen.

## Installation

Steward läuft mit Docker Compose neben deinem Immich-Server (Immich v3.x oder v4.x):

```sh
mkdir immich-steward && cd immich-steward
curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-steward/releases/latest/download/example.env
cp example.env .env      # STEWARD_IMMICH_URL, STEWARD_SECRET_KEY und DB_PASSWORD setzen
docker compose up -d
```

Die Images werden aus der GitHub Container Registry geladen (`ghcr.io/ivamic/immich-steward-core`,
`amd64` und `arm64`); sie lassen sich auch
[aus dem Quellcode bauen](docs/updating.md#building-the-images-from-source). Aktualisieren:
`docker compose pull && docker compose up -d`.

Öffne dann `http://<dein-server>:8780` und melde dich mit deinem Immich-Konto an.

GeoCLIP und ähnliche Fotos laufen in einem optionalen Worker-Container (2 bis 4 GB RAM, wenn
beide Modelle geladen sind): Setze `STEWARD_WORKER_TOKEN` in `.env` und starte mit
`docker compose --profile worker up -d`.
Worker können auch auf anderen Computern in deinem Netzwerk laufen: **Status → Gerät
hinzufügen** zeigt die Befehle zum Kopieren ([mehr](docs/workers.md#a-worker-on-another-computer)).

Die [Dokumentation](docs/README.md) (auf Englisch) erklärt alles Schritt für Schritt:
[Installation](docs/install.md), [Nutzung der App](docs/usage.md), [Worker](docs/workers.md),
[Konfiguration](docs/configuration.md), [Aktualisierung](docs/updating.md),
[Datenschutz](docs/privacy.md) und [Fehlerbehebung](docs/troubleshooting.md).

## Feedback und Mitwirken

- **Fehler** — eröffne ein [Issue](https://github.com/Ivamic/immich-steward/issues) mit den
  Versionen von Steward und Immich und den Schritten zum Nachstellen.
- **Ideen und Fragen** — starte einen Thread in
  [Discussions](https://github.com/Ivamic/immich-steward/discussions). Berichte, wie du die App
  nutzt und bei welchen Fotos sie scheitert, sind ebenfalls willkommen.
- **Deine Sprache** — die Oberfläche gibt es auf Englisch, Deutsch, Französisch, Italienisch und
  Russisch. Wenn du eine andere Sprache möchtest, eröffne ein [Issue](https://github.com/Ivamic/immich-steward/issues); Hilfe beim
  Prüfen der Übersetzung ist besonders willkommen.
- **Pull Requests** sind willkommen. Bei allem, was über eine kleine Korrektur hinausgeht,
  besprich es bitte zuerst in einem Issue oder einer Diskussion, damit deine Arbeit zum Projekt
  passt.
- **Sicherheitsprobleme** — bitte vertraulich melden, siehe [SECURITY.md](SECURITY.md).
- **Vertrauliches** — für alles, was du nicht öffentlich besprechen möchtest, schreib an
  [ivamic@proton.me](mailto:ivamic@proton.me). Fehler und Fragen gehören besser in Issues und Diskussionen:
  Die Antwort hilft dann auch anderen.

Schreib am besten auf Englisch; wenn das schwerfällt, geht auch Deutsch.

## Das Projekt unterstützen

Steward ist kostenlos und wird in der Freizeit entwickelt. Wenn es dir Stunden manueller
Verschlagwortung erspart hat, kannst du die Entwicklung mit einer Spende in Kryptowährung
unterstützen. Ein Stern für das Repository, Fehlermeldungen und das Weitererzählen helfen
ebenfalls.

| Währung | Netzwerk | Adresse |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT und andere Token | Ethereum und EVM-Netzwerke (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Prüfe vor dem Senden bitte das Netzwerk: Über ein anderes Netzwerk gesendete Beträge können
verloren gehen.

## Lizenz

Copyright (C) 2026 Ivamic.

[GNU Affero General Public License v3.0 oder später](LICENSE) (`AGPL-3.0-or-later`).

**Name und Logo.** Der Name „Steward for Immich“ und sein Logo stehen nicht unter der AGPL; alle
Rechte liegen beim Autor, Einzelheiten in der [englischen README](README.md#license). Du darfst
sie verwenden, um auf dieses Projekt zu verweisen. Forks und veränderte Versionen müssen einen
anderen Namen und ein anderes Logo verwenden.

## KI-Unterstützung

Dieses Projekt wird mit Hilfe von KI-Werkzeugen (Claude von Anthropic) entwickelt. Der gesamte
Code wird von einem menschlichen Autor geprüft und gepflegt.

## Hinweis

Dies ist ein unabhängiges Community-Projekt. Es steht in keiner Verbindung zum Projekt Immich
oder zu FUTO und wird von ihnen nicht unterstützt.
