<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Steward for Immich logo">
</p>

<h1 align="center">Steward for Immich</h1>

<p align="center">
  <b>Find out where your photos without GPS were taken.</b><br>
  Steward suggests the place, you confirm it, Immich gets the location.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-steward/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-steward?include_prereleases&sort=semver" alt="Release"></a>
  <a href="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-steward" alt="License: AGPL-3.0"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> · <a href="docs/README.md">Documentation</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="https://github.com/Ivamic/immich-steward/discussions">Discussions</a>
</p>

<p align="center">
  <b>English</b> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/images/confirmed-by-details.webp" alt="Photo card: similar photos of the same place, 98% confident and confirmed by matching details, on a satellite map">
</p>

Scanned prints, old digital cameras, pictures saved from messengers: they all end up in
[Immich](https://immich.app) without a location and never show up on the map. Immich lets you type
a place in. Steward helps you find out which place it was.

It is a self-hosted companion app that runs next to your Immich server.

- **Several clues, one map.** Photos taken shortly before and after, similar photos in your own
  library, GPS tracks and a neural network each suggest a place. You see them all together.
- **Shows you why.** Steward finds the same building in another of your photos and draws lines
  between the details they share.
- **You decide.** No location is written to Immich until you confirm it, and every location written
  can be undone. [What is written to Immich](docs/privacy.md#what-the-app-writes-to-immich)
- **Private.** Your photos are never sent to outside services: the neural networks run on your own
  computers. [What does leave your server](docs/privacy.md)
- **Made for big archives.** Set the place of many photos at once, with filters, groups of the same
  view and keyboard keys.
- **For the whole family.** Everyone signs in with their own Immich account and sees their own library.

> [!NOTE]
> Steward is an early version under active development. Expect bugs, and keep a backup of your
> Immich library before writing locations to it.

## See why a suggestion is right

<p align="center">
  <img src="docs/images/shared-details.webp" width="800" alt="Shared details of two photos of one church, on a sunny day and in snow, joined by lines">
</p>

The same church, in sun and in snow. When a hundred details match, the suggestion is marked as
confirmed. On the author's own family library, such suggestions were right within 1 km 95 times out
of 100.

## Quick start

You need Docker with Compose and Immich v3.x or v4.x.

```sh
mkdir immich-steward && cd immich-steward
curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-steward/releases/latest/download/example.env
cp example.env .env
mkdir backups && sudo chown 1000:1000 backups
```

Set three values in `.env`:

| Setting | Value |
|---|---|
| `STEWARD_IMMICH_URL` | the address of Immich in your network, e.g. `http://192.168.1.10:2283` (not `localhost`) |
| `STEWARD_SECRET_KEY` | the output of `openssl rand -hex 32` |
| `DB_PASSWORD` | the output of `openssl rand -hex 16` |

Then start it:

```sh
docker compose up -d
```

Open `http://<your-server>:8780` and sign in with your Immich account.

Suggestions from photos taken close in time work right away. For the neural networks, add the
optional [worker](docs/workers.md): on the same server, or on another computer with or without a
graphics card.

[Step-by-step installation](docs/install.md), also for Portainer and Synology ·
[Updating](docs/updating.md) (from 0.5 or older: [one manual step](docs/updating.md#coming-from-05-or-older)) ·
[Troubleshooting](docs/troubleshooting.md)

## How it finds a place

<p align="center">
  <img src="docs/images/time-neighbors-route.webp" alt="Photo card: the route between photos taken shortly before and after, with three suggested locations on the map and in the list">
</p>

| Clue | How it works | Needs a worker |
|---|---|---|
| **Time neighbors** | Photos taken shortly before and after that have a location, with the route between them | no |
| **GPS tracks** *(beta)* | Where a logger, watch or phone was at that time: GPX, TCX, KML, GeoJSON, Google Timeline | no |
| **Similar photos** | The same street, house or view elsewhere in your library, even in another season | yes |
| **Matching details** | Compares similar photos point by point to confirm the place | yes; in the background only with a graphics card |
| **GeoCLIP** | A neural network guesses the place anywhere in the world | yes |

No clue fits? Search for an address or put the point on the map yourself.
[More about suggestions](docs/suggestions.md)

## What else it can do

- **[The Day](docs/day.md)** *(beta)*: the photos of all your cameras on one
  map and one time scale, so that the phone shows where the camera was. Fixes cameras with a wrong
  clock.
- **[Groups](docs/groups.md)**: photos of one view gathered by themselves; set the place on
  all of them in one step.
- **[Checks](docs/checks.md)** *(beta)*: places a camera seems to have jumped between, too fast to be true.
- **[Map](docs/gallery.md#the-map)** and **[gallery](docs/gallery.md)** with filters by
  place, people, animals, camera and more. Both work on a phone too.
- **[Street-level images](docs/map-images.md#street-level-images)** *(beta)* from Panoramax and
  Mapillary, to check a point by eye.
- **[Albums](docs/albums.md)**: fill Immich albums from any filter.
  **[Turned photos](docs/groups.md#turned-photos)**: find and rotate them.
- **[Partner photos](docs/suggestions.md#photos-of-partners)** and the
  **[locked folder](docs/locked-folder.md)** of Immich are supported.

<details>
<summary><b>More screenshots</b></summary>

**Several clues at once:** the GeoCLIP area, the route between photos and a heat map.
<img src="docs/images/several-modules.webp" alt="Similar photos, GeoCLIP and time neighbors on one satellite map of Grenoble: areas, the route between photos before and after, a heat map">

**Groups:** 46 photos of a view have a location, so it can be set on the other 6.
<img src="docs/images/group.webp" alt="A group of 52 photos of one view: 46 with a location lie in one spot, and the place can be set on the other 6">

**The Day:** three cameras of one day on one map and one time scale.
<img src="docs/images/day.webp" alt="The Day on the map: the ways of three linked cameras over a city on a satellite map, a time scale with a lane per camera and their clock shifts, the photos of the day beside the map, and street-level images matching the chosen photo">

**Gallery** with the filter panel.
<img src="docs/images/gallery.webp" alt="Gallery with the filter panel on the left: photos without people, with and without a location, the marks of the hints on them, the filters on as chips above, the timeline on the right">

**Map** of photos with a location.
<img src="docs/images/map.webp" alt="Map of Europe with clusters of photos and the same filter panel: landscape photos without people, the photos in view on the right">

**Status:** the server, the workers and the progress of each module.
<img src="docs/images/processing.webp" alt="Status page: the server, the library, the workers (one with a graphics card) and the progress of each module">

</details>

## Contributing

Found a bug? Open an [issue](https://github.com/Ivamic/immich-steward/issues). Ideas, questions and
photos it fails on are welcome in [Discussions](https://github.com/Ivamic/immich-steward/discussions).
Checking a translation helps a lot too: German, French and Italian were made with AI and no native
speaker has reviewed them yet. Would you like another language? Open an issue as well.

To build the app or send a pull request, see [CONTRIBUTING.md](CONTRIBUTING.md). Report security
problems privately, as [SECURITY.md](SECURITY.md) describes.

## Support the project

Steward is free and developed in spare time. A star, a bug report or telling a friend helps.

<details>
<summary>Donate in cryptocurrency</summary>

| Currency | Network | Address |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT and other tokens | Ethereum and EVM networks (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Please double-check the network before sending: funds sent over a different network may be lost.

</details>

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
