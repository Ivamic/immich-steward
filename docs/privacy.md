# Privacy and security

## What leaves your server

- **Photos and videos never leave your server** (or your home network, when a worker runs on
  another computer). Location suggestions are computed from your own library and by local
  models; videos play from your Immich through the app.
- **Map tiles** are loaded by your browser from OpenFreeMap (no account, no key): it sees which
  part of the map you look at. Another tile server can be set with `STEWARD_MAP_STYLE_URL`.
- **Satellite imagery** is off until you switch a source on in **Settings → Map sources**. Then,
  while a satellite source is shown, your browser loads its tiles straight from the provider
  (EOX, Esri or MapTiler): the provider sees your IP address and the area you look at, under your
  own key. No photos are sent, the app server neither relays nor stores the tiles, and the tiles
  are not used by any module. The app server contacts the provider itself only to check a key when
  you save it and, if you gave a MapTiler service token, to read the usage.
- **Street-level images** (Panoramax, Mapillary) are off until you switch a source on in
  **Settings → Street-level images** and turn on **Street-level images** under the map of a photo.
  Then the app server sends the coordinates of the point you look at (the point you put, or the
  location of the photo) to the sources switched on, to find their images within 100 m; Mapillary
  also gets your own access token. The previews come through the app server, so the providers see
  the server, not your browser; they are not stored. No photos are sent. Turned off, nothing goes
  to them.
- **Google Maps** opens only when you click **Google satellite** or **Street View nearby** next to
  the coordinates of a photo: your browser opens google.com in a new tab with the coordinates of
  that point, without telling Google the address of the app or which photo it is. Nothing is sent
  to Google otherwise.
- **Address search** sends the typed text and the approximate map position from the app server to
  the public Photon geocoder (`photon.komoot.io`). Set `STEWARD_GEOCODER_URL=` (empty) to turn the
  search off, or point it to your own Photon.
- **The models** of GeoCLIP, of similar photos (MegaLoc) and of turned photos are downloaded from Hugging Face
  (`huggingface.co`) when a worker loads them for the first time; later loads only check for
  updates there. Those of matching details (ALIKED and LightGlue) are downloaded once from
  GitHub (`github.com`) and checked against their checksums.
- **The update check**: twice a day the app server asks GitHub (`api.github.com`) for the number
  of the latest release, to show "Version X is out" in the header, and, when there is a newer one,
  for the few lines on what is new in it. GitHub sees the IP address of
  the server and the app's version; no photos or data are sent. It is on by default; turn it off
  in **Settings → Updates** (for the whole installation).
- **Search by description** (*Maybe no sign of a place*) sends the text you search for to your
  own Immich, whose smart search finds the photos; nothing goes elsewhere.
- The **fonts and icons** of the web page come with the app; nothing else is loaded from other
  sites, except from the satellite source you chose (its tiles, the MapTiler logo, the Esri
  copyright text).

Modules that send a photo to an outside service may be added in the future. They will never run
on their own: you will start them for a photo yourself, and the app will show what is sent and
where.

## What the app writes to Immich

Only what you save or press a button for:

- **The location** of a photo, and the tag `steward/estimated`. Every location written is kept in the
  history of the photo and can be undone. On the Day, locations can also be
  [cleared](day.md#clearing-locations), after you choose which; this can be undone too.
- **The date** of a photo. With a location, by itself: Immich moves the time of a photo without a time
  zone to the zone of its new place, and the app writes the date back, so that Immich keeps showing the
  time of the camera ([details](photo-card.md#when-it-was-taken)). And by a button: a date you set right or the shift
  of a camera's clock ([The time in Immich](day.md#the-time-in-immich)), which can be undone, and
  **Fix in Immich** on the [Status](status.md#status) page, for photos moved earlier.
- **The rotation** of a photo, when you save it from the photo card or turn photos in the list of
  [turned photos](groups.md#turned-photos).
- **Albums**: photos put into an album or taken out of it, albums made, renamed or deleted. An album you
  delete is gone from Immich for good; its photos stay in the library ([Albums](albums.md)).
- **An API key** of the app in your account, when you sign in with your Immich password
  ([below](#your-immich-password-and-api-key)).

The app never deletes a photo or a video. Groups, their names, folders, the mark "no sign of a place"
(yours and the app's) and the direction of a photo stay in the database of the app: Immich does not see
them.

## Photos of partners

When someone shares their photos with you through the partner sharing of Immich and uses the app
on the same server, their photos with a location are suggestions for yours. Nothing is copied or
sent anywhere: the app reads what it already keeps for them, only while Immich says they share
with you (asked with your API key, permission `partner.read`), and only what Immich shows you of
theirs: not their archive, locked folder or trash. Their previews come from Immich with your own
key. The app never writes to a partner's photo. You can leave any partner out in Settings.

## The locked folder

Only when you connect it in Settings: the Immich password signs in once and is not stored; the app
keeps the Immich session (encrypted with `STEWARD_SECRET_KEY`, never sent to the browser), which
you see and can end in Immich. The PIN code goes to Immich when you open the folder and is neither
stored nor logged. The session is used for the locked photos only, and only while the folder is
open; their images reach the browser with no copy kept (`no-store`) and the workers like other
photos, marked so that a worker keeps nothing of them on its disk. Disconnecting ends the session
and forgets the locked photos.

## Your Immich password and API key

When you sign in with your Immich email and password, the password goes through the app to
Immich and is not stored. The app creates its own API key in your Immich account and keeps it
encrypted with `STEWARD_SECRET_KEY`; the key is never sent back to the browser. Each family
member's key gives access only to their own library.

## Access from outside your home network

The app has no protection of its own beyond the Immich sign-in. Keep it inside your home network
or a VPN (e.g. WireGuard, Tailscale). If you publish it on the internet, do so only through a
reverse proxy with HTTPS (the Immich password passes through the app when you sign in), and set
`STEWARD_COOKIE_SECURE=true` in `.env`.

## Workers

The worker token and the photos travel between the app and the workers over plain HTTP. That is
fine inside your home network or a VPN, but do not connect workers to the app over the internet
without HTTPS. Anyone who has the token can get photos from the app, so keep it secret.

A worker keeps no photos. It keeps numbers computed from them — the distinctive points and the
maps of people and animals used to match details — in its memory and in a folder on its disk,
named by a hash of the image, to compare faster the next time
([the cache of the worker](workers.md#the-cache-of-the-worker)); the photos of the locked folder
stay out of that folder.
