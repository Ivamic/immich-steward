# Status and Settings

[← Using the app](usage.md)

## Status

The **Status** page (called Processing before 0.18) shows whether the server is well and how the
work goes. It is there in both modes. When the server has a problem, its item in the menu bears a
mark: red when something does not work, amber when a setting of the server should change (on a
phone the mark is on the menu button ☰).

- **Server**: the core, Immich, the database and its pgvector extension, each with its version
  or what is wrong. When the database ran out of shared memory, a note says how often and gives
  the line to add to `compose.yaml`
  ([troubleshooting](troubleshooting.md#the-database-ran-out-of-shared-memory)).
- **Library**: how many photos and videos there are, how many have no location, when the app
  last read your library from Immich and when it does next. **Sync now** reads the changes right
  away; **Full sync** also notices photos deleted in Immich. *Similar photos in the gallery*: the
  purple badge is counted in the background, once a day and for new photos as their vectors
  come; **Count similar photos again** does it for all photos now, e.g. after you set many
  locations.
- **Times moved by Immich**: the photos whose time Immich moved to the zone of a location given
  later, with the clock of the camera and what Immich
  shows. **Fix in Immich** writes their dates back to the clock, with the offset of the place.
- **Workers**: which [workers](workers.md) are connected and what each is doing now (waiting for
  jobs, downloading or loading a model, working). Its modules are switches: a module turned off
  is not given to that worker (e.g. GeoCLIP only on the computer with a graphics card), from its
  next job on, without a restart. **Add a device** shows the commands to start a worker on another
  computer, with the address and the name filled in; the worker token only for administrators of
  Immich. A worker that has not been seen for a while can be removed from the list. **Schedule**
  sets the hours of the week the worker takes background jobs, e.g. only at night
  ([workers](workers.md#schedule)).
- **Modules**: for GeoCLIP, similar photos, matching details and orientation, how many photos are done,
  running, queued and failed (for matching details, *done* also counts the photos that had
  nothing to be compared with). Failures are grouped by reason; **Show** opens those photos in the gallery and **Run
  again** queues them once more.
- **Pause**: holds the background runs of one module or of all, until you resume or for a
  while (30 minutes to a day), for example while you watch a film on the same server. Runs started
  from a photo card still go.

## Settings

On a wide screen the sections of **Settings** are listed beside them (above them on a phone), and each
has its own address, e.g. `/settings#locked`.

**Settings** holds the details shown over a photo of the gallery, how strict [groups](groups.md#changing-groups)
are and the marks of the app, the order of the modules in the photo card and which of them are shown,
**matching details** (from how many shared details a suggestion is confirmed, 100; whether similar photos
with a confirmed suggestion go before the other modules; how many photos a photo is compared with, 20 by
itself and 5 from the button), the [partners](suggestions.md#photos-of-partners) whose photos are suggestions,
and the **map sources**: satellite imagery, their keys, how many tiles the app loaded, and which
sources Auto uses far out and close up. Each family member has their own. How to get the keys:
[Configuration](configuration.md#satellite-imagery-in-settings).

**Updates** shows the version of the app and whether a newer one is out, for the whole
installation; the check can be turned off there (see [Privacy](privacy.md#what-leaves-your-server)).
