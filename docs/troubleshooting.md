# Troubleshooting

The logs of the app usually tell what is wrong. In the folder of the app:

```sh
docker compose logs --tail 50 core      # the app
docker compose logs --tail 50 worker    # the worker on the server
```

## Installation and start

### `core` is `unhealthy` or restarting

See `docker compose logs core`. A missing `STEWARD_IMMICH_URL`, `STEWARD_SECRET_KEY` or
`DB_PASSWORD` is reported when the containers start: set them in `.env` (see
[Installation](install.md#2-configure)) and run `docker compose up -d` again.

### "The Immich server does not respond"

Check the connection from inside the app container:

```sh
docker compose exec core python -c "import os, urllib.request; print(urllib.request.urlopen(os.environ['STEWARD_IMMICH_URL'] + '/api/server/version', timeout=5).read())"
```

If this fails while Immich opens fine in your browser:

- `STEWARD_IMMICH_URL` uses `localhost` or `127.0.0.1`: use the address of the server in your
  home network instead (see [Installation](install.md#the-address-of-immich)).
- A firewall on the server blocks the Immich port for Docker networks.
- A Docker network overlaps your home network (for example both use `192.168.0.0/20`): compare
  `docker network inspect immich-steward_default` with your network and, if needed, set
  `default-address-pools` in `/etc/docker/daemon.json`.
- Docker Desktop (Windows, macOS) sometimes cannot reach devices of the local network; a Linux
  server is the intended setup.

### `pull access denied for immich-steward-core`

Your `compose.yaml` is from version 0.2.1 or older, which only built the images locally. Get the
current one as described in [Coming from 0.5 or older](updating.md#coming-from-05-or-older).

### "The database was updated by a newer version of Steward"

The app stops with this message when an older version starts on a database that a newer one has
already changed, usually because `.env` names an older version (`STEWARD_VERSION=…`). Remove that
line, or set the newer version, then run `docker compose pull` and `docker compose up -d`.

### Unknown settings in the log

`docker compose logs core` warns about `STEWARD_…` names in `.env` that the app does not know: a
typo, or a setting that was renamed (the warning then says the new name). The app ignores them, so
fix the name for the setting to have an effect.

## The server and its database

The **Status** page shows the state of the core, Immich and the database; its item in the menu
bears a mark when something is wrong (red) or a setting should change (amber).

### The database ran out of shared memory

A page sometimes shows an error, or "The database ran out of shared memory", and a moment later
works again. The log of the app says:

```
could not resize shared memory segment "/PostgreSQL.…" to … bytes: No space left on device
```

The disk is not full. PostgreSQL runs a large query (the gallery with several filters, while the
workers are busy) in parallel, through the shared memory `/dev/shm` of its container, and Docker
gives a container only 64 MB there. The **Status** page counts these failures since the database
last started.

Give the `db` service more in `compose.yaml` (the `compose.yaml` of 0.18.0 and later has it):

```yaml
  db:
    image: pgvector/pgvector:pg17
    restart: unless-stopped
    shm_size: 256mb
```

Then recreate the database container (it is away for a few seconds):

```sh
docker compose up -d
```

Check the size, it should say `256M`:

```sh
docker compose exec db df -h /dev/shm
```

Recreating the container restarts the database, and the note on the **Status** page goes away.
If the error comes back with 256 MB, try `512mb`.

### The database's collation version changed

The log of the database (`docker compose logs db`) says, at each connection:

```
WARNING:  database "steward" has a collation version mismatch
DETAIL:  The database was created using collation version 2.36, but the operating system provides version 2.41.
```

A new image of `pgvector/pgvector` came with a new C library, whose rules of sorting text differ
a little from the old ones. Indexes on text built with the old rules may then miss some entries
until they are rebuilt.

Steward rebuilds them by itself: when the core starts and sees the change, it rebuilds the
indexes that depend on it (usually a matter of seconds) and records the new
version, and the log of the app says so. Only when that fails, the **Status** page shows a note
with the commands. Run them in the folder of the app, with your `DB_USER` and `DB_NAME` if they
are not `steward`:

```sh
docker compose exec db psql -U steward -d steward -c "REINDEX DATABASE steward;"
docker compose exec db psql -U steward -d steward -c "ALTER DATABASE steward REFRESH COLLATION VERSION;"
```

The warning in the log of the database also goes away after that. The other databases of the
same server (`postgres`, `template1`) may warn too; they hold no data of Steward, and the same
`ALTER DATABASE … REFRESH COLLATION VERSION` silences them.

## Signing in

### Password sign-in is refused although the password is right

Password login may be turned off on your Immich server (OAuth only). Sign in with an API key
instead: **Sign in with an API key instead** on the sign-in page lists the permissions the key
needs.

### "Save rotation in Immich" fails

The app's API key lacks the permissions `asset.edit.get`, `asset.edit.create` and
`asset.edit.delete`. Keys created by an app older than 0.3.0 don't have them. Sign out and sign in
with your Immich password again: since 0.12.0 the app then gives its key the permissions it lacks.
A key you made yourself: add them in Immich (Account Settings → API Keys → edit the key).

### The album buttons are off

**Add to album**, **New album** or the bin of an album are off, and their hint names a permission:
the API key lacks the album permissions (`albumAsset.create`, `albumAsset.delete`, `album.create`,
`album.update`, `album.delete`). Sign out and sign in with your Immich password again: the app gives
its key the permissions it lacks. A key you made yourself: add them in Immich (Account Settings →
API Keys → edit the key).

An album shared with you can be changed only if its owner made you an editor in Immich; renaming
and deleting it is up to the owner.

### You are asked to sign in again and again

Two installations of the app on the same address (e.g. a test copy on another port) share the
sign-in in the browser: signing in to one signs you out of the other. Open one of them by another
name of the server (its IP address, for example), or in a private window.

## The map and the address search

### The map stays empty

Your browser needs access to `tiles.openfreemap.org` (or to the tile server set in
`STEWARD_MAP_STYLE_URL`).

### The Map page shows no photos

It shows the photos with a location only, under its filters (type, what is in the photo, orientation, camera, album,
period): reset
the filters, or zoom out. Photos get their location from Immich after a sync.

### The address search finds nothing

The app server needs access to `photon.komoot.io` (or to the geocoder set in
`STEWARD_GEOCODER_URL`). An empty `STEWARD_GEOCODER_URL` turns the search off.

## Workers and modules

### The GeoCLIP or similar photos queue grows, but nothing is done

On its first start the worker downloads and loads the models, which takes a few minutes. The
**Status** page shows what each worker is doing: downloading the model, loading it into memory
(with the time so far), working, or waiting for jobs; it also shows when background runs are
paused. Look at `docker compose logs --tail 40 worker`: `GeoCLIP loaded` and then `done in … s`
lines mean it works. An error there (out of memory, no access to `huggingface.co`) tells what is
wrong.

A worker on another computer: see the [table of log messages](workers.md#check-that-it-works).
Also look at the switches of the module on the **Status** page: a worker with the module
turned off takes none of its jobs.

### `uv sync` asks for Microsoft Visual C++ Build Tools

When installing a [GPU worker](workers.md#a-worker-on-an-nvidia-graphics-card) from source,
`uv sync` stops with `Microsoft Visual C++ 14.0 or greater is required` (on Linux, a similar
error about a missing compiler). uv took a newer Python than 3.12, and some libraries have no
ready-made builds for it yet, so uv tried to build them itself. Stop the worker if it runs, then
create the environment again for Python 3.12.

On Windows (PowerShell):

```powershell
cd D:\steward-worker
Remove-Item -Recurse -Force .venv
uv sync --python 3.12 --frozen --no-dev --package steward-worker --extra geoclip --extra similar --extra details --extra orientation --extra street --extra cuda
```

On Linux:

```sh
cd ~/steward-worker
rm -rf .venv
uv sync --python 3.12 --frozen --no-dev --package steward-worker --extra geoclip --extra similar --extra details --extra orientation --extra street --extra cuda
```

### A photo card says that no worker runs the module

No worker that runs this module is connected right now, or the module is turned off for the
connected ones on the **Status** page. Start one (see [Workers](workers.md)) or turn the module
on; the run waits in the queue until then.

### A video does not play

The app plays the video Immich plays in its own web app: its encoded version when Immich made
one, otherwise the original. If a video plays in Immich but not here, open an issue. If it plays
in neither, the browser cannot decode it (e.g. HEVC from an iPhone in some browsers): have Immich
encode such videos (Immich: **Administration → Settings → Video transcoding**, the transcode
policy).

### Some photos failed in a module

The **Status** page lists the failed photos of each module by reason. **Show** opens them in
the gallery (the photo card has a link to open the photo in Immich), and **Run again** queues them
once more, e.g. after fixing a file in Immich. "Immich could not give the photo" usually means a
broken or unsupported file: Immich cannot make its preview either.

"The worker cannot read the photo" for every photo usually means that Immich makes its previews
in JPEG XL, which the workers cannot read yet. Keep the format of previews and thumbnails at
JPEG or WebP (Immich: **Administration → Settings → Image Settings**), have Immich make them
again (**Administration → Job Queues → Generate Thumbnails → All**) and press **Run again**.
The workers then look at every photo again, as Immich made all the previews anew.

## Groups

### The Groups page is empty, or only shows progress

Groups appear once the photos have been compared with each other. The first pass takes about 40 ms
per photo, more than an hour for 100 000 photos, and goes on in the background; the page shows how far
it got. Only photos with a vector take part: without a [worker](workers.md) running **Similar photos**
there are no groups. See [Groups](usage.md#groups).

### "This group no longer exists"

Groups are built again in the background. A group goes when none of its photos are found together any
more, for example when you took all of them out. Go back to the list: its photos are in other groups,
or in none. A group whose photos are all marked as showing no sign of a place stays, under the view
**No sign of a place**.

### Search by description says that smart search is off

*Maybe no sign of a place → By description* uses the smart search of Immich. Turn on machine
learning and smart search in Immich (Administration → Settings → Machine Learning) and let Immich
process the library; the other tab, **Alike but far apart**, works without it.

### The app marks too many photos with "no sign of a place"

In **No sign of a place → Marked by the app**, bring back what does show the place: the app does not
mark those photos again. **Settings → Groups** sets how alike a photo must be to your marks (higher
gives fewer marks), or turns the marks of the app off; they then go at the next rebuild.

### A place set from a group is wrong

**Undo** in the notice of the save, or in the card of a photo, puts back what the photos had. The spot
of a group comes from photos with a location; if those are wrong, it is wrong too. **Apart from the main
spot** and **Spread out on the map** help to find them.

## The locked folder

### "Immich refused password sign-in"

Connecting the [locked folder](usage.md#the-locked-folder) needs a password sign-in to Immich: Immich
opens the folder only to a signed-in session, never to an API key. If your Immich allows OAuth only
(*Administration → Settings → Authentication*), the folder cannot be connected.

### "Wrong PIN code" or a pause after several tries

It is the PIN code of Immich (*Account settings → PIN code*), not your password. After 5 wrong codes
in a row the app waits 5 minutes before the next try; Immich itself does not limit them.

### "Connect the locked folder again"

Immich ended the session of the app: your password changed, or the device *Steward* was removed in
Immich (*Account settings → Authorized devices*). Connect the folder again in **Settings → Locked
folder**.

### The folder closes by itself

That is meant: after `STEWARD_LOCKED_IDLE_MINUTES` (15) without a click or key press in the app, and
when you sign out. While workers have its photos it stays open, up to an hour. A longer time can be
set in `.env` ([Configuration](configuration.md#access-and-immich)), up to 60 minutes.

### Photos moved into the locked folder still show in the gallery

Until the folder is connected and opened, or until the daily full sync, the app may still take them
for timeline photos; the first time it fails to get such a photo's image it hides it. A full sync
(**Full sync** on the **Status** page) sets everything right at once.

## Still stuck?

Open an [issue](https://github.com/Ivamic/immich-steward/issues) with the versions of Steward and
Immich, what you did and what you saw, and the relevant lines of the logs (remove addresses and
names you don't want to share).
