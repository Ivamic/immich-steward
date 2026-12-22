<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Steward for Immich logo">
</p>

<h1 align="center">Steward for Immich</h1>

<p align="center">
  Put your photos without GPS back on the map — several independent clues, one map, your pick.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-steward/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-steward?include_prereleases&sort=semver" alt="Release"></a>
  <a href="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-steward" alt="License: AGPL-3.0"></a>
  <img src="https://img.shields.io/badge/self--hosted-Docker%20Compose-2496ED?logo=docker&logoColor=white" alt="Self-hosted with Docker Compose">
</p>

<p align="center">
  <b>English</b> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/images/time-neighbors-route.webp" alt="Photo card: the route between photos taken shortly before and after, with three suggested locations on the map and in the list">
</p>

> [!IMPORTANT]
> **Updating to 0.6 from 0.5 or older: one manual step, once.**
>
> **Why.** Up to 0.5, `compose.yaml` named the exact version of the app, so every update
> also needed `git pull`. From 0.6 on, `compose.yaml` follows the major version and reads all
> settings from `.env`: it stays the same, and every later update is just `docker compose pull`
> and `docker compose up -d`.
>
> **How.** In the folder of the app; your `.env` and your data stay as they are.
>
> Without the worker:
>
> ```sh
> curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
> docker compose pull
> docker compose up -d
> ```
>
> With the worker on the server:
>
> ```sh
> curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
> docker compose --profile worker pull
> docker compose --profile worker up -d
> ```
>
> If `.env` has a line `STEWARD_VERSION=…`, remove it first: it would keep the old version. [Details](docs/updating.md#coming-from-05-or-older).

> [!NOTE]
> **From 0.15.1 the worker keeps a cache** of what the models found in your photos (their points
> and maps of people and animals, no photos), so that matching details runs several times faster:
> up to 512 MB of memory and 8 GB of disk in the models volume, never more than a third of its free
> space. The photos of the locked folder never reach the disk. To turn it off, set
> `STEWARD_WORKER_CACHE_DISK_MB=0` (the disk) and `STEWARD_WORKER_CACHE_MEMORY_MB=0` (the memory)
> in `.env`. [Details](docs/updating.md#the-cache-of-the-worker-from-0151).

> **Status: under active development.** An early version: reviewing photos without a location,
> suggestions from photos taken close in time, GeoCLIP and similar photos of your own library
> already work; the other modules are still to come. Expect bugs and changes between versions, and keep a backup of your Immich
> library before writing locations to it.

A self-hosted companion app for [Immich](https://immich.app). For each photo without a location,
several modules — photos taken close in time, the GeoCLIP neural network and similar photos
of the same place in your own library — suggest where it was taken, all on one map. You pick
one with a click or a key, or set the place of many photos at once. Nothing is written to
Immich until you do, and every change can be undone.

Typical use case: a family photo archive with scanned prints, old digital cameras
without GPS, or messenger downloads that lost their metadata.

## Idea

### Finding the location

The app combines several independent **location detection modules**. Each module
proposes one or more candidate locations, and all candidates are shown together on a
map, color-coded by module and numbered by rank. You review them, pick one, or place a
point manually.

Available modules:

- **Time neighbors** — photos taken shortly before and after that already have a location. The
  route between them is drawn on the map, colored by time; cameras with a wrong clock can be
  excluded, or only the photo's own camera kept.
- **GeoCLIP** *(optional worker)* — worldwide image geolocation by a neural network, running
  locally on the server CPU or on a GPU of another computer. Shown by confidence, with a gallery
  filter for its confident guesses. It can also look at a part of the photo only: a building
  behind a crowd, a sign, a mountain on the horizon.
- **Similar photos** *(optional worker)* — photos of the same place in your own library, with a
  location: the same street, house, view or room, from another angle or in another season. Uses
  [MegaLoc](https://github.com/gmberton/MegaLoc), a model made for recognizing places; on a real
  family library, about half of its suggestions are right within 1 km, and more than eight
  out of ten of its confident ones. How sure a suggestion is also depends on how far apart the
  most similar photos lie. The search always includes the locations you have set since. Videos
  take part too, by their cover frame.
- **Matching details** *(optional worker)* — looks closer at what similar photos found: it
  compares the photo with the most similar ones point by point
  ([ALIKED](https://github.com/Shiaoming/ALIKED) and
  [LightGlue](https://github.com/cvg/LightGlue)). A suggestion whose photo shares a hundred
  details with yours is marked as confirmed and shown first: on a real family library such a
  suggestion was right within 1 km 95 times out of 100. A click shows the two photos side by
  side, with lines between the details they share.
  People and animals are left out before the comparison, so that the same person or dog on two
  photos does not confirm a place.

To check a place by eye, satellite imagery can be shown under the map: Sentinel-2 by EOX
(no key), Esri World Imagery or MapTiler Satellite (with your own key). All of them are off
until you switch one on.

**Street-level images** *(beta)*: photos of the street taken by other people, from
[Panoramax](https://panoramax.fr) and [Mapillary](https://www.mapillary.com) (with your own
token), within 100 m of the point, in a strip under the map. Only the coordinates of the point go
to them, and only once you switch a source on. A worker compares them with your photo: the ones
that show the very same scene go first, with lines between the details they share, and from them
the app tells which way the camera looked, shown as a cone on the map. Your photo stays at home.

**Groups** gather the photos of one view by themselves, with a location or without: when the photos
with a location agree on a spot, the place can be set on the others in one step, after a look at
the map. A subject that moved over the years shows month by month, a spot that does not fit stands
out, and groups of one place can be kept together in a folder. Photos that tell nothing of the place
(a pet, a document) can be marked, so that they suggest nothing; the app marks those alike your
marks too, and finds more to look at, by a description through the smart search of Immich.

The gallery shows your photos by month and day and marks the ones with an easy answer: a photo
with a location taken minutes before or after, a confident GeoCLIP guess, a similar photo with a
location. Videos play in the gallery and in the photo card. Everything works on a phone too.

Two modes, switched in the header: **View**, to look at the library — all the photos, the photo
card large with a small map — and **Work**, to find places. A worker module finds the people and
animals in every photo and video once; the gallery
filters by people, animals and vehicles. The filters are in a panel on the left, in sections, each
with three states: *without*, *with* or *only*; sets of filters are kept under a name.

The **Map** page shows your photos with a location, counted by place on the server; close up the
places show a photo, and the photos in view are listed beside the map.

**The Day on the map** *(beta)* lays the photos of every camera of one day on one time: the phone
that recorded where you were draws the way, and the photos of a camera without GPS that went with it
get a point on it by their time, set with a key or by dragging them onto the map. Who was together
is linked for the day, so people who walked apart keep to their own ways, and a day partly
together and partly apart is placed in two steps. A camera whose clock was off (still
on the time of home, a few minutes fast) is lined up by a shift of its clock, tried at once on the
map and on a time scale; the time with the shift can be written to Immich by a button, with a look
first and undo after. A date or a place known only roughly can be marked so, and then misleads no
other photo; a wrong date can be set right, as exactly as it is known.

**GPS tracks** *(beta)*: files of a logger, a watch, a phone app or Google Timeline (GPX, TCX, KML,
GeoJSON, the Timeline export of the phone and the older Takeout) are read on your server, by the
device that recorded them, with no point loaded twice. On the Day a track shows as a lane and a line,
and a photo without a location gets the point of the track at its time; the shift of a camera's
clock is found from the track itself. The cameras you carried that day are linked with the track
for the day. The days of a track open the Day, with the photos still to place. A track whose time
is off is shifted as the clock of a camera.

**Your photos nearby** *(beta)*: your own photos with a location near a point are compared with the
photo detail by detail on a worker, so that a shot of the same spot from another side or in
another season is found even where similar photos miss it.

### Working with photos

A photo can be rotated in the app for a better look, the modules run on it rotated, and the
rotation can be saved to Immich. Photos lying on their side are found by a worker module and
listed together (with a look at how they would be turned), to turn in Immich in one step.

**Albums** of Immich can be filled from the gallery: choose photos with any filter and in either
order (all the videos of a few years, oldest first), and put them into an album, an existing one
or a new one, in one step that can be undone. The **Albums** page lists your albums and the shared
ones; an album opens in the gallery with all its filters, and your own can be renamed or deleted.

### Also

Photos that a **partner** shares with you in Immich are suggestions for yours too, when they use
the app on the same server: as time neighbors, similar photos and in the matching of details.
They are only read, never changed.

Photos in the **locked folder** of Immich can take part too: connected once with your Immich
password, the folder opens in the app with your PIN code; its photos are shown and processed only
while it is open. Any point opens in **Google Maps** (satellite or Street View) with a click.

**Backups** of what you decided (the locations written and their history, marks, groups,
settings) are made every night into a folder next to `compose.yaml`, and can be downloaded at any
time.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/images/confirmed-by-details.webp" alt="Photo card: similar photos of the same place, 98% confident and confirmed by matching details, on a satellite map"></td>
    <td width="50%"><img src="docs/images/shared-details.webp" alt="Shared details of two photos of one church, on a sunny day and in snow, joined by lines"></td>
  </tr>
  <tr>
    <td>Similar photos of your own library find the place, and matching details confirms it: a river embankment photographed without GPS.</td>
    <td>Why it is sure: the details both photos share, joined by lines, across seasons and cameras.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/several-modules.webp" alt="Similar photos, GeoCLIP and time neighbors on one satellite map of Grenoble: areas, the route between photos before and after, a heat map"></td>
    <td width="50%"><img src="docs/images/group.webp" alt="A group of 52 photos of one view: 46 with a location lie in one spot, and the place can be set on the other 6"></td>
  </tr>
  <tr>
    <td>Several modules at once: the GeoCLIP area, the route between the photos taken before and after, and the heat map of places nearby.</td>
    <td>Groups: photos of one view gathered by themselves; when those with a location agree, the place is set on the others in one step.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/gallery.webp" alt="Gallery with the filter panel on the left: photos without people, with and without a location, the marks of the hints on them, the filters on as chips above, the timeline on the right"></td>
  </tr>
  <tr>
    <td colspan="2">The gallery: the filters in a panel by sections, with without / with / only for each mark; the filters on are chips above the photos, the timeline is on the right.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/map.webp" alt="Map of Europe with clusters of photos and the same filter panel: landscape photos without people, the photos in view on the right"></td>
  </tr>
  <tr>
    <td colspan="2">The map takes the same filters: here landscape photos without people, and the photos of the area in view beside it.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/day.webp" alt="The Day on the map: the ways of three linked cameras over a city on a satellite map, a time scale with a lane per camera and their clock shifts, the photos of the day beside the map, and street-level images matching the chosen photo"></td>
  </tr>
  <tr>
    <td colspan="2">The Day: the photos of every camera of a day on one time. Three cameras that went together are linked, their clocks set three hours back; a photo without GPS gets a point on their way, and street-level images of the spot confirm it.</td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/processing.webp" alt="Status page: the server, the library, the workers (one with a graphics card) and the progress of each module"></td>
  </tr>
  <tr>
    <td colspan="2">Status: the library and its sync, the workers and what they do, the progress of each module, with a pause for the background runs.</td>
  </tr>
</table>

## Principles

- **Nothing is written to Immich automatically.** Coordinates are sent only after you
  confirm a location, albums change only on your click. Every change can be undone. One thing
  goes with a location by itself: for a photo whose camera stored no time zone, its date with the
  offset of the place, so that Immich keeps showing the time of the camera instead of moving it.
- **Local first.** Default modules run on your own hardware. Modules that send images
  to third-party services are never run automatically — only on an explicit request,
  with a clear warning about what is sent and where.
- **Region-based search.** If the whole picture is misleading (for example, a crowd in front
  of a monument), select a part of the image and run detection on that region only.
- **"Not applicable" flag.** Mark photos where a location makes no sense, so they never
  show up in your to-do list again.

## Installation

Steward runs with Docker Compose next to your Immich server (Immich v3.x or v4.x):

```sh
mkdir immich-steward && cd immich-steward
curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-steward/releases/latest/download/example.env
cp example.env .env      # set STEWARD_IMMICH_URL, STEWARD_SECRET_KEY and DB_PASSWORD
docker compose up -d
```

The images are pulled from GitHub Container Registry (`ghcr.io/ivamic/immich-steward-core`,
`amd64` and `arm64`); they can also be
[built from source](docs/updating.md#building-the-images-from-source). Updating is
`docker compose pull && docker compose up -d`.

Then open `http://<your-server>:8780` and sign in with your Immich account.

GeoCLIP and similar photos run in an optional worker container (2 to 4 GB of RAM with both
models loaded): set `STEWARD_WORKER_TOKEN` in `.env` and start with
`docker compose --profile worker up -d`.
Workers can also run on other computers in your network: **Status → Add a device** shows
the commands to copy ([more](docs/workers.md#a-worker-on-another-computer)).

The [documentation](docs/README.md) explains it all step by step:
[installation](docs/install.md), [using the app](docs/usage.md), [workers](docs/workers.md),
[configuration](docs/configuration.md), [updating](docs/updating.md),
[privacy](docs/privacy.md) and [troubleshooting](docs/troubleshooting.md).

## Architecture

- Backend: Python (FastAPI), PostgreSQL with pgvector.
- Runs with Docker Compose next to your Immich server.
- ML modules run in workers: separate processes that take jobs from the core over HTTP, on the
  server CPU or on another computer with a GPU. Workers never see an Immich API key: the core
  gives them the photos.
- Web UI: timeline gallery with filters, photo view with a map, keyboard-driven review.
- UI in English, German, French, Italian and Russian.

## Development

Repository layout:

| Path | Contents |
|---|---|
| `core/` | Core service: Python package `steward` (FastAPI), Alembic migrations, tests |
| `worker/` | Worker: Python package `steward_worker` that runs ML location modules (GeoCLIP, similar photos) |
| `frontend/` | Web UI: SvelteKit single-page app; translations in `frontend/messages/` |
| `docker/` | Dockerfiles of the core image (with the built web UI) and of the worker image (CPU); `.github/workflows/release.yml` publishes them for every version tag |
| `compose.yaml` | Core service, PostgreSQL with pgvector, optional worker (profile `worker`); attached to every release |
| `compose.build.yaml` | Builds the images from this source instead of pulling them |
| `docs/` | User documentation, starting at [docs/README.md](docs/README.md) |

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 24 with pnpm, Docker.
Run all commands from the repository root unless stated otherwise.

```sh
cp .env.example .env            # then set DB_PASSWORD and STEWARD_DATABASE_URL

# Database only, exposed on localhost
docker compose -f compose.yaml -f compose.dev.yaml up -d db

# Core service on http://127.0.0.1:8080
uv sync
uv run alembic -c core/alembic.ini upgrade head
uv run python -m steward --reload

# Web UI dev server on http://localhost:5173 (proxies /api to the core)
cd frontend && pnpm install && pnpm dev

# Optional: a worker with GeoCLIP and similar photos (PyTorch for the CPU; --extra cuda for an
# NVIDIA GPU). The core needs the same STEWARD_WORKER_TOKEN in .env.
uv sync --all-packages --extra geoclip --extra similar --extra details --extra orientation --extra street --extra cpu
STEWARD_WORKER_TOKEN=... uv run python -m steward_worker --core http://127.0.0.1:8080 --modules similar,geoclip
```

Checks (the same as in CI):

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd frontend && pnpm check && pnpm lint && pnpm test && pnpm check:licenses
```

Database integration tests run when `STEWARD_TEST_DATABASE_URL` is set.

Full stack in Docker (UI on http://localhost:8780 by default):

```sh
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

### Translations

UI strings live in `frontend/messages/<locale>.json`; English (`en.json`) is the source.
A new string must be added to every locale file at once — a test checks that all locales
have the same keys and placeholders.

The German, French and Italian translations were made with the help of AI and have not been
reviewed by native speakers yet. Corrections are very welcome: open a pull request against the
locale file or an issue with the wrong wording.

The README is translated too (`README.<locale>.md`), without the development sections. The
English README is the reference: a translation is outdated when `README.md` was changed in a
later commit than the translation.

## Feedback and contributing

- **Bugs** — open an [issue](https://github.com/Ivamic/immich-steward/issues) with the versions
  of Steward and Immich and the steps to reproduce.
- **Ideas and questions** — start a thread in
  [Discussions](https://github.com/Ivamic/immich-steward/discussions). Stories of how you use the
  app and which photos it fails on are welcome too.
- **Your language** — the interface is in English, German, French, Italian and Russian. If you
  would like another language, open an [issue](https://github.com/Ivamic/immich-steward/issues); help with checking the translation
  is especially welcome.
- **Pull requests** are welcome. For anything bigger than a small fix, please discuss it in an
  issue or a discussion first, so that your work fits the project.
- **Security issues** — please report them privately, see [SECURITY.md](SECURITY.md).
- **Private matters** — for anything you'd rather not discuss in public, write to
  [ivamic@proton.me](mailto:ivamic@proton.me). Bugs and questions are better in issues and discussions:
  the answer helps others too.

## Support the project

Steward is free and developed in spare time. If it saved you hours of manual tagging,
you can support its development with a donation in cryptocurrency. Starring the repository,
reporting bugs and sharing the project help too.

| Currency | Network | Address |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT and other tokens | Ethereum and EVM networks (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Please double-check the network before sending: funds sent over a different network may be lost.

## License

Copyright (C) 2026 Ivamic.

[GNU Affero General Public License v3.0 or later](LICENSE) (`AGPL-3.0-or-later`).

**Name and logo.** The name "Steward for Immich" and its logo (`docs/images/logo.svg`,
`frontend/src/lib/assets/favicon.svg` and the mark drawn in `frontend/src/lib/ui/Brand.svelte`)
are not licensed under the AGPL; all rights are reserved by the author. You may use them to refer
to this project. Forks and modified versions must use a different name and logo.

## AI assistance

This project is developed with the help of AI tools (Claude by Anthropic).
All code is reviewed and maintained by a human author.

## Disclaimer

This is an independent community project. It is not affiliated with or endorsed by the
Immich project or FUTO.
