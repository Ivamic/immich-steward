<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Logo de Steward for Immich">
</p>

<h1 align="center">Steward for Immich</h1>

<p align="center">
  <b>Découvrez où ont été prises vos photos sans GPS.</b><br>
  Steward propose le lieu, vous le confirmez, Immich reçoit la position.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-steward/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-steward?include_prereleases&sort=semver" alt="Version"></a>
  <a href="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-steward/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-steward" alt="Licence : AGPL-3.0"></a>
</p>

<p align="center">
  <a href="#démarrage-rapide">Démarrage rapide</a> · <a href="docs/README.md">Documentation</a> · <a href="CHANGELOG.md">Nouveautés</a> · <a href="https://github.com/Ivamic/immich-steward/discussions">Discussions</a>
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <b>Français</b> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

<p align="center">
  <img src="docs/images/confirmed-by-details.webp" alt="Fiche photo : des photos semblables du même endroit, sûres à 98 % et confirmées par la comparaison des détails, sur une carte satellite">
</p>

> Ceci est une traduction, réalisée avec l'aide de l'IA, du [README anglais](README.md), qui fait
> foi. La documentation n'est pour l'instant qu'en anglais. Les corrections de la traduction sont les
> bienvenues.

Tirages scannés, vieux appareils numériques, images venues des messageries : tout cela arrive dans
[Immich](https://immich.app) sans lieu et n'apparaît jamais sur la carte. Immich permet de saisir un
lieu. Steward vous aide à trouver lequel.

C'est une application compagnon auto-hébergée, qui tourne à côté de votre serveur Immich.

- **Plusieurs indices, une seule carte.** Les photos prises juste avant et juste après, les photos
  similaires de votre propre photothèque, les traces GPS et un réseau de neurones proposent chacun un
  lieu. Vous voyez tout ensemble.
- **Montre pourquoi.** Steward retrouve le même bâtiment sur une autre de vos photos et trace des
  lignes entre les détails communs.
- **C'est vous qui décidez.** Aucun lieu n'est écrit dans Immich avant que vous le confirmiez, et
  chaque lieu écrit peut être annulé.
  [Ce qui est écrit dans Immich](docs/privacy.md#what-the-app-writes-to-immich)
- **Privé.** Vos photos ne sont jamais envoyées à des services extérieurs : les réseaux de neurones
  tournent sur vos propres ordinateurs. [Ce qui quitte votre serveur](docs/privacy.md)
- **Pensé pour les grandes archives.** Donnez un lieu à de nombreuses photos à la fois, avec des
  filtres, des groupes d'une même vue et des raccourcis clavier.
- **Pour toute la famille.** Chacun se connecte avec son propre compte Immich et voit sa propre
  photothèque.

> [!NOTE]
> Steward est une version précoce en plein développement. Attendez-vous à des bugs et gardez une
> sauvegarde de votre photothèque Immich avant d'y écrire des lieux.

## Voyez pourquoi une suggestion est juste

<p align="center">
  <img src="docs/images/shared-details.webp" width="800" alt="Détails communs à deux photos d'une même église, par beau temps et sous la neige, reliés par des lignes">
</p>

La même église, au soleil et sous la neige. Quand cent détails correspondent, la suggestion est
marquée comme confirmée. Dans la photothèque familiale de l'auteur, ces suggestions étaient justes à
moins de 1 km 95 fois sur 100.

## Démarrage rapide

Il vous faut Docker avec Compose et Immich v3.x ou v4.x.

```sh
mkdir immich-steward && cd immich-steward
curl -L -o compose.yaml https://github.com/Ivamic/immich-steward/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-steward/releases/latest/download/example.env
cp example.env .env
mkdir backups && sudo chown 1000:1000 backups
```

Définissez trois valeurs dans `.env` :

| Réglage | Valeur |
|---|---|
| `STEWARD_IMMICH_URL` | l'adresse d'Immich dans votre réseau, par ex. `http://192.168.1.10:2283` (pas `localhost`) |
| `STEWARD_SECRET_KEY` | le résultat de `openssl rand -hex 32` |
| `DB_PASSWORD` | le résultat de `openssl rand -hex 16` |

Puis lancez l'application :

```sh
docker compose up -d
```

Ouvrez `http://<votre-serveur>:8780` et connectez-vous avec votre compte Immich.

Les suggestions tirées des photos proches dans le temps fonctionnent tout de suite. Pour les réseaux
de neurones, ajoutez le [worker](docs/workers.md) facultatif : sur le même serveur ou sur un autre
ordinateur, avec ou sans carte graphique.

[Installation pas à pas](docs/install.md), aussi pour Portainer et Synology ·
[Mise à jour](docs/updating.md) (depuis la 0.5 ou plus ancienne : [une étape manuelle](docs/updating.md#coming-from-05-or-older)) ·
[Dépannage](docs/troubleshooting.md)

## Comment le lieu est trouvé

<p align="center">
  <img src="docs/images/time-neighbors-route.webp" alt="Fiche photo : le trajet entre les photos prises juste avant et juste après, avec trois lieux proposés sur la carte et dans la liste">
</p>

| Indice | Fonctionnement | Worker nécessaire |
|---|---|---|
| **Voisines dans le temps** | Les photos avec un lieu prises juste avant et juste après, avec le trajet entre elles | non |
| **Traces GPS** *(bêta)* | Où se trouvait un enregistreur, une montre ou un téléphone à ce moment : GPX, TCX, KML, GeoJSON, Google Timeline | non |
| **Photos similaires** | La même rue, la même maison ou la même vue ailleurs dans votre photothèque, même à une autre saison | oui |
| **Comparaison des détails** | Compare les photos similaires point par point pour confirmer le lieu | oui ; en arrière-plan seulement avec une carte graphique |
| **GeoCLIP** | Un réseau de neurones devine le lieu, partout dans le monde | oui |

Aucun indice ne convient ? Cherchez une adresse ou placez vous-même le point sur la carte.
[En savoir plus sur les suggestions](docs/usage.md#suggestions)

## Ce qu'elle sait faire d'autre

- **[Le Jour](docs/usage.md#the-day-on-the-map)** *(bêta)* : les photos de tous vos appareils sur une
  seule carte et une seule échelle de temps, pour que le téléphone montre où était l'appareil photo.
  Corrige les appareils dont l'horloge était fausse.
- **[Groupes](docs/usage.md#groups)** : les photos d'une même vue se rassemblent d'elles-mêmes ;
  donnez le lieu à toutes en une étape.
- **[Carte](docs/usage.md#the-map)** et **[galerie](docs/usage.md#the-gallery)** avec des filtres par
  lieu, personnes, animaux, appareil et plus encore. Les deux fonctionnent aussi sur téléphone.
- **[Images de rue](docs/usage.md#street-level-images)** *(bêta)* de Panoramax et Mapillary, pour
  vérifier un point à l'œil.
- **[Albums](docs/usage.md#albums)** : remplissez les albums d'Immich à partir de n'importe quel
  filtre. **[Photos tournées](docs/usage.md#turned-photos)** : trouvez-les et redressez-les.
- **[Les photos des partenaires](docs/usage.md#photos-of-partners)** et le
  **[dossier verrouillé](docs/usage.md#the-locked-folder)** d'Immich sont pris en charge.

<details>
<summary><b>Plus de captures d'écran</b></summary>

**Plusieurs indices à la fois :** la zone de GeoCLIP, le trajet entre les photos et une carte de chaleur.
<img src="docs/images/several-modules.webp" alt="Les photos semblables, GeoCLIP et les voisins dans le temps sur une carte satellite de Grenoble : des zones, le trajet entre les photos d'avant et d'après, une carte de chaleur">

**Groupes :** 46 photos d'une vue ont un lieu, on peut donc le donner aux 6 autres.
<img src="docs/images/group.webp" alt="Un groupe de 52 photos d'une même vue : 46 avec un lieu sont au même endroit, et le lieu peut être donné aux 6 autres">

**Le Jour :** trois appareils d'une même journée sur une carte et une échelle de temps.
<img src="docs/images/day.webp" alt="Le Jour sur la carte : trois appareils liés au-dessus d'une ville, une échelle de temps et les photos de la journée">

**Galerie** avec le panneau de filtres.
<img src="docs/images/gallery.webp" alt="Galerie avec le panneau de filtres à gauche : photos sans personnes, avec et sans lieu, les marques des indices sur les photos, les filtres actifs en pastilles au-dessus, la frise à droite">

**Carte** des photos avec un lieu.
<img src="docs/images/map.webp" alt="Carte de l'Europe avec des groupes de photos et le même panneau de filtres : photos en paysage sans personnes, les photos visibles à droite">

**État :** le serveur, les workers et l'avancement de chaque module.
<img src="docs/images/processing.webp" alt="Page État : le serveur, la photothèque, les workers (un avec une carte graphique) et l'avancement de chaque module">

</details>

## Contribuer

Un bug ? Ouvrez une [issue](https://github.com/Ivamic/immich-steward/issues). Les idées, les questions
et les photos où l'application échoue sont les bienvenues dans les
[Discussions](https://github.com/Ivamic/immich-steward/discussions). Relire une traduction aide aussi
beaucoup : l'allemand, le français et l'italien ont été faits avec l'IA et aucun locuteur natif ne les
a encore relus. Vous souhaitez une autre langue ? Ouvrez aussi une issue.

Écrivez de préférence en anglais ; si c'est difficile, le français convient aussi.

Pour compiler l'application ou envoyer une pull request, voir [CONTRIBUTING.md](CONTRIBUTING.md) (en
anglais). Signalez les problèmes de sécurité en privé, comme l'explique [SECURITY.md](SECURITY.md).

## Soutenir le projet

Steward est gratuit et développé sur le temps libre. Une étoile, un rapport de bug ou un mot à un ami
aide déjà.

<details>
<summary>Faire un don en cryptomonnaie</summary>

| Monnaie | Réseau | Adresse |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT et autres jetons | Ethereum et réseaux EVM (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Vérifiez bien le réseau avant l'envoi : des fonds envoyés sur un autre réseau peuvent être perdus.

</details>

## Licence

Copyright (C) 2026 Ivamic.

[GNU Affero General Public License v3.0 ou ultérieure](LICENSE) (`AGPL-3.0-or-later`).

**Nom et logo.** Le nom « Steward for Immich » et son logo ne sont pas placés sous l'AGPL ; tous
les droits sont réservés à l'auteur, détails dans le [README anglais](README.md#license). Vous
pouvez les utiliser pour faire référence à ce projet. Les forks et les versions modifiées doivent
utiliser un autre nom et un autre logo.

## Assistance de l'IA

Ce projet est développé avec l'aide d'outils d'IA (Claude d'Anthropic). Tout le code est relu et
maintenu par un auteur humain.

## Avertissement

Ceci est un projet communautaire indépendant. Il n'est ni affilié au projet Immich ou à FUTO, ni
approuvé par eux.
