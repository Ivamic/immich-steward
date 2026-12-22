<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Logo di Steward for Immich">
</p>

<h1 align="center">Steward for Immich</h1>

<p align="center">
  Rimetti sulla mappa le tue foto senza GPS — più indizi indipendenti, una sola mappa, scegli tu.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-steward/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-steward?include_prereleases&sort=semver" alt="Versione"></a>
  <a href="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-steward" alt="Licenza: AGPL-3.0"></a>
  <img src="https://img.shields.io/badge/self--hosted-Docker%20Compose-2496ED?logo=docker&logoColor=white" alt="Self-hosted con Docker Compose">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <b>Italiano</b> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/images/time-neighbors-route.webp" alt="Scheda della foto: il tragitto tra le foto scattate poco prima e poco dopo, con tre luoghi suggeriti sulla mappa e nell'elenco">
</p>

> Questa è una traduzione, realizzata con l'aiuto dell'IA, del [README inglese](README.md), che
> resta il testo di riferimento. La documentazione e la parte per gli sviluppatori per ora sono
> solo in inglese. Le correzioni alla traduzione sono molto gradite.

> [!IMPORTANT]
> **Aggiornare alla 0.6 dalla 0.5 o precedente: un passo a mano, una volta sola.**
>
> **Perché.** Fino alla 0.5, `compose.yaml` indicava la versione esatta dell'app, quindi ogni
> aggiornamento richiedeva anche `git pull`. Dalla 0.6, `compose.yaml` segue la versione
> principale e legge tutte le impostazioni da `.env`: resta uguale, e ogni aggiornamento
> successivo è solo `docker compose pull` e `docker compose up -d`.
>
> **Come.** Nella cartella dell'app; il tuo `.env` e i tuoi dati restano come sono.
>
> Senza il worker:
>
> ```sh
> curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
> docker compose pull
> docker compose up -d
> ```
>
> Con il worker sul server:
>
> ```sh
> curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
> docker compose --profile worker pull
> docker compose --profile worker up -d
> ```
>
> Se `.env` ha una riga `STEWARD_VERSION=…`, toglila prima: terrebbe la versione vecchia. [Dettagli](docs/updating.md#coming-from-05-or-older) (in inglese).

> [!NOTE]
> **Dalla 0.15.1 il worker tiene una cache** di ciò che i modelli hanno trovato nelle tue foto (i
> loro punti e le mappe di persone e animali, non le foto): il confronto dei dettagli è più volte
> più veloce. Fino a 512 MB di memoria e 8 GB di disco nel volume dei modelli, mai più di un terzo
> dello spazio libero. Le foto della cartella bloccata non finiscono mai sul disco. Per spegnerla,
> metti in `.env` `STEWARD_WORKER_CACHE_DISK_MB=0` (il disco) e `STEWARD_WORKER_CACHE_MEMORY_MB=0`
> (la memoria). [Dettagli](docs/updating.md#the-cache-of-the-worker-from-0151) (in inglese).

> **Stato: in sviluppo attivo.** Una prima versione: la revisione delle foto senza posizione, i
> suggerimenti dalle foto vicine nel tempo, GeoCLIP e le foto simili della tua libreria
> funzionano già; gli altri moduli arriveranno. Aspettati bug e cambiamenti tra una versione e
> l'altra, e fai un backup della tua libreria Immich prima di scriverci delle posizioni.

Un'app di supporto self-hosted per [Immich](https://immich.app). Per ogni foto senza posizione, più
moduli — le foto scattate poco prima e poco dopo, la rete neurale GeoCLIP e le foto simili
dello stesso luogo nella tua libreria — suggeriscono dove è stata scattata, tutti su una sola
mappa. Scegli con un clic o un tasto, oppure imposti la posizione di molte foto in una volta.
In Immich non viene scritto nulla finché non lo fai tu, e ogni modifica si può annullare.

Caso tipico: un archivio fotografico di famiglia con stampe scansionate, vecchie fotocamere
digitali senza GPS o foto scaricate dalle app di messaggistica che hanno perso i metadati.

## L'idea

### Trovare il luogo

L'app unisce diversi **moduli di localizzazione** indipendenti. Ogni modulo propone uno o più
luoghi possibili, e tutte le proposte vengono mostrate insieme su una mappa, con un colore per
modulo e un numero secondo il loro rango. Tu le esamini, ne scegli una o metti un punto a mano.

Moduli disponibili:

- **Vicine nel tempo** — le foto scattate poco prima e poco dopo che hanno già una posizione. Il
  tragitto tra di esse è disegnato sulla mappa, colorato in base al tempo; le fotocamere con
  l'orologio sbagliato possono essere escluse, oppure si può tenere solo la fotocamera della
  foto.
- **GeoCLIP** *(worker facoltativo)* — geolocalizzazione delle immagini in tutto il mondo con una
  rete neurale, in locale sulla CPU del server o sulla GPU di un altro computer. Mostrato con la
  sua affidabilità, con un filtro della galleria per le stime affidabili. Può anche guardare solo
  una parte della foto: un edificio dietro la folla, un'insegna, una montagna all'orizzonte.
- **Foto simili** *(worker facoltativo)* — foto dello stesso luogo nella tua libreria, con una
  posizione: la stessa strada, casa, veduta o stanza, da un'altra angolazione o in un'altra
  stagione. Usa [MegaLoc](https://github.com/gmberton/MegaLoc), un modello fatto per riconoscere
  i luoghi; su una vera libreria di famiglia circa metà dei suoi suggerimenti sono giusti entro
  1 km, e più di otto su dieci di quelli affidabili. Quanto un suggerimento è affidabile dipende
  anche da quanto sono lontane tra loro le foto più simili. La ricerca tiene sempre conto delle
  posizioni che hai impostato nel frattempo.
- **Confronto dei dettagli** *(worker facoltativo)* — guarda più da vicino ciò che le foto
  simili hanno trovato: confronta la foto punto per punto con le più simili
  ([ALIKED](https://github.com/Shiaoming/ALIKED) e
  [LightGlue](https://github.com/cvg/LightGlue)). Un suggerimento la cui foto ha un centinaio
  di dettagli in comune con la tua è segnato come confermato e mostrato per primo: su una vera
  libreria di famiglia un suggerimento così era giusto entro 1 km 95 volte su 100. Un clic
  mostra le due foto affiancate, con linee tra i dettagli in comune.
  Persone e animali vengono lasciati fuori prima del confronto, perché la stessa persona o lo
  stesso cane su due foto non confermi un luogo.

Per controllare un luogo con i propri occhi, sotto la mappa si possono mostrare immagini
satellitari: Sentinel-2 di EOX (senza chiave), Esri World Imagery o MapTiler Satellite (con la
tua chiave). Sono tutte disattivate finché non ne attivi una.

**Immagini della strada** *(beta)*: foto della strada scattate da altri, da
[Panoramax](https://panoramax.fr) e [Mapillary](https://www.mapillary.com) (con il tuo token),
entro 100 m dal punto, in una striscia sotto la mappa. A loro vanno solo le coordinate del punto,
e solo dopo che hai attivato una fonte. Un worker le confronta con la tua foto: quelle che
mostrano la stessa scena vengono prima, con linee tra i dettagli in comune, e da esse l'app ricava
dove guardava la fotocamera, mostrato come un cono sulla mappa. La tua foto resta a casa.

**I gruppi** riuniscono da soli le foto di una stessa vista, con o senza posizione: quando le foto
con posizione stanno nello stesso punto, quel luogo si applica alle altre in un solo passo, dopo
averlo controllato sulla mappa. Un soggetto che ha cambiato posto negli anni si vede mese per mese,
un punto fuori posto salta all'occhio e i gruppi di uno stesso luogo si tengono insieme in una
cartella. Le foto senza indizi di luogo (un animale, un documento) si possono segnare perché non
suggeriscano nulla; l'app segna anche quelle simili ai tuoi segni e ne trova altre da guardare, in
base a una descrizione, con la ricerca intelligente di Immich.

La galleria mostra le foto per mese e per giorno e segna quelle con una risposta facile: una foto
con posizione scattata pochi minuti prima o dopo, una stima GeoCLIP affidabile, una foto simile
con posizione. I video si riproducono nella galleria e nella scheda della foto. Tutto funziona
anche sul telefono.

Due modalità, da cambiare nell'intestazione: **Visione**, per guardare la libreria — tutte le
foto, la scheda della foto in grande con una piccola mappa — e **Lavoro**, per trovare i luoghi.
Un modulo del worker trova una volta le persone e gli animali di ogni foto e video; la galleria
filtra per persone, animali e veicoli. I filtri sono in un pannello a sinistra, per sezioni,
ognuno con tre posizioni: *senza*, *con* o *solo*; gli insiemi di filtri si salvano con un nome. Le foto simili e il confronto dei dettagli guardano anche
i video, dalla loro copertina.

La pagina **Mappa** mostra le tue foto con posizione, contate per luogo sul server; da vicino i
luoghi mostrano una foto, e le foto inquadrate sono elencate accanto alla mappa.

**La giornata sulla mappa** *(beta)* mette le foto di tutte le fotocamere di un giorno su un'unica
ora: il telefono che ha registrato dove eri traccia il percorso, e le foto di una fotocamera senza
GPS vi ricevono un punto in base alla loro ora, messo con un tasto o trascinandole sulla mappa. Una
fotocamera con l'orologio sbagliato (rimasto sull'ora di casa, avanti di qualche minuto) si allinea
con uno spostamento del suo orologio, provato subito sulla mappa e su una scala del tempo; l'ora con
lo spostamento si può scrivere in Immich con un pulsante, con un'anteprima prima e l'annullamento
dopo. Una data o un luogo noti solo a grandi linee si possono segnare così, e allora non traggono
più in inganno nessun'altra foto; una data sbagliata si può correggere, con la precisione con cui
è nota.

**Tracce GPS** *(beta)*: i file di un logger, di un orologio, di un'app del telefono o di Google
Timeline (GPX, TCX, KML, GeoJSON, l'esportazione Timeline del telefono e il vecchio Takeout) vengono
letti sul tuo server, per il dispositivo che li ha registrati, senza alcun punto doppio. Nella
giornata una traccia appare come una corsia e una linea, e una foto senza posizione riceve il punto
della traccia alla sua ora; lo spostamento dell'orologio di una fotocamera si ricava dalla traccia
stessa. Le fotocamere portate con sé in un giorno si possono collegare al dispositivo per quel giorno. I
giorni di una traccia aprono la giornata, con le foto ancora da collocare. Una traccia con l'ora
sbagliata si sposta come l'orologio di una fotocamera.

**Le tue foto vicine** *(beta)*: le tue foto con una posizione vicino a un punto vengono confrontate
con la foto dettaglio per dettaglio su un worker, così uno scatto dello stesso posto da un altro
lato o in un'altra stagione viene trovato anche dove le foto simili lo mancano.

### Lavorare con le foto

Una foto può essere ruotata nell'app per vederla meglio; i moduli lavorano sulla foto ruotata, e
la rotazione può essere salvata in Immich. Le foto coricate su un lato le trova un modulo del
worker e le elenca insieme (a scelta come sarebbero raddrizzate), per ruotarle in Immich in un passo.

Gli **album** di Immich si possono riempire dalla galleria: scegli le foto con qualsiasi filtro e
in qualsiasi ordine (tutti i video di qualche anno, prima i più vecchi) e aggiungile a un album,
esistente o nuovo, in un solo passo che si può annullare. La pagina **Album** mostra i tuoi album e
quelli condivisi; un album si apre nella galleria con tutti i suoi filtri, e i tuoi si possono
rinominare o eliminare.

### Inoltre

Anche le foto che un **partner** condivide con te in Immich servono da suggerimenti per le tue, se
usa l'app sullo stesso server: come vicine nel tempo, foto simili e nel confronto dei dettagli.
Vengono solo lette, mai modificate.

Anche le foto nella **cartella bloccata** di Immich possono partecipare: collegata una volta con la
tua password di Immich, la cartella si apre nell'app con il tuo PIN; le sue foto sono mostrate ed
elaborate solo mentre è aperta. Ogni punto si apre con un clic in **Google Maps** (satellite o
Street View).

I **backup** di ciò che hai deciso (i luoghi scritti e la loro cronologia, i segni, i gruppi, le
impostazioni) si fanno ogni notte in una cartella accanto a `compose.yaml` e si possono scaricare
in qualsiasi momento.

## Screenshot

<table>
  <tr>
    <td width="50%"><img src="docs/images/confirmed-by-details.webp" alt="Scheda della foto: foto simili dello stesso luogo, affidabili al 98% e confermate dal confronto dei dettagli, su una mappa satellitare"></td>
    <td width="50%"><img src="docs/images/shared-details.webp" alt="Dettagli comuni a due foto della stessa chiesa, in una giornata di sole e sotto la neve, uniti da linee"></td>
  </tr>
  <tr>
    <td>Le foto simili della tua stessa libreria trovano il luogo, e il confronto dei dettagli lo conferma: una foto di un lungofiume senza GPS.</td>
    <td>Perché è sicuro: i dettagli che le due foto condividono, uniti da linee, tra stagioni e fotocamere diverse.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/several-modules.webp" alt="Foto simili, GeoCLIP e i vicini nel tempo su una mappa satellitare di Grenoble: delle zone, il tragitto tra le foto di prima e di dopo, una mappa di calore"></td>
    <td width="50%"><img src="docs/images/group.webp" alt="Un gruppo di 52 foto della stessa vista: 46 con una posizione stanno in un punto, e la posizione si può dare alle altre 6"></td>
  </tr>
  <tr>
    <td>Più moduli insieme: la zona di GeoCLIP, il tragitto tra le foto scattate prima e dopo e la mappa di calore dei luoghi vicini.</td>
    <td>I gruppi: le foto della stessa vista si raccolgono da sole; quando quelle con una posizione concordano, le altre la ricevono in un solo passo.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/gallery.webp" alt="Galleria con il pannello dei filtri a sinistra: foto senza persone, con e senza posizione, i segni dei suggerimenti sulle foto, i filtri attivi a pillola sopra, la linea del tempo a destra"></td>
  </tr>
  <tr>
    <td colspan="2">La galleria: i filtri in un pannello per sezioni, con senza / con / solo per ogni segno; i filtri attivi sono pillole sopra le foto, la linea del tempo è a destra.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/map.webp" alt="Mappa dell'Europa con gruppi di foto e lo stesso pannello dei filtri: foto orizzontali senza persone, a destra le foto in vista"></td>
  </tr>
  <tr>
    <td colspan="2">La mappa usa gli stessi filtri: qui le foto orizzontali senza persone, e accanto le foto dell'area in vista.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/processing.webp" alt="Pagina Stato: il server, la libreria, i worker (uno con scheda grafica) e l'avanzamento di ciascun modulo"></td>
  </tr>
  <tr>
    <td colspan="2">Stato: la libreria e la sua sincronizzazione, i worker e cosa fanno, l'avanzamento di ogni modulo, con una pausa per le elaborazioni in background.</td>
  </tr>
</table>

## Principi

- **Niente viene scritto in Immich automaticamente.** Le coordinate vengono inviate solo dopo che
  hai confermato una posizione, e gli album cambiano solo con un tuo clic. Ogni modifica si può
  annullare. Una cosa accompagna da sola una posizione: per una foto la cui fotocamera non ha
  salvato un fuso orario, la sua data con lo scarto del luogo, perché Immich continui a mostrare
  l'ora della fotocamera invece di spostarla.
- **Prima il locale.** I moduli predefiniti girano sul tuo hardware. I moduli che inviano
  immagini a servizi di terze parti non vengono mai eseguiti automaticamente — solo su richiesta
  esplicita, con un avviso chiaro su che cosa viene inviato e dove.
- **Ricerca su una zona.** Se l'immagine intera trae in inganno (per esempio una folla davanti a
  un monumento), seleziona una parte dell'immagine ed esegui il riconoscimento solo su di essa.
- **Contrassegno «Posizione non pertinente».** Segna le foto per cui una posizione non ha senso,
  così non compariranno mai più nel tuo elenco da fare.

## Installazione

Steward gira con Docker Compose accanto al tuo server Immich (Immich v3.x o v4.x):

```sh
mkdir immich-steward && cd immich-steward
curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-steward/releases/latest/download/example.env
cp example.env .env      # imposta STEWARD_IMMICH_URL, STEWARD_SECRET_KEY e DB_PASSWORD
docker compose up -d
```

Le immagini vengono scaricate da GitHub Container Registry (`ghcr.io/ivamic/immich-steward-core`,
`amd64` e `arm64`); si possono anche
[costruire dai sorgenti](docs/updating.md#building-the-images-from-source). Per aggiornare:
`docker compose pull && docker compose up -d`.

Poi apri `http://<il-tuo-server>:8780` e accedi con il tuo account Immich.

GeoCLIP e le foto simili girano in un container worker facoltativo (da 2 a 4 GB di RAM con
entrambi i modelli caricati): imposta `STEWARD_WORKER_TOKEN` in `.env` e avvia con
`docker compose --profile worker up -d`.
I worker possono girare anche su altri computer della tua rete: **Stato → Aggiungi un
dispositivo** mostra i comandi da copiare ([altro](docs/workers.md#a-worker-on-another-computer)).

La [documentazione](docs/README.md) (in inglese) spiega tutto passo per passo:
[installazione](docs/install.md), [uso dell'app](docs/usage.md), [worker](docs/workers.md),
[configurazione](docs/configuration.md), [aggiornamento](docs/updating.md),
[privacy](docs/privacy.md) e [risoluzione dei problemi](docs/troubleshooting.md).

## Segnalazioni e contributi

- **Bug** — apri una [issue](https://github.com/Ivamic/immich-steward/issues) con le versioni di
  Steward e di Immich e i passi per riprodurre il problema.
- **Idee e domande** — apri una discussione in
  [Discussions](https://github.com/Ivamic/immich-steward/discussions). Sono benvenuti anche i
  racconti di come usi l'app e delle foto su cui sbaglia.
- **La tua lingua** — l'interfaccia è disponibile in inglese, tedesco, francese, italiano e russo.
  Se vuoi un'altra lingua, apri una [issue](https://github.com/Ivamic/immich-steward/issues); è particolarmente gradito un aiuto
  nella revisione della traduzione.
- **Le pull request** sono benvenute. Per tutto ciò che va oltre una piccola correzione,
  parlane prima in una issue o in una discussione, così il tuo lavoro si accorda con il
  progetto.
- **Problemi di sicurezza** — segnalali in privato, vedi [SECURITY.md](SECURITY.md).
- **Questioni private** — per tutto ciò che preferisci non discutere in pubblico, scrivi a
  [ivamic@proton.me](mailto:ivamic@proton.me). Per bug e domande sono meglio le issue e le discussioni:
  la risposta aiuta anche gli altri.

Scrivi preferibilmente in inglese; se è difficile, va bene anche l'italiano.

## Sostieni il progetto

Steward è gratuito e sviluppato nel tempo libero. Se ti ha risparmiato ore di catalogazione a
mano, puoi sostenerne lo sviluppo con una donazione in criptovaluta. Anche una stella al
repository, le segnalazioni di bug e il passaparola aiutano.

| Valuta | Rete | Indirizzo |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT e altri token | Ethereum e reti EVM (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Controlla bene la rete prima dell'invio: i fondi inviati su un'altra rete possono andare persi.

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
