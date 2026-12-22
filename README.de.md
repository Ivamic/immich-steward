<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Logo von Steward for Immich">
</p>

<h1 align="center">Steward for Immich</h1>

<p align="center">
  <b>Finde heraus, wo deine Fotos ohne GPS entstanden sind.</b><br>
  Steward schlägt den Ort vor, du bestätigst ihn, Immich bekommt den Standort.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-steward/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-steward?include_prereleases&sort=semver" alt="Release"></a>
  <a href="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-steward" alt="Lizenz: AGPL-3.0"></a>
</p>

<p align="center">
  <a href="#schnellstart">Schnellstart</a> · <a href="docs/README.md">Dokumentation</a> · <a href="CHANGELOG.md">Änderungen</a> · <a href="https://github.com/Ivamic/immich-steward/discussions">Diskussionen</a>
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Deutsch</b> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/images/confirmed-by-details.webp" alt="Fotokarte: ähnliche Fotos desselben Ortes, zu 98 % sicher und durch übereinstimmende Details bestätigt, auf einer Satellitenkarte">
</p>

> Dies ist eine mit Hilfe von KI erstellte Übersetzung der [englischen README](README.md);
> maßgeblich ist das englische Original. Die Dokumentation gibt es vorerst nur auf Englisch.
> Korrekturen der Übersetzung sind willkommen.

Gescannte Abzüge, alte Digitalkameras, Bilder aus Messengern: Sie alle landen ohne Standort in
[Immich](https://immich.app) und erscheinen nie auf der Karte. In Immich kannst du einen Ort
eintragen. Steward hilft dir herauszufinden, welcher Ort es war.

Steward ist eine selbst gehostete Begleit-App, die neben deinem Immich-Server läuft.

- **Mehrere Hinweise, eine Karte.** Kurz davor und danach aufgenommene Fotos, ähnliche Fotos deiner
  eigenen Mediathek, GPS-Tracks und ein neuronales Netz schlagen jeweils einen Ort vor. Du siehst
  alles zusammen.
- **Zeigt dir, warum.** Steward findet dasselbe Gebäude auf einem anderen deiner Fotos und zeichnet
  Linien zwischen den gemeinsamen Details.
- **Du entscheidest.** Kein Standort wird in Immich geschrieben, bevor du ihn bestätigst, und jeder
  geschriebene Standort lässt sich rückgängig machen.
  [Was in Immich geschrieben wird](docs/privacy.md#what-the-app-writes-to-immich)
- **Privat.** Deine Fotos werden nie an fremde Dienste gesendet: Die neuronalen Netze laufen auf
  deinen eigenen Computern. [Was deinen Server verlässt](docs/privacy.md)
- **Für große Archive gemacht.** Setze den Ort vieler Fotos auf einmal, mit Filtern, Gruppen
  derselben Ansicht und Tastenkürzeln.
- **Für die ganze Familie.** Alle melden sich mit ihrem eigenen Immich-Konto an und sehen ihre eigene
  Mediathek.

> [!NOTE]
> Steward ist eine frühe Version in aktiver Entwicklung. Rechne mit Fehlern und sichere deine
> Immich-Mediathek, bevor du Standorte hineinschreibst.

## Sieh, warum ein Vorschlag stimmt

<p align="center">
  <img src="docs/images/shared-details.webp" width="800" alt="Gemeinsame Details zweier Fotos einer Kirche, an einem sonnigen Tag und im Schnee, durch Linien verbunden">
</p>

Dieselbe Kirche, bei Sonne und im Schnee. Wenn hundert Details übereinstimmen, gilt der Vorschlag als
bestätigt. In der Familienmediathek des Autors lagen solche Vorschläge in 95 von 100 Fällen auf 1 km
genau richtig.

## Schnellstart

Du brauchst Docker mit Compose und Immich v3.x oder v4.x.

```sh
mkdir immich-steward && cd immich-steward
curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-steward/releases/latest/download/example.env
cp example.env .env
mkdir backups && sudo chown 1000:1000 backups
```

Setze drei Werte in `.env`:

| Einstellung | Wert |
|---|---|
| `STEWARD_IMMICH_URL` | die Adresse von Immich in deinem Netzwerk, z. B. `http://192.168.1.10:2283` (nicht `localhost`) |
| `STEWARD_SECRET_KEY` | die Ausgabe von `openssl rand -hex 32` |
| `DB_PASSWORD` | die Ausgabe von `openssl rand -hex 16` |

Dann starte die App:

```sh
docker compose up -d
```

Öffne `http://<dein-server>:8780` und melde dich mit deinem Immich-Konto an.

Vorschläge aus zeitlich nahen Fotos funktionieren sofort. Für die neuronalen Netze kommt der
optionale [Worker](docs/workers.md) dazu: auf demselben Server oder auf einem anderen Computer, mit
oder ohne Grafikkarte.

[Installation Schritt für Schritt](docs/install.md), auch für Portainer und Synology ·
[Aktualisieren](docs/updating.md) (von 0.5 oder älter: [ein Schritt von Hand](docs/updating.md#coming-from-05-or-older)) ·
[Fehlerbehebung](docs/troubleshooting.md)

## Wie der Ort gefunden wird

<p align="center">
  <img src="docs/images/time-neighbors-route.webp" alt="Fotokarte: die Route zwischen kurz davor und danach aufgenommenen Fotos, mit drei vorgeschlagenen Orten auf der Karte und in der Liste">
</p>

| Hinweis | So funktioniert er | Braucht einen Worker |
|---|---|---|
| **Zeitliche Nachbarn** | Kurz davor und danach aufgenommene Fotos mit Standort, mit der Route dazwischen | nein |
| **GPS-Tracks** *(Beta)* | Wo ein Logger, eine Uhr oder ein Telefon zu dieser Zeit war: GPX, TCX, KML, GeoJSON, Google-Zeitachse | nein |
| **Ähnliche Fotos** | Dieselbe Straße, dasselbe Haus oder dieselbe Ansicht in deiner Mediathek, auch zu einer anderen Jahreszeit | ja |
| **Detailabgleich** | Vergleicht ähnliche Fotos Punkt für Punkt, um den Ort zu bestätigen | ja; im Hintergrund nur mit Grafikkarte |
| **GeoCLIP** | Ein neuronales Netz schätzt den Ort, überall auf der Welt | ja |

Passt kein Hinweis? Suche nach einer Adresse oder setze den Punkt selbst auf die Karte.
[Mehr über Vorschläge](docs/usage.md#suggestions)

## Was die App noch kann

- **[Der Tag](docs/usage.md#the-day-on-the-map)** *(Beta)*: die Fotos all deiner Kameras auf einer
  Karte und einer Zeitskala, sodass das Telefon zeigt, wo die Kamera war. Berichtigt Kameras mit
  falsch gestellter Uhr.
- **[Gruppen](docs/usage.md#groups)**: Fotos einer Ansicht sammeln sich von selbst; setze den Ort für
  alle in einem Schritt.
- **[Karte](docs/usage.md#the-map)** und **[Galerie](docs/usage.md#the-gallery)** mit Filtern nach
  Ort, Menschen, Tieren, Kamera und mehr. Beide funktionieren auch auf dem Telefon.
- **[Straßenbilder](docs/usage.md#street-level-images)** *(Beta)* von Panoramax und Mapillary, um
  einen Punkt mit eigenen Augen zu prüfen.
- **[Alben](docs/usage.md#albums)**: fülle Immich-Alben aus jedem Filter.
  **[Gedrehte Fotos](docs/usage.md#turned-photos)**: finde und drehe sie.
- **[Fotos von Partnern](docs/usage.md#photos-of-partners)** und der
  **[gesperrte Ordner](docs/usage.md#the-locked-folder)** von Immich werden unterstützt.

<details>
<summary><b>Weitere Screenshots</b></summary>

**Mehrere Hinweise auf einmal:** das GeoCLIP-Gebiet, die Route zwischen den Fotos und eine Heatmap.
<img src="docs/images/several-modules.webp" alt="Ähnliche Fotos, GeoCLIP und zeitliche Nachbarn auf einer Satellitenkarte von Grenoble: Gebiete, die Route zwischen den Fotos davor und danach, eine Heatmap">

**Gruppen:** 46 Fotos einer Ansicht haben einen Standort, also lässt er sich für die übrigen 6 setzen.
<img src="docs/images/group.webp" alt="Eine Gruppe aus 52 Fotos einer Ansicht: 46 mit Standort liegen an einer Stelle, der Ort lässt sich den übrigen 6 zuweisen">

**Der Tag:** drei Kameras eines Tages auf einer Karte und einer Zeitskala.
<img src="docs/images/day.webp" alt="Der Tag auf der Karte: drei verknüpfte Kameras über einer Stadt, eine Zeitskala und die Fotos des Tages">

**Galerie** mit der Filterleiste.
<img src="docs/images/gallery.webp" alt="Galerie mit der Filterleiste links: Fotos ohne Menschen, mit und ohne Standort, die Zeichen der Hinweise darauf, die aktiven Filter als Chips darüber, rechts die Zeitleiste">

**Karte** der Fotos mit Standort.
<img src="docs/images/map.webp" alt="Europakarte mit Foto-Clustern und derselben Filterleiste: Querformat-Fotos ohne Personen, rechts die Fotos im sichtbaren Bereich">

**Status:** der Server, die Worker und der Fortschritt jedes Moduls.
<img src="docs/images/processing.webp" alt="Seite Status: der Server, die Mediathek, die Worker (einer mit Grafikkarte) und der Fortschritt jedes Moduls">

</details>

## Mitwirken

Einen Fehler gefunden? Eröffne ein [Issue](https://github.com/Ivamic/immich-steward/issues). Ideen,
Fragen und Fotos, bei denen die App scheitert, sind in den
[Discussions](https://github.com/Ivamic/immich-steward/discussions) willkommen. Auch das Prüfen einer
Übersetzung hilft sehr: Deutsch, Französisch und Italienisch wurden mit KI erstellt und noch nicht
von Muttersprachlern geprüft. Du möchtest eine andere Sprache? Eröffne ebenfalls ein Issue.

Schreib am besten auf Englisch; wenn das schwerfällt, geht auch Deutsch.

Wie du die App baust oder einen Pull Request schickst, steht in [CONTRIBUTING.md](CONTRIBUTING.md)
(auf Englisch). Sicherheitsprobleme melde bitte vertraulich, siehe [SECURITY.md](SECURITY.md).

## Das Projekt unterstützen

Steward ist kostenlos und wird in der Freizeit entwickelt. Ein Stern, eine Fehlermeldung oder eine
Empfehlung an Freunde hilft.

<details>
<summary>In Kryptowährung spenden</summary>

| Währung | Netzwerk | Adresse |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT und andere Token | Ethereum und EVM-Netzwerke (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Prüfe vor dem Senden bitte das Netzwerk: Über ein anderes Netzwerk gesendete Beträge können
verloren gehen.

</details>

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
