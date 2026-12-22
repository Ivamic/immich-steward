<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Logo di Steward for Immich">
</p>

<h1 align="center">Steward for Immich</h1>

<p align="center">
  <b>Scopri dove sono state scattate le tue foto senza GPS.</b><br>
  Steward suggerisce il luogo, tu lo confermi, Immich riceve la posizione.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-steward/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-steward?include_prereleases&sort=semver" alt="Versione"></a>
  <a href="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-steward" alt="Licenza: AGPL-3.0"></a>
</p>

<p align="center">
  <a href="#avvio-rapido">Avvio rapido</a> · <a href="docs/README.md">Documentazione</a> · <a href="CHANGELOG.md">Novità</a> · <a href="https://github.com/Ivamic/immich-steward/discussions">Discussioni</a>
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <b>Italiano</b> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/images/confirmed-by-details.webp" alt="Scheda della foto: foto simili dello stesso luogo, affidabili al 98% e confermate dal confronto dei dettagli, su una mappa satellitare">
</p>

> Questa è una traduzione, realizzata con l'aiuto dell'IA, del [README inglese](README.md), che
> resta il testo di riferimento. La documentazione per ora è solo in inglese. Le correzioni alla
> traduzione sono molto gradite.

Stampe scansionate, vecchie fotocamere digitali, immagini salvate dalle app di messaggistica: finiscono
tutte in [Immich](https://immich.app) senza posizione e non compaiono mai sulla mappa. Immich ti
permette di inserire un luogo. Steward ti aiuta a scoprire quale fosse.

È un'app complementare self-hosted, che gira accanto al tuo server Immich.

- **Più indizi, una sola mappa.** Le foto scattate poco prima e poco dopo, le foto simili della tua
  libreria, le tracce GPS e una rete neurale suggeriscono ciascuna un luogo. Vedi tutto insieme.
- **Ti mostra perché.** Steward trova lo stesso edificio in un'altra tua foto e traccia linee tra i
  dettagli in comune.
- **Decidi tu.** Nessuna posizione viene scritta in Immich finché non la confermi, e ogni posizione
  scritta si può annullare.
  [Che cosa viene scritto in Immich](docs/privacy.md#what-the-app-writes-to-immich)
- **Privato.** Le tue foto non vengono mai inviate a servizi esterni: le reti neurali girano sui tuoi
  computer. [Che cosa esce dal tuo server](docs/privacy.md)
- **Pensato per i grandi archivi.** Imposta il luogo di molte foto insieme, con filtri, gruppi della
  stessa vista e scorciatoie da tastiera.
- **Per tutta la famiglia.** Ognuno accede con il proprio account Immich e vede la propria libreria.

> [!NOTE]
> Steward è una versione iniziale in pieno sviluppo. Aspettati qualche bug e tieni un backup della
> tua libreria Immich prima di scriverci le posizioni.

## Guarda perché un suggerimento è giusto

<p align="center">
  <img src="docs/images/shared-details.webp" width="800" alt="Dettagli comuni a due foto della stessa chiesa, in una giornata di sole e sotto la neve, uniti da linee">
</p>

La stessa chiesa, con il sole e con la neve. Quando cento dettagli coincidono, il suggerimento viene
segnato come confermato. Nella libreria di famiglia dell'autore questi suggerimenti erano giusti entro
1 km 95 volte su 100.

## Avvio rapido

Ti servono Docker con Compose e Immich v3.x o v4.x.

```sh
mkdir immich-steward && cd immich-steward
curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-steward/releases/latest/download/example.env
cp example.env .env
mkdir backups && sudo chown 1000:1000 backups
```

Imposta tre valori in `.env`:

| Impostazione | Valore |
|---|---|
| `STEWARD_IMMICH_URL` | l'indirizzo di Immich nella tua rete, ad es. `http://192.168.1.10:2283` (non `localhost`) |
| `STEWARD_SECRET_KEY` | il risultato di `openssl rand -hex 32` |
| `DB_PASSWORD` | il risultato di `openssl rand -hex 16` |

Poi avvia l'app:

```sh
docker compose up -d
```

Apri `http://<il-tuo-server>:8780` e accedi con il tuo account Immich.

I suggerimenti dalle foto vicine nel tempo funzionano subito. Per le reti neurali aggiungi il
[worker](docs/workers.md) facoltativo: sullo stesso server o su un altro computer, con o senza scheda
grafica.

[Installazione passo per passo](docs/install.md), anche per Portainer e Synology ·
[Aggiornamento](docs/updating.md) (dalla 0.5 o precedente: [un passaggio manuale](docs/updating.md#coming-from-05-or-older)) ·
[Risoluzione dei problemi](docs/troubleshooting.md)

## Come trova il luogo

<p align="center">
  <img src="docs/images/time-neighbors-route.webp" alt="Scheda della foto: il tragitto tra le foto scattate poco prima e poco dopo, con tre luoghi suggeriti sulla mappa e nell'elenco">
</p>

| Indizio | Come funziona | Serve un worker |
|---|---|---|
| **Vicine nel tempo** | Le foto con una posizione scattate poco prima e poco dopo, con il tragitto tra loro | no |
| **Tracce GPS** *(beta)* | Dov'era in quel momento un registratore, un orologio o un telefono: GPX, TCX, KML, GeoJSON, Google Timeline | no |
| **Foto simili** | La stessa via, casa o vista altrove nella tua libreria, anche in un'altra stagione | sì |
| **Confronto dei dettagli** | Confronta le foto simili punto per punto per confermare il luogo | sì; in background solo con una scheda grafica |
| **GeoCLIP** | Una rete neurale indovina il luogo, in tutto il mondo | sì |

Nessun indizio va bene? Cerca un indirizzo o metti tu il punto sulla mappa.
[Altro sui suggerimenti](docs/usage.md#suggestions)

## Che cos'altro sa fare

- **[Il Giorno](docs/usage.md#the-day-on-the-map)** *(beta)*: le foto di tutte le tue fotocamere su una
  mappa e una scala del tempo, così il telefono mostra dov'era la fotocamera. Corregge le fotocamere
  con l'orologio sbagliato.
- **[Gruppi](docs/usage.md#groups)**: le foto di una stessa vista si raccolgono da sole; imposta il
  luogo di tutte in un passaggio.
- **[Mappa](docs/usage.md#the-map)** e **[galleria](docs/usage.md#the-gallery)** con filtri per luogo,
  persone, animali, fotocamera e altro. Entrambe funzionano anche sul telefono.
- **[Immagini delle strade](docs/usage.md#street-level-images)** *(beta)* da Panoramax e Mapillary, per
  controllare un punto a occhio.
- **[Album](docs/usage.md#albums)**: riempi gli album di Immich a partire da qualsiasi filtro.
  **[Foto ruotate](docs/usage.md#turned-photos)**: trovale e raddrizzale.
- **[Le foto dei partner](docs/usage.md#photos-of-partners)** e la
  **[cartella bloccata](docs/usage.md#the-locked-folder)** di Immich sono supportate.

<details>
<summary><b>Altri screenshot</b></summary>

**Più indizi insieme:** l'area di GeoCLIP, il tragitto tra le foto e una mappa di calore.
<img src="docs/images/several-modules.webp" alt="Foto simili, GeoCLIP e i vicini nel tempo su una mappa satellitare di Grenoble: delle zone, il tragitto tra le foto di prima e di dopo, una mappa di calore">

**Gruppi:** 46 foto di una vista hanno una posizione, quindi si può dare alle altre 6.
<img src="docs/images/group.webp" alt="Un gruppo di 52 foto della stessa vista: 46 con una posizione stanno in un punto, e la posizione si può dare alle altre 6">

**Il Giorno:** tre fotocamere di un giorno su una mappa e una scala del tempo.
<img src="docs/images/day.webp" alt="Il Giorno sulla mappa: tre fotocamere collegate sopra una città, una scala del tempo e le foto del giorno">

**Galleria** con il pannello dei filtri.
<img src="docs/images/gallery.webp" alt="Galleria con il pannello dei filtri a sinistra: foto senza persone, con e senza posizione, i segni dei suggerimenti sulle foto, i filtri attivi a pillola sopra, la linea del tempo a destra">

**Mappa** delle foto con una posizione.
<img src="docs/images/map.webp" alt="Mappa dell'Europa con gruppi di foto e lo stesso pannello dei filtri: foto orizzontali senza persone, a destra le foto in vista">

**Stato:** il server, i worker e l'avanzamento di ciascun modulo.
<img src="docs/images/processing.webp" alt="Pagina Stato: il server, la libreria, i worker (uno con scheda grafica) e l'avanzamento di ciascun modulo">

</details>

## Contribuire

Hai trovato un bug? Apri una [issue](https://github.com/Ivamic/immich-steward/issues). Idee, domande e
foto su cui l'app sbaglia sono benvenute nelle
[Discussions](https://github.com/Ivamic/immich-steward/discussions). Anche rivedere una traduzione
aiuta molto: tedesco, francese e italiano sono stati fatti con l'IA e nessun madrelingua li ha ancora
rivisti. Vuoi un'altra lingua? Apri anche in questo caso una issue.

Scrivi preferibilmente in inglese; se è difficile, va bene anche l'italiano.

Per compilare l'app o inviare una pull request vedi [CONTRIBUTING.md](CONTRIBUTING.md) (in inglese).
Segnala i problemi di sicurezza in privato, come descritto in [SECURITY.md](SECURITY.md).

## Sostieni il progetto

Steward è gratuito e sviluppato nel tempo libero. Una stella, una segnalazione di bug o una parola a un
amico aiutano.

<details>
<summary>Dona in criptovaluta</summary>

| Valuta | Rete | Indirizzo |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT e altri token | Ethereum e reti EVM (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Controlla bene la rete prima dell'invio: i fondi inviati su un'altra rete possono andare persi.

</details>

## Licenza

Copyright (C) 2026 Ivamic.

[GNU Affero General Public License v3.0 o successiva](LICENSE) (`AGPL-3.0-or-later`).

**Nome e logo.** Il nome «Steward for Immich» e il suo logo non sono concessi in licenza con
l'AGPL; tutti i diritti sono riservati all'autore, dettagli nel [README inglese](README.md#license).
Puoi usarli per fare riferimento a questo progetto. I fork e le versioni modificate devono usare
un altro nome e un altro logo.

## Assistenza dell'IA

Questo progetto è sviluppato con l'aiuto di strumenti di IA (Claude di Anthropic). Tutto il
codice è revisionato e mantenuto da un autore umano.

## Avvertenza

Questo è un progetto indipendente della comunità. Non è affiliato al progetto Immich o a FUTO,
né approvato da loro.
