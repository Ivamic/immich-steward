# Using the app

This page shows how to go through your photos without a location: find them in the gallery,
look at the suggestions in the photo card, and save the right place. The app is made to be used
mostly with the keyboard, but everything works with the mouse too.

The pages are at the top: **Gallery**, **Map**, **Day**, **Tracks**, **Albums**, **Groups**, **Status** and **Settings**. On the right are the
mode, the language and the theme (light, dark, or as in your system).

## View and Work

The switch **View / Work** in the header (in the menu on a phone) says what you are doing; the
app remembers it for your account. On the first visit the app asks which one to open.

- **Work** — finding and checking places, as described on this page: the gallery starts with the
  photos without a location, with the filters and the badges of the suggestions; the card has the
  map, the suggestions and the actions.
- **View** — looking at the library: the gallery shows all the photos (the pin of a photo with a
  location stays), without the filters and badges of the work, its filter panel folded at first
  and with a **Place** section (all, with a location, without one); the card shows the photo or video
  large, with its details and a small map of its place beside it. Turning photos, albums and the
  actions on several photos stay. **Groups** leaves the menu (a link still opens it);
  **Status** stays, in both modes.

In both modes, **Show in the timeline** (the calendar button in the card) opens the gallery at
this photo with the whole library shown, also when the card was opened from the map, an album or
a group.

## The gallery

The gallery shows your photos by month, newest first; **Newest first** above the photos turns it
to **Oldest first** and back. In Work it shows by default the photos **without a location**: your
to-do list. Above the photos are also **Photos and videos / Photos / Videos** and the number of
photos the filters leave.

### Filters

The filters are in a panel on the left, in sections that open and close with a click on their
title. Each title shows how many of its filters are on, and **↺** next to it resets only that
section; **Reset** at the top resets them all (the type and the order stay). The button at the top
folds the panel into a narrow strip of the sections' icons, and a click on an icon opens the panel
at that section; the app remembers this for each mode. **Find a filter** (key **/**) finds a
filter by its name or by what it does.

The filters on are listed above the photos as chips; **×** on a chip takes the filter away.

Most filters have three states, all in view: **without** (leave these photos out), **with** (not
filtered, the default) and **only** (show only these photos).

- **Sets** (Work): ready ones — **A place can be set** (without a location, with any confident
  hint), **Problems** (processing errors in the whole library) and **Without location, with
  people** — and your own: **Save** keeps the filters on, the type and the order under a name.
  The number of photos of each set is counted while the section is open.
- **To do** (Work): *Without location*, *With location*, *Skipped*, *Not applicable*, each with its
  number of photos under the other filters. Several can be ticked at once, e.g. *Without
  location* and *Skipped* in one timeline.
- **Hints** (Work): *At least one of the hints below* (any of the four under it), *Confident GeoCLIP guess*
  (GeoCLIP is fairly sure where the photo was taken), *Similar photo with a location* (a photo
  that looks confidently like it has a location: the same street, house or view), *Confirmed by
  details* (see [below](#confirmed-by-details)) and *Located photo nearby* (a photo with a
  location was taken within 15 minutes, so the place is almost surely known). They are a good
  place to start.
- **In the photo**: *People*, *Animals*, *Vehicles* (the module `objects`) and, in Work, *Little
  background* (see [below](#people-and-animals-in-the-details)).
- **Which photos**: **Orientation** (landscape, portrait, square within 3 %; as Immich shows the
  photo, after its rotation), **Camera** (several can be chosen), **Album** (also **Not in an
  album**; an album shared with you shows its owner) and **Period** (today, a week, a month, this
  year, a year of your library, or any dates). Their lists open beside the panel; long lists have
  a search field on top: type any part of the name, in any case and without accents ("zab" finds
  "Žabljak"). The arrows, Enter and Esc work as in any list.
  **Immich stacks** (*without / with / only*): the photos Immich keeps together in a stack and
  shows as one (the Russian Immich calls them "группы"; they are not the groups of Steward). The
  stacks are read at every sync; the API key needs the permission `stack.read`: a key the app made
  gets it when you sign in with your password again, to a key you made yourself add it in Immich
  (Account Settings → API Keys). Without it a warning mark stands beside the filter: point at
  it or press it to read why the filter finds nothing and what to do; no photo is in a stack.
  In the mode **View** a stack is one tile, as in Immich: its primary photo (or the first one the
  filter keeps) with the count of its photos in the corner. Under the filter, **Stack as one
  photo** is on by default; off, every photo of a stack has its own tile, and a chip says so.
  In the mode **Work** every photo of a stack is its own
  tile with the stack mark, because each one has its own location to check.
  **360°** and **Live Photo** (*without / with / only*): the 360° photos and the Live Photos, with
  the marks their tiles bear; on the map too.
- **Place** (View): all photos, only those with a location, or only those without one.
- **Service**: **Archive** and **Locked folder** (the latter while the
  [locked folder](#the-locked-folder) is open): without them, with the other photos, or only
  them, without the timeline; with both on and either on "only", the gallery shows the archive and
  the locked folder together. In Work also **Processing errors** of the modules, by module and
  reason.

When the filters change, the gallery stays at the photo you were looking at; when the new filters
leave that photo out, at the photo taken closest to it.

**On a phone** the panel opens from the **Filters** button above the photos (with the number of
filters on) as a sheet from the bottom of the screen. The filters apply at once; the button at
the bottom shows how many photos they leave and goes back to them.

### Photos in the gallery

- **Badges** in the corner of a photo: a pin means the photo has a location; a blue clock means
  a photo with a location was taken within 15 minutes, filled when by the same camera (the
  stronger hint) and outlined when by another one, such as a phone; an orange crosshair means
  GeoCLIP has a confident guess for it; purple photos mean a confidently similar photo has a
  location; a check mark means the place of a similar photo is
  [confirmed by details](#confirmed-by-details); a play sign marks a video. The 15 minutes are a setting
  (`STEWARD_TIME_NEIGHBORS_NEARBY_MINUTES`).
- **Months and days**: within a month, the photos are grouped by the day they were taken, under
  the day of the week, the date and the number of photos.
- **The timeline** on the right shows the years. Click or drag on it to jump to a month.
- Click a photo to open its card. When you come back, the gallery opens at the same place.
- **Press and hold** a photo (mouse or finger) to see it large over the gallery, without opening
  its card; let go to close it. A video plays at once, in a loop and muted; **Settings → Gallery**
  turns its sound on (a browser may still start it muted). A 360° photo turns slowly as a sphere.
  A Live Photo plays its moving part once, muted.
- **Rest the mouse** on a photo to see its file name, when it was taken (with the day of the
  week), the camera and the size. **Settings → Gallery** turns this off; then only the file name
  is shown.

The filter and the order are kept in the address of the page, so a filtered view can be
bookmarked. The order goes everywhere the gallery does: the months and the days, the photos of a
day, **←** and **→** in the photo card, and Shift + click when choosing; **Reset** leaves it as
it is. Videos only, oldest first, is a quick way to put the videos of a few years into an album
in the order they were taken.

### Several photos at once

Hover a photo and click the circle in its top left corner to choose it (on a touch screen the
circle is always there). While some photos are
chosen, a click on another photo chooses it too instead of opening it; **Shift** + click chooses
everything from the photo clicked before (for example a series taken in a row). The circle before
the date of a day chooses all its photos at once. **Esc** or the
cross in the bar clears the choice.

A bar at the bottom shows how many photos are chosen (how many of them already have a location,
how many are videos) and what can be done with all of them. First what decides their own location
(**Set location**, **Skip for now**, **Location not applicable**), then turning them, then, apart,
what they are to other photos (**No sign of a place**):

- **Set location** opens a map like the one in the photo card: click the map, type coordinates,
  search an address, or pick a suggestion (keys **1–9**, **Enter** saves). The suggestions come
  only from what the app already knows, so they appear at once for any number of photos:
  - the places of the chosen photos that already have a location (several close to each other
    are one suggestion, "4 of the chosen photos are here");
  - the photos with a location taken just before the first chosen photo and just after the
    last one;
  - the **confident** results of the modules that already ran on the chosen photos; the same
    place for several photos is one suggestion, "for 3 photos". Nothing is run for this.

  Photos that already have a location keep it, unless you tick **Overwrite it also on the … that
  already have a location**: then the dialog is a tool to correct a wrong place on many photos.
  The save waits a few seconds, as in the card, and can be cancelled. Once saved, **Undo** in its
  notice puts back what each photo had before, except for photos whose location was changed
  since (in Immich or here).
- **Rotate left**, **Rotate right**, **Rotate 180°** turn the chosen photos in Immich, as **Save
  rotation in Immich** in the card does (an Immich edit; the original file is not changed). It runs
  in the background with its progress in a notice; you can go on working. The photos being turned
  are dimmed with a spinner in the gallery, as are the photos whose location is being saved (a
  clock while the save can still be cancelled). Videos are not turned:
  the notice says how many were left out. The API key needs the `asset.edit` permissions.
- **Add to album** (key **A**) puts the chosen photos into an album of Immich, an existing one or
  a new one. See [Albums](#albums).
- **Download** saves the originals: one photo as its file, several in one ZIP made by Immich.
  The API key needs the permission `asset.download`; without it the button is off and says so.
  The card of a photo has its own **Download** button at the top right, beside **Open in
  Immich**, and the key **Shift + D**.
  **Open in Immich** opens the chosen photo in Immich, in a new tab (only when one is chosen).
  In the mode **View** both stand beside **Add to album**; in the mode **Work** they are under
  **⋯**.
- **Take out of "…"** appears when the gallery shows one album (its filter is on, e.g. from the
  **Albums** page) and you may change it: it takes the chosen photos out of that album. They stay
  in the library; **Undo** in the notice puts them back.
- **Skip for now** and **Location not applicable** mark all the chosen photos.
- **No sign of a place** marks them as telling nothing of where they were taken (a pet, a
  document): other photos no longer get their place from them. See
  [Photos with no sign of a place](#photos-with-no-sign-of-a-place).

## The photo card

The card has three columns: the **map** on the left, the **panel** with the actions and the
suggestions in the middle, and the **photo** with its details on the right. On a narrow screen
the panel and the details share one column with tabs.

### Choose the place

There are several ways to put a point on the map:

- **Choose a suggestion**: the **Choose** button of a suggestion, or its number key **1** to
  **9**.
- **Click the map.** Drag the point to correct it.
- **Search an address or a place** in the search field (e.g. "Kotor, old town").
- **Type coordinates** in the coordinates field, e.g. `42.4249, 18.7713` (latitude, longitude),
  and press Enter.

The picked point is a pin with a green dot. The grey pin is the location the photo already has
in Immich, if any.

**Copying coordinates.** The copy button in the coordinates field copies the picked point, and
the one next to the location in the details copies the location the photo already has, e.g. to
paste it into the field of another photo or into a map site. It also works when the app is
opened over plain `http://`; if the browser still refuses, the coordinates are selected and Ctrl+C
copies them.

**Google Maps.** The button next to it opens the same point in Google Maps in a new tab:
**Google satellite** (the satellite view, close up) or **Street View nearby** (the nearest street
panorama, if Google has one there). Only the coordinates go to Google, and only when you click.

### Satellite imagery

Three satellite sources can be connected, each off until you switch it on:

- **Sentinel-2 cloudless** by EOX: no key, 10 m per pixel, a layer per year (2016–2025).
- **Esri World Imagery**: sharp (1 m or better), with your own free ArcGIS Location Platform key.
- **MapTiler Satellite**: sharp, with your own free MapTiler Cloud key (non-commercial use).

How to get the keys and switch the sources on:
[Configuration → Satellite imagery](configuration.md#satellite-imagery-in-settings).

Once a satellite source is switched on in **Settings → Map sources**, a bar above the map
chooses the **base map**: the plain **Map** (the default) or a satellite source (for Sentinel-2
also the year; the latest is shown first). Sources that cannot be used are greyed out; hover them
for the reason (no key, key not accepted, limit used up).

- **Auto** on the right of the bar shows whether the base map switches by itself. When on, the
  map shows the "far" source when zoomed out and the "near" one from the zoom set in Settings
  (by default Sentinel-2 up to zoom 13, Esri or MapTiler from 14), and the bar highlights the
  source shown now. This saves the limited tiles of the sharper sources. A source that does not
  work is skipped for the next one. Choosing a base map by hand turns Auto off. Before **Auto**
  the bar shows the current zoom and what Auto switches between ("Zoom 15 · Map → MapTiler from
  zoom 14"); hover them for what a zoom level shows. The gear after it opens these settings.
- **Labels over imagery** keeps the names of places, streets and water over the photo. Buildings,
  bridges, borders and the icons of shops and the like are not drawn over imagery.

- **Heat map** colors the map where your photos with a location are, in violet: the more photos,
  the brighter. When you know there are already many photos of a place, it helps to find it on
  the map quickly. It is off until you turn it on, and is in the bar over every map, also
  without satellite sources. Only your own photos count, the filters of the gallery do not
  apply.

- **Areas** sets how the circles of the suggestions are drawn: **Fill** (tinted, as by
  default), **Outline** (only the border, so the imagery under it stays clear) or **None**. It is
  in the bar whenever the map has such circles, also without satellite sources.

The choice is remembered in the browser. In the dark theme the imagery is not dimmed.

### Street-level images

*Beta:* the feature is new and still being tried out on real libraries; it may change, and its
matches and directions are wrong more often than the rest of the app. It is marked **beta** in the
card and in the settings.

Photos of the street taken by other people (Panoramax, Mapillary) help to tell whether a point is
the right one. Switch the sources on in **Settings → Street-level images** first (Mapillary needs
your own access token), then press **Street-level images** under the map: the images within 100 m
of the point (the one you put, or the location of the photo) appear under it, nearest first, and
on the map as green points with the way each looks. The app remembers the button for you.

- A click opens an image beside your photo; the arrow keys step through the strip. Each image says
  who took it and under which license, and links to it at its source. With more than one source
  switched on, the status line says how many images each gave (a source with nothing near the
  point says 0).
- **Put the point here** moves the point to where the image was taken and, unless it is a 360°
  panorama, takes the way it looks as the [direction](#the-photo) of the photo (±30°).
- **Compare with the photo** has a [worker](workers.md) look which images show the place of the
  photo: the most alike go first, the very same scene is marked ✓ with the number of points both
  show (from 100; *maybe* from 50), and the window draws lines between those points. Matched images
  are framed in the strip and coloured on the map (violet: the same scene, amber: maybe); the others
  fade. The direction
  then comes from the points themselves, by all the matched images together (an image alone is
  right only if the photo was taken where it was), and is said over the strip, with a warning when
  the images disagree. **Take the direction** keeps it and leaves the point where it is; **Put the
  point here** takes it with the point.
- **A 360° panorama** matched with the photo opens **As from the photo**: the part of the
  panorama where the photo looks, as wide as the photo, so that the two look alike side by side
  and the lines go only to the points that part shows. **Whole panorama** shows all of it laid
  flat, with all the lines; **Look around** shows it as a sphere, turned where the photo looks, to
  see what is beside it. A panorama not compared yet opens whole. The part is cut in the browser
  from the image already shown: nothing more is asked of the source.
- **Search around this image**, in the window of an image: the strip looks within 100 m of that
  image instead, the point of the photo staying where it is; distances are still from the point.
  Matched images stay in the strip, and **Compare with the photo** compares only the new ones —
  a match at the edge often has more around it, seen from other sides. **Back to the point**
  returns.

Only the coordinates of the point go to the sources, and only while the images are shown; the
images come through the app server and are not kept ([privacy](privacy.md)).

### Your photos nearby

*Beta*, as the street-level images. **Your photos nearby**, beside **Street-level images** under
the map, shows your own photos with a location near the point instead, with or without the photos
of your partners as the [suggestions](#suggestions) are. Many of them never come up among the
similar photos, which are chosen by how alike they look in the whole library; so these are taken
nearest first (of those about as far, the most alike first). Those that do not look alike at all
— the next room, the inside of the house instead of its yard, when the point is a few steps off —
come after the others, past a mark **less alike** in the strip. The app remembers which of the
two is shown, if any.

- The strip shows the photos already compared with this one, then the next ones not compared
  yet: 25 at a time, within 250 m. Both are in **Settings → Matching details** (100 m to 1 km; 10,
  25 or 50 at a time).
- **Compare details** has a [worker](workers.md) with the module **Matching details** compare the
  photo point by point with those not compared yet, as
  [for the similar photos](#confirmed-by-details); then **Compare N more** takes the next ones, as
  long as there are any within the radius. The very same scene is marked ✓ (*maybe* from 50
  points) and goes first; the window draws lines between the points both show. A photo compared
  before the [masks](#people-and-animals-in-the-details) of now, with 50 points or more, keeps
  its old answer meanwhile and is compared again with the next batch.
- A photo found the same scene this way is also suggested under **Similar photos** with its
  location, as if it had been found among them.
- **Put the point here** moves the point to where that photo was taken; **Open the photo** opens
  its card.

Nothing leaves the server: the photos are your own and the comparison runs on your workers.

### Save, skip or mark as not applicable

| Button | Key | What it does |
|---|---|---|
| **Save location** | Enter | Writes the point to Immich and opens the next photo. |
| **Skip for now** | S | Moves the photo out of the to-do list into *Skipped*; you can come back to it later. |
| **Location not applicable** | N | For photos where a place makes no sense: documents, screenshots, close-ups. They never come back to the to-do list. |
| **Back to the to-do list** | U | For a skipped or not applicable photo: puts it back. |

**Saving can be cancelled.** After you save, a notice in the bottom left corner counts down a few
seconds before the location is written to Immich; **Cancel** stops it. After it is written, the
notice offers **Undo**, and the card keeps a **Location history** with an **Undo the last change**
button. Undo puts back the location the photo had before (or none).

Every location the app writes gets the tag `steward/estimated` in Immich, so you can always tell
them from the ones recorded by a camera.

### People and animals in the details

The same person or dog on two photos shares many points with itself, wherever the photos were
taken. So before the details of two photos are compared, the points on the people and animals of
both are left out (masks of the module **People and animals** of the worker): what is compared is
the place. A pair compared so is confirmed from fewer shared points (80 instead of 100).

- **Settings → Suggestions → Matching details**: **Leave out people and animals** (on), what to
  leave out (people, animals; vehicles too if you like), from how many points a pair with masks
  is confirmed. While the comparisons made with other masks are made again, the panel says how
  many are left. A pair without people or animals in it keeps its answer: it is the same.
- In the window of the shared details of a pair compared with masks, the masks are drawn over
  both photos (people red, animals blue, vehicles yellow).
- **Compare again** in the block of similar photos forgets the comparisons of the photo and makes
  them again now, with the settings of now. **Status → Matching details → Forget the
  comparisons** does that for every photo.
- A photo that people or animals cover for the most part (75 % or more) says so in its details:
  there is next to no background to find a place on. The filter **Little background** of the
  gallery (mode Work) lists them.

### Suggestions

Below the actions the modules list where they think the photo was taken. Every module has its
own color and marker shape on the map, and the suggestions are numbered across all of them: the
number on the map, in the list and the key are the same.

A video gets suggestions too: the time neighbors, and similar photos and matching details by its
preview (the cover frame Immich shows); a video with a location is found as a similar one for
other photos and videos. GeoCLIP looks at photos only.

- **Time neighbors** (blue circles): photos with a location taken shortly before and after this
  one, usually during the same trip. The map shows their route: purple before the photo, orange
  after, brighter when closer in time. A suggestion "on the way between" two photos lies on the
  dashed line between them; a click near that line lands on it. Under **Devices** you can leave
  out another camera whose clock was wrong, or use **Only this camera**. A photo you saved a
  moment ago counts at once, while its save can still be cancelled.
- **GPS track** (pentagons), once you have loaded a track (see [GPS tracks](#gps-tracks)): where
  a track was at the time the photo was taken, after the shift of its camera's clock, and how
  far in time that is from a point of the track: only a track the camera is joined to for that
  day; otherwise it says that a track was there and the camera is not joined to it. The block is
  not shown while no track is loaded.
- **Similar photos** (purple diamonds): photos of your own library that look like this one and
  have a location: the same street, house or view. The thumbnails show which ones; hover a
  thumbnail to enlarge it. How sure a suggestion is depends on how alike the photos are and on
  how far apart the five most similar ones lie: in one spot, it can be trusted more; when they
  were taken in different places, the card says so above the suggestions (the same view is seen
  in many places, as a pet or a beach) and the suggestions are weaker. A photo marked as showing
  [no sign of a place](#photos-with-no-sign-of-a-place) gets its suggestions folded, with a note:
  its view tells nothing of the place. A part of the photo drawn with **R** is searched as usual.
  On a real family library about half of its suggestions were right within 1 km, and more than eight
  out of ten of its confident ones.
- **GeoCLIP** (orange squares): recognizes the place by its look, anywhere in the world. Its
  answer is an area, so the circle around it is wide.

#### Photos of partners

When someone shares their photos with you in Immich (partner sharing) and uses the app on the
same server, their photos with a location are suggestions for yours too: as time neighbors, as
similar photos, and in the matching of details. A couple taking photos on the same trip is the
usual case. Such a photo is marked with the name of its owner and has a dashed edge, and a
suggestion that rests on one says "partner's photos" with the names. A click opens its card only
to look at: a note under the photo says whose it is, and nothing of it can be changed there (no
place, turn, albums or suggestions). Their photos are only read and never changed: saving a place
for several photos leaves a partner's photo out and says so. Archived photos, the locked folder
and the trash of a partner are never used.

When the photos of partners only add noise to one photo, untick **Use partners' photos** in its
suggestions (in Time neighbors or Similar photos): its suggestions are counted again without
them. The next photo uses them again.

Who shares with you is asked of Immich at every sync and when you open **Settings → Partners**;
there each partner can be left out. The API key needs the permission `partner.read`: a key the
app made gets it when you sign in with your password again (**Sign out**, then sign in); to a key
you made yourself, add it in Immich (Account Settings → API Keys). Without it the section says so
and no partner is used.

#### Confirmed by details

Two streets of one town may look alike. **Matching details** looks closer: a worker compares
the photo with its most similar photos point by point and counts the details both show that
fit one geometry, as the same building seen from two places does. A suggestion of similar
photos whose photo shares at least 100 details with yours is **Confirmed by details**: it is
marked, counts as sure, stands first, and its block goes before the other modules, so its key
is **1**. On a real family library such a suggestion was right within 1 km 95 times out of
100; with 50 to 99 details, about half the time.

- **Click the mark** to see the two photos side by side, with lines between the details they
  share. The window can be enlarged up to four times; point at a line or at one of its ends
  to make that pair stand out. A few lines may join the wrong things: the check asks that
  the pairs fit one geometry together, not that each of them is right.
- **Hover a thumbnail** of a similar photo to see how many details it shares with the photo,
  also when they are too few to confirm anything.
- **Compare details** in the block of similar photos starts the comparison for this photo,
  ahead of the queue, on any worker; while the photo waits its turn in the background, the
  button reads **Compare now**. When nothing is confirmed, the card says so and how many
  details the closest photo shares.
- **By itself** the comparison runs for the photos without a location once their similar
  photos are found, the newest first, only on a [worker with a graphics card](workers.md):
  comparing a photo with twenty others takes a couple of seconds there and most of a minute
  on a CPU. A photo that is not confirmed is looked at again a day later: photos that got a
  location since may be similar to it now, and a comparison started from the button took only
  the five most similar ones. When you save a location, the photos without one that look like
  that photo are looked at again at once.
- **In the gallery** the filter **Confirmed by details** shows the photos without a location
  that have a confirmed suggestion: the place can be set almost without looking.

A part of the photo drawn with **R** is not confirmed by the comparison of the whole photos.
The threshold, the order and how many photos are compared are in [Settings](#settings).

**Confidence.** The bars next to a suggestion show how sure the module is: one bar is weak, two
are normal, three (green, with the word *confident*) are confident. The percentage is the
module's own score and is comparable only within one module. Weak suggestions are folded under
"*N more weak suggestions*": they usually get only the region right. The circle on the map
(and the ± distance) is how far off the suggestion may be.

Hover a suggestion in the list to highlight it on the map, and the other way round. Click a
suggestion (not its **Choose** button), or press **Shift** and its number, to move the map to it
without picking it.

**Run again** starts a module on this photo once more, ahead of the background queue (for
example after you excluded a camera). If no worker runs that module right now, the card says so
and the run waits.

**Recognize a part of the photo** (key **R** for GeoCLIP) runs the module on a frame you draw:
useful when people or a car cover most of the picture and the place is only in the background.

Modules can be hidden in the card or put in another order on the **Settings** page; a hidden
module keeps running, and a line under the suggestions lets you show it for a while.

### The photo

On a phone, move the map with two fingers: one finger scrolls the page. A video plays in the card, with the usual controls; it plays the version Immich plays in its own
app. Click a photo (or press **Z**) to see it in full size. **[** and **]** rotate it if it is on its
side: the modules started after that get it rotated. The rotation is kept only in the card until
you press **Save rotation in Immich** (photos only: a video has no rotation buttons); **Undo rotation** turns it back.
Saving the rotation needs the API key permissions `asset.edit.get`, `asset.edit.create` and
`asset.edit.delete`; keys created by Steward 0.3.0 and later have them.

A 360° photo is shown as a sphere: drag it to look around, zoom with the wheel or two fingers;
full size (**Z**) is a sphere over the whole screen. The button with a picture beside **Enlarge**
shows it flat, as the file is, and the one with a globe as a sphere again; the browser remembers
the choice. Pressing and holding a 360° photo in the gallery turns it slowly, once in 40 seconds.

A Live Photo has a button with its mark (a dashed circle around ▶) beside **Enlarge**: it plays
the moving part of the photo, muted, over the photo, which comes back when it ends.

A photo in an Immich stack shows the photos of the stack, in the mode **View** in a column
beside the photo, in **Work** in a row below it: the open one outlined, the one Immich shows
first marked 1, those with a location with a pin; each opens its card. When the open photo has a
location and some photos of the stack have none, **Save this place for N more photos of the
stack** writes it to those, as a location for several chosen photos does; the others keep theirs.

The details below the photo show when it was taken, the camera, its albums, its
[group](#groups) with a link, whether it is marked as showing no sign of a place (by you or by the
app, with **Take the mark off**), its current location and, when known, its **direction**: which
way the camera looked, as a cone on the map (from a [street-level image](#street-level-images);
kept in the app only, **Forget** drops it). The point moved a little, the direction stays: the
camera still looked the same way. Moved more than 100 m (by any means, also by undo), it is another
place, and the direction goes when the point is saved; the card says so beforehand. **No sign of a place** under the
actions marks the photo. **Open in Immich** (the arrow in the top right corner) opens the photo in Immich in a
new tab.

**When it was taken** is the time the camera clock showed. A camera that writes no time zone
leaves Immich to take its clock for UTC, and once such a photo gets a location later (in Immich, in
Steward or elsewhere), Immich shows it moved to the zone of the place: 19:34 becomes 21:34 in Rome.
Steward keeps the clock of the camera, so the photos of a camera stay in order, and the card adds
the time Immich shows ("in Immich 21:34 (Europe/Rome)"). To tell a moved photo from one whose zone
is right, Steward goes by what it saw of the photo before, by the time in the name of the file
(`IMG_20221016_162144.jpg`), or by the date in the original file. That last one reads the first
256 KB of the original, once for each such photo, and needs the API key permission
`asset.download`; without it such a photo keeps the time Immich shows.

When Steward saves or undoes a location of such a photo, it waits for Immich to read the photo
again and, if Immich moved its time, writes the date back: the clock of the camera with the offset
Immich chose for the place (`19:34:43+02:00`). Immich then shows the clock again and knows the
moment. A photo with a zone of its own, or one whose date was changed in Immich, is left alone.
Photos Immich moved earlier are listed under **Status → Times moved by Immich**; **Fix in Immich**
writes their dates the same way. Undoing a location keeps the date written.

A camera whose clock was off is lined up on [the Day](#the-day-on-the-map) by a shift of its clock;
the time with the shift can then be [written to Immich](#the-time-in-immich). The card of a written
photo says the shift and can undo it alone.

**The date of a photo** can be marked: the calendar button beside the date opens **Date of the
photo**. On top is the date, with where it comes from (the clock of the camera, or set right and
what the clock showed; the time Immich shows when it is another). Below, **How right** it is:
**Exact**, to the hour, the day, the month, the year, or **Unknown**. A photo whose date is not
exact is no neighbor in time of others (its time would lead them astray), and the Day shows it
apart or leaves it out. The pencil beside the date sets it right (a scan, a camera whose clock was
reset), in a field as exact as chosen below: the photo then lies on that date in the gallery and on
the Day, without the shift of its camera's clock, and the sync keeps it whatever Immich has; set to
the day, month or year, it keeps its time of day. Set exactly, it is a neighbor in time again. The
card marks a date set right with a pencil; **Back to the camera's date** gives it its clock again. Set to the day or better, **Write the date to
Immich** in the card writes it there as the time of the place (nothing goes by itself), and
**Undo** puts back what Immich had; Steward keeps the date set right either way. **The precision of the place** is chosen beside **Save location** (**Exact**,
**To the district**, **To the city**, **To the region**, **To the country**), and changed later under
**⋯ → Place precision**. An approximate place is no reference for similar photos or your own
photos nearby; for neighbors in time it counts with a circle of its size (about 2 km for a
district, 10 km for a city). Both marks are kept in Steward only; nothing of them goes to Immich.
The gallery filters **Date marked** and **Place approximate** find such photos, and **Mark the
date** and **Place precision** in the bar of chosen photos mark many at once.

The albums are shown as labels: a click on one shows that album in the gallery, the cross takes
the photo out of it (after asking; only in albums you may change). **Add to album** (or **A**)
puts the photo into another one.

### Keyboard keys

Press **?** in the card to see them all.

| Key | Action |
|---|---|
| 1 … 9 | Choose a suggestion |
| Shift + 1 … 9 | Show a suggestion on the map without choosing it |
| Enter | Save the location |
| ← → | Previous / next photo |
| S | Skip for now |
| N | Location not applicable |
| U | Back to the to-do list |
| Z | Enlarge the photo |
| R | Recognize a part of the photo (GeoCLIP) |
| [ ] | Rotate the photo |
| A | Add to an album |
| Esc | Back to the gallery |
| ? | The list of keys |

The keys work with any keyboard layout. A typical round: look at the map, press the number of
the right suggestion, then Enter; the next photo opens.

## The map

The **Map** page shows your photos with a location. Far out, the photos of a place are a circle with
their number; a click zooms in. The circles are counted on the server for the part of the world in
view only, so the page stays quick on a large library.

- **From zoom 5**, the photos in view are listed beside the map (under it on a phone), newest first,
  and follow the map once it stops.
- **From zoom 12**, with no more than 200 places in view, each place shows its newest photo with
  its number; the tip of the tail under the picture is where that photo was taken. A click on a picture of one photo opens it; on a picture of several, or a circle close
  up, the list shows only that place. **All in view** and **Selected place** above the list switch
  between the two.
- The filters are in the same panel as in the gallery (a sheet on a phone), with only what means
  something for photos with a location: what is in the photo, which photos (orientation, camera,
  album, period), the archive and the locked folder. The map sources, satellite imagery and the heat map are those
  of the photo card.
- Photos in the list are chosen as in the [gallery](#several-photos-at-once), with the same bar.
- Where the map is lives in the address: **Back** from a photo leads to the same place, and a view
  can be bookmarked.

## The Day on the map

*Beta.* The **Day** page shows the photos of every camera of one day on one time: those with a
location draw the way of each camera on the map, and a photo without one gets a point on that way
by its time. It is made for days when a phone recorded where you were and another camera (a
camera without GPS, a partner's phone) did not. It opens from the menu **Day** (on the latest day
with a photo without a location), from the route icon beside a day of the gallery, and from the
card of a photo.

**Who was together.** A photo without a location follows the way of its own camera. People with
cameras often walk apart and meet again, so the cameras and tracks that went together are linked
by hand, for that day only: **Links** over the time scale opens a window with

- **Seem to have been together**: pairs whose photos with a location already lie on each other's
  way (or on a track); **Link** joins them;
- **Linked**: the groups of the day. A photo of a camera in a group is set on the ways and tracks
  of the whole group; the × beside a member takes it out, **Unlink all** undoes the group;
- **On their own**: check two or more (a group too, with the box in front of it) and **Link the
  checked**; one of them has to be a camera of yours;
- **Tracks**: for each camera linked with a track, **Place on the map** puts its photos without a
  location on the track as pins to confirm, and **Time shift** moves the time of a track file.

To place a day that was partly together and partly apart, link the cameras, place the photos of
the part together, then unlink them and place the rest on their own ways. Places already set stay
when a link is undone: a photo set on a way or a track is offered to be set again only when the
clock of its camera changes. Links do not get in the way of setting clocks. A camera without photos
with a location of its own, linked to nothing, gets no point offered: link it with whom it went, or
click on the map.

The arrows beside the date go to the day before and after with photos; with **Shift** (or the
double arrows), to the days with photos without a location. The calendar beside the date shows
the days with photos only, a dot on those with photos to place. Both count the photos as the Day
lays them: with the shifts of the clocks, without the cameras you hid.

### The map, the list and the time scale

- **The map** shows the way of each camera in its color, a point for each photo with a location
  (with a dark ring when its place was set in Steward), and a hollow ring where a photo without
  a location would go. The evening before and the morning after are part of the day, so that a
  night out goes on past midnight; their photos are small and pale on the map, and so is the
  way to them.
- **The list** beside the map has three tabs: **All** the photos of the day, those **To place**,
  and those **On the map**, each with where its location comes from (the camera, set in Steward,
  just now). Press and hold a photo to see it large. A partner's photo is marked with their
  name: it is only to look at.
- **The time scale** below has a lane per camera, night and twilight behind it as the sun was
  where the photos were. The wheel zooms it; a zoomed scale moves by dragging. Each lane has
  buttons: the crosshair shows only that camera (again: all of them), the clock opens the clock
  of the camera (of a track: its time shift, in **Links**), and the eye hides the camera on the
  Day (its photos are left out of the ways and the points offered) or shows it again; **Show all**
  brings back the hidden ones. "10/100" says how many of its photos have a location. The lanes of
  linked cameras and tracks stand together, with a bracket on the left; its link opens a menu to
  unlink all of them or take one out.

A chosen photo shows its time by the clock of its camera and on the time of the day, the point
offered on the way ("On the way between … and …"), and its suggestions, as the card has them but
the weak ones left out, each with how far it is from the ways of the day. On a wide screen the
chosen photo has a column of its own. Under it are the strips of the card: **Street-level
images** and **Your photos nearby** around its pin (the point offered, or a draft); one picked
puts the photo there as a draft. A photo whose date was set right shows its time with no clock of
a camera. The map opens on the photos with a location, the points offered and the tracks of the
day.

### Placing photos

- **Set here** (or **Enter**) saves the point offered on the way, and the next photo to place is
  chosen. The circle around it on the map is how far off it may be.
- **Drag** the pin of the chosen photo, or a photo from the list onto the map, to put it where you
  want; a click on a suggestion on the map, **Here**, or its number puts it there. Such places
  are **drafts**: hollow on the map and dashed on the way, until you **Confirm** them one by one or
  **Confirm all**. The points offered for the other photos follow the drafts at once. Leaving the
  day with drafts asks first.
- **Same place** (**S**) puts the chosen photo where the last one went, with its precision.
- **Ctrl** + click or **Shift** + click checks several photos in the list; drag one of them onto
  the map, and all go there as drafts.

Every place is saved as in the card: a few seconds to cancel, then **Undo** and the location
history of the photo. Nothing is placed by itself.

### Keys

| Key | Action |
|---|---|
| N / Shift + N | The next / previous photo to place |
| 1 … 9 | Put the chosen photo on that suggestion (a draft) |
| Enter | Confirm the place of the chosen photo, or set it on the way |
| Ctrl + Enter | Confirm all the places not confirmed yet |
| S | Same place: where the last photo went, with its precision |
| Esc | Uncheck the checked photos, or let the chosen one go |
| ← → | The day before / after with photos |
| Shift + ← → | The day before / after with photos without a location |

Ctrl + click or Shift + click on tiles checks them (photos of your own whose place is not the
camera's); a checked tile dragged onto the map takes all the checked photos there, as drafts.

### The clock of a camera

Many cameras keep the time of home on a journey, or run a few minutes fast. A click on the name
of a camera on the time scale, or **Clock** beside the time of the chosen photo, opens its clock:
**−1 h**, **−10 min**, **−1 min**, **+1 min**, **+10 min**, **+1 h** or a shift typed in (**+1:07**,
**-0:05:30**, **+2d 3:00**). Two other ways to it:

- **the time the chosen photo was really taken** (*… taken at*): type it, and the shift follows; the
  quickest way when a photo shows a clock (take one of your phone's clock with the camera);
- **drag the lane** of the camera along the time scale while its clock is open, until its photos
  lie where they belong (by the minute, by five seconds with Shift); the wheel zooms in for a
  finer hand.

The shift is only tried at first: the photos of the
camera move on the scale and on the map at once, and nothing is saved. **Take into account**
keeps it for **this day**, **the journey** (the days in a row with photos of the camera), **from
this day on** or **always**. **New shift from this photo** (beside the time of the chosen photo)
starts a shift at that photo, the photos before it keeping theirs, as when a camera was set to
another zone during a journey.

The time written to Immich (**Time in Immich**) is folded under the clock until opened.

The Day helps to find the shift:

- a camera with a shift on a day near this one offers it (**Apply to this day too**, **Try**), with
  a word when the camera took nothing for days in between, as its clock may have been reset;
- where the file numbers go on while the time goes back, the clock was likely set back: **Start
  a new shift from this photo**;
- photos whose time zone is in their files (most phones) lie by the moment they were taken,
  also when the zone changed on the way; such a camera needs a shift only if its clock was wrong.

A partner's camera takes the shift its owner set, unless you set your own (**Back to the owner's**
returns to theirs). The shifts are used everywhere the time of photos is compared: Nearby in time,
the gallery mark and filter, the Day.

**When the clock changes after photos were set on the way**, their points on the way move too.
The Day then says how many photos set with **Set here** are off the way now (or would be, while a
shift is tried); **Review…** lists them, how far each would move, and sets the checked ones on the
new point. Places set by hand are never offered.

### The time in Immich

A shift of a clock stays in Steward until you write it. Under the clock of a camera, **Write the
time to Immich…** first shows what would change: how many photos of the day (or of all the photos
of its shift), a few as Immich shows them now and as it will, and those left out (videos, dates
marked approximate, dates changed in Immich, already written). Only **Write** changes the dates
in Immich: the clock plus its shift, with the offset of the zone Immich has for the photo. **Undo
the write** puts back what was there, except for photos whose date was changed since. Only your
own photos are written, never a partner's.

## GPS tracks

*Beta.* The **Tracks** page (in the menu while working) keeps the tracks recorded by a GPS
logger, a watch, a phone app or Google Timeline. The files are read on your server and never
leave it. It reads:

- **GPX** (most loggers, watches and apps: OsmAnd, GPSLogger, Strava, Komoot, Garmin and others),
  **TCX**, **KML** and **GeoJSON** (for example an export of Dawarich or OwnTracks);
- **Google Timeline**: the export of the phone (*Settings → Location → Location services →
  Timeline → Export Timeline data* on Android; in Google Maps on an iPhone), and the older
  Google Takeout (`Records.json`, the monthly files of the Semantic Location History);
- a **ZIP** of any of these (the other files in it are left out).

**Add files** (or drop them anywhere on the page) loads them **into** the device the file names, a
device you choose, or a new one you name; files dropped onto a device go into that device. Each file says what it did: how many of its points are new,
that it was loaded before, or that every point was there already.

A file seldom says which device recorded it: often only the name of the app. Such a device is
marked **New** until you **Rename** it, or **Join** it to a device you have (its files, points and
cameras go there); the next file that says the same goes to the same device. A file loaded into
the wrong device is moved with **Move to…**; deleting a file removes the points it added.

**No points twice.** The same file is refused the second time, and a device keeps one point a
second: a newer export of the same history (Google Timeline exports all of it every time) adds
only what is new. Very close points (under 5 m and a minute apart) are left out when a file is
read.

**Days and files.** A device shows its **Days**, by month, the latest open: each opens the Day,
with how many of its photos are there and how many are still to place (**Only days with photos to
place** keeps those). **Files** lists its files by month (or by loading date, or by name), with a
search by name; a file of one day opens it, a file of many (a Google Timeline) shows its days. A
device can be folded away.

**Cameras that went with it, day by day.** A track gives a point only to the photos of the
cameras joined to it for that day: on a day of the device, add the cameras you carried with it
that day (a camera, a video camera, the phone itself), any number, and take them off again at any
time; the same can be done on the Day. On another day the camera may have gone with another
device, or with none.

A track belongs to your account (partners do not see it) and goes into the backups.

### Tracks on the Day

A track gives points only to the photos of the cameras linked with it that day, in **Links** over
the time scale (see *Who was together* above). A camera whose photos with a location already lie
on the track at their times is offered there under **Seem to have been together**. For a camera
linked with a track, **Place on the map** puts each of its photos without a location where the
track was at its time, as pins not confirmed yet: look them over, move one if need be, then
**Confirm all**.

A track of the day has a lane of its own on the time scale, filled where it has points, and a
thin line on the map, broken where it has none for more than five minutes. A photo without a
location of a camera joined to it is offered the point of the track at its time: the clock of its camera with its shift,
in the time zone of the day. The chosen photo then says "On the track …", and **Set here** saves
that point; once the clock of the camera changes, the photo is offered to be set again, as one
set on the way. A photo that is outside every track is offered a point on the way of its camera,
or of the cameras linked with it, as before. When no photo of the day knows its time zone, the Day guesses the zone of the tracks
from their longitude and says so: set the clock of a camera by the track, then the guess no longer
matters.

**By the track.** In the clock panel of a camera, **By the track** looks for the shift at which the
photos of that camera with a location lie nearest a track of the day (at least two of them; the
tracks it is joined to first, else every track of the day),
from −14 to +14 hours, and says how near they are on average; it says so when a shift an hour off
fits almost as well. **Try** tries that shift like one typed in: nothing is saved until **Take
into account**. This is the quickest way to set the clock of a camera without GPS: take a few
photos with a phone that records where it is (or set two or three places by hand), load the
track, and let the track tell the shift.

**The time of a track.** A logger keeps the time of the satellites, but a file can still be off: a
format without a zone read in the wrong one, a device whose clock was set by hand. **Time shift**
in the row of the track (one per file of the day) and in the row of a file on the Tracks page
shifts all the points of the file, typed as the shift of a camera's clock (`+1:00`, `-0:30`,
`+2d 3:00`). The points move at once; a point landing on a second the device already has from
another file is left out, and the page says how many.

## Albums

The app changes albums of Immich on your click only, at once, and each change can be undone from
its notice. Photos never leave the library this way: taking a photo out of an album or deleting an
album leaves the photo where it was.

**Putting photos into an album.** **Add to album** in the bar of chosen photos, or in the details
of the photo card (key **A** in both), opens a window with your albums, the ones changed lately
first. Type to find one, or type a new name and pick **New album "…"**; the arrows and Enter work
too. A box before each album tells whether the photos are in it already: a check when all of them
are, a dash when some ("already here: 3 of 5"), empty when none. Picking an album with some of the
photos adds the others. The notice says how many were added and how many were there already;
**Undo** takes out again only the photos added now, and deletes an album made by this step.

**The Albums page** shows your albums and the ones shared with you as tiles: the cover, the number
of photos, when they were taken. A shared album has a mark; one shared with you may be changed
only if its owner made you an editor. Search by name, and sort the albums by the latest change, by
name or by when the photos were taken.

- A click on an album opens it in the gallery of the app, with all its photos and every filter
  and order of the gallery (videos only, oldest first, …). The arrow opens it in Immich.
- **New album** makes an empty one. The pencil beside the name renames an album, the bin deletes
  it after asking: for everyone it is shared with, while its photos stay in the library. Only the
  owner of an album can rename or delete it.

**The API key.** Changing albums needs the permissions `albumAsset.create`, `albumAsset.delete`,
`album.create`, `album.update` and `album.delete`. A key the app made gets them when you sign in
with your password again (**Sign out**, then sign in). A key you made yourself keeps the
permissions you gave it: add these in Immich (Account Settings → API Keys). Without them the
buttons are off, and the hint names the permission that is missing.

## Groups

The **Groups** page gathers the photos of one view by itself: the same yard, the same stretch of
beach, the same room, with a location or without. Its use is simple: when the photos with a location
agree on a spot, the others can get that place in one step. Along the way it shows places that do
not fit, and photos that tell nothing of where they were taken.

Groups need the vectors of **Similar photos**, so they need a [worker](workers.md) with that module.
The first time, the app compares every photo with the others: about 40 ms per photo, more than an
hour for 100 000 photos, in the background; the page shows how far it got. New photos are then
added on their own. Nothing is written to Immich until you save a location.

A group means "these photos look alike". That is often the same place, but it can be the same pet,
the same people or the same kind of scene. What tells you it is a place is the map: photos with a
location that lie together. A photo is in one group at most.

### The list of groups

Groups you named come first, then the largest. The views narrow the list:

- **Place can be set**: the photos with a location share one spot and others have none, the most to
  gain first. This is the place to start. It takes at least 3 photos with a location, and 70 % of
  them within 1 km of each other.
- **With photos without a location**, **With photos with a location**.
- **Spread out on the map**: the photos with a location lie more than 1 km apart. A good place to
  look for mistakes.
- **No sign of a place** and **Dissolved**: see below.

Groups in a [folder](#folders) are shown as the tile of the folder; **Without folders**, after the
line, lists all the groups. The list loads as you scroll, and coming back from a group opens it
where you left it. The pencil next to the name of a group renames it in place. Groups are chosen
with the circle on their cover, as photos are; **Into a folder** puts the chosen ones into a folder.

### The page of a group

The map shows the photos with a location; those that lie close form a number. A click on a point or
a number chooses its photos, another click takes them off the choice. Below are all the photos of the
group, with filters: **Center** (the photos closest to the rest, marked with a crosshair), **With a
location**, **Without a location** and, while some are chosen, **Chosen**. **Least similar first**
puts on top the photos that may not belong here, with a number from 0 to 1.

Photos are chosen as in the [gallery](#several-photos-at-once), and the bar at the bottom is the same,
with **Take out of the group** and **No sign of a place** added. Press and hold a photo to see it
large. A photo opened from a group goes back to it, at the same place.

### Setting the place of a group

When most photos with a location lie in one spot, the page says how many, and **Set it on … photos**
opens the location window with that spot and all the photos without a location. Look at the spot
on the map before you save: **the photos with a location can themselves be wrong**. Several wrong
ones in one place look just like a right one. The page tells how many of them were placed in
Steward, which may be a sign that the spot rests on guesses rather than on a camera. The save can be
undone like any other.

The **Set location** window suggests the spots of the group for photos you chose by hand as well, so
a group that lies in two places can be set part by part.

### Looking inside a group

Above the photos, **In a row** can be changed to:

- **By month**, oldest first. A subject may have moved: a pet in one house for years, then in
  another. Letters tell the spots apart, A being the largest, and each month shows which ones it
  has, so the border shows as A, A, A, B, B. The buttons choose the photos without a location of
  the month, of **this and earlier** months, or of **this and later** ones. **Spots:** above the
  months chooses the photos of a spot, which shows them on the map.
- **By similarity**: the group falls into scenes, by the rule of the groups made stricter. **Loose**,
  **Medium** and **Strict** are three levels; photos in no scene are under *The rest*. This is only
  a look: the group stays as it is.

### Finding what does not fit

- **Apart from the main spot**: a filter and violet points on the map for the photos more than 1 km
  from the place most of the group shares. It shows only in a group with such a place. These photos
  are not called wrong: the main spot itself may be the mistake, when most of the photos carry the
  same wrong coordinates.
- **Other groups in this spot**: other views of the same place, found by coordinates, not by
  similarity. A kitchen and a bedroom do not look alike, but they are in one house.
- **Just short of this group**: similar photos that are in no group. Choose those that belong here
  and add them, or mark them.
- **Maybe the same scene**: other groups that look like this one, with how alike they are, and
  **different places** when their main spots lie more than 1 km apart. Put them into one
  [folder](#folders) to see them together.

### Photos with no sign of a place

Some photos tell nothing of where they were taken: a pet up close, a document, a plate of food. Worse,
a pet photographed in two places links them. Mark such photos, one by one or a whole group:

- They are no longer a source of suggestions: other photos do not get their place from them.
- They link nothing, so a group that held together only through them falls apart at the next
  rebuild.
- Nothing changes in Immich, and a marked photo still gets suggestions in its own card, which says
  that it is marked.

A marked photo stays with its group, shown apart under **No sign of a place**: it was still taken
there, so **Set it on … photos** can include it. **Bring back** returns it. The view **No sign of a
place** in the list shows the marked groups and all the single photos, which can come back as
chosen, or all at once with **Bring all back**. That cannot be undone. Photos are marked from the
bar of chosen photos anywhere (gallery, map, a group, a folder) and from the photo card.

**The app marks photos too.** A photo with at least 3 of its 30 most similar photos marked by you, at
least 0.5 alike, gets the mark. Your marks count, of single photos and of whole groups; those of the
app do not, so the marks do not spread by themselves. When your marks go, so do the app's that rested
on them. In the list, **Marked by you** and **Marked by the app** (✨) tell them apart: **Confirm the
chosen** makes a mark of the app yours, **Bring back** takes it off, and the app does not mark that
photo again (nor one you took out of a marked group) until you mark it yourself. **Settings → Groups**
turns this off or sets how many marks and how alike.

**Maybe no sign of a place**, from the view **No sign of a place**, finds photos to look at; nothing
is marked until you choose:

- **By description**: the smart search of Immich finds photos that match "documents", "a dog up
  close", "food" and other ready descriptions, or your own. Only the text goes to Immich, which
  needs its smart search (machine learning) on. The ready descriptions are in English, which every
  model of Immich understands; write your own in the language of the model your Immich uses.
- **Alike but far apart**: photos whose most similar photos with a location look alike and lie more
  than 10 km apart, the same view in many places.
- **Groups scattered on the map** leads to that view of the list.

Mark what tells nothing, not everything with a pet in it: a pet that lives at one place may be just
what tells the place. If the photos with a location of a group agree on a spot, the group is useful,
whatever holds it together.

### Turned photos

The tab **Turned photos** of the Groups page lists the photos that seem to lie on their side: the orientation
module of a worker looks at every photo once, as Immich shows it. They come in two groups,
*turn right* and *turn left* (upside down only when turned on in the
[settings](configuration.md#suggestions)), the surest first, as Immich shows them now.
**Show after the turn** (orange) shows the previews as the photos would look once turned, with an
orange note above them; **Show as in Immich now** goes back. The browser remembers the choice.

Choose photos (as in the gallery, **Choose all** for a group) and:

- **Turn in Immich**: each photo is turned by the turn of its group, the same way as the rotate
  of the gallery (it keeps your other edits in Immich). Once Immich has made the new preview,
  the photo leaves the list and the modules look at it again.
- **Not turned**: the photo is right as it is (a view from above, a reflection, a picture on
  purpose at an angle) and is not offered again, unless its image changes. The notice can undo it.
  The filter **Kept as they are** shows these photos as Immich has them; **Offer again** puts the
  chosen ones back in the list.

Nothing is written to Immich until you press **Turn in Immich**.

### Folders

A folder keeps groups together: one place seen from many sides (yard, kitchen, street of a house), or
all the documents. The groups themselves do not change, and a group is in one folder at most.
**To a folder…** on the page of a group, or **Into a folder** for the groups chosen in the list,
puts them into a folder or a new one.

The page of a folder shows its groups:

- **All together**: all their photos, the map with a color per group, and the legend of the groups:
  choose some to see only their photos and points. When most photos with a location share one spot,
  **Set it on … photos** works as in a group, with the spots of the whole folder in the location
  window.
- **By group**: their tiles, renamed with the pencil, **Change the folder** and **Take out of the
  folder**, for one group or for the chosen ones.

A folder can be renamed, deleted (its groups stay) and have all its groups marked with **No sign of a
place**. Photos and groups opened from a folder lead back to it. Rebuilds keep the folders, as they
keep names.

### Changing groups

- **The name** is yours to give, in the field on top, or with the pencil on its tile.
- **Take out of the group**: the photo leaves and stops linking to that group; **Taken out** shows
  it, and **Bring back** returns it.
- **Dissolve**: the photos of the group stop linking to each other and may join other groups, or
  stay in none. The view **Dissolved** brings it back, with its name.

The groups are built again by themselves after such changes, in about a minute, as new photos come,
and once a day. What you did stays: names, folders, photos added or taken out, marks. Groups are not
merged: put groups of one place into a [folder](#folders) instead.

**Settings → Groups** sets how strict groups are, each family member on their own; a change rebuilds
them in the background:

- **Similarity of close photos**, 0.47 by default: higher gives smaller, more exact groups, lower
  gives larger ones that may mix different places.
- **Close photos needed to hold a group together**, 3 by default.
- **Only mutual neighbors**: leave it on; without it, groups can chain into thousands of photos from
  different places.

Under **No sign of a place**, the marks of the app: on or off, how many photos marked by you among
the most similar (3), and how alike (0.5); higher gives fewer marks.

Large groups whose photos lie in different places, beaches for example, are split with a stricter
similarity by themselves. **Compare all photos again** repeats the first pass and is rarely needed.
**Build the groups from scratch** removes names, your changes to groups and marks on whole groups;
marks on single photos stay, and folders stay, empty.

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

**Settings** holds the details shown over a photo of the gallery, how strict [groups](#changing-groups)
are and the marks of the app, the order of the modules in the photo card and which of them are shown,
**matching details** (from how many shared details a suggestion is confirmed, 100; whether similar photos
with a confirmed suggestion go before the other modules; how many photos a photo is compared with, 20 by
itself and 5 from the button), the [partners](#photos-of-partners) whose photos are suggestions,
and the **map sources**: satellite imagery, their keys, how many tiles the app loaded, and which
sources Auto uses far out and close up. Each family member has their own. How to get the keys:
[Configuration](configuration.md#satellite-imagery-in-settings).

**Updates** shows the version of the app and whether a newer one is out, for the whole
installation; the check can be turned off there (see [Privacy](privacy.md#what-leaves-your-server)).

## The locked folder

Photos you moved to the **locked folder** of Immich can be processed and help find places too.
Immich opens that folder only to a signed-in session with your PIN code, never to an API key, so:

1. **Connect it once**: **Settings → Locked folder**, your Immich password. The app keeps the
   Immich session it opens, not the password; you see it (and can end it) in Immich under
   *Account settings → Authorized devices*. Without a password in Immich (OAuth sign-in only) it
   cannot be connected. You need a PIN code in Immich (*Account settings → PIN code*).
2. **Open it** with the lock in the header (in the menu on a narrow screen) and your Immich PIN
   code, which goes to Immich and is not stored. Before the folder is connected the lock is faint and
   leads to its place in Settings; while the folder is open it stands out in color. After 5 wrong codes in a row the app waits
   5 minutes.
3. **It closes by itself** after `STEWARD_LOCKED_IDLE_MINUTES` (15) without a click or key press in
   the app, but not while workers have its photos (up to an hour), and when you sign out. The open
   lock in the header closes it at once.

While the folder is **open**, its photos are synced and processed, and the gallery and the map show
them with the **Locked folder** filter, with a lock on each tile. The Day and the own photos near a
point take them in among the others, with a lock too, and their time is kept as that of any other
photo: the camera clock read from the file, the date kept on it when a place is saved, the shift of
a camera clock written. While it is **closed**, they are
nowhere in the app and workers do not get them (**Status** says how many wait); they still help
other photos as similar photos or time neighbors, but such a hint shows a lock instead of the photo,
with no name and no link. Locked photos are not put into groups. A photo that leaves the timeline
while the folder is closed is hidden until it is opened again: then the app sees whether it was
moved into the folder or deleted. **Disconnect** in Settings ends the session in Immich and forgets
the locked photos.

## About

The **ⓘ** icon after the language (in the menu on a narrow screen, on the sign-in card when signed
out) opens **About**: the versions of the app, of Immich and of the workers, the license with a link
to the source code of the very version that runs, the third-party models, maps and icons, and how
to support the project. It opens without signing in too; the workers are listed only for a
signed-in user.
