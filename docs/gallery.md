# The gallery and the map

[← Using the app](usage.md)

The gallery shows your photos by month, newest first; **Newest first** above the photos turns it
to **Oldest first** and back. In Work it shows by default the photos **without a location**: your
to-do list. Above the photos are also **Photos and videos / Photos / Videos** and the number of
photos the filters leave.

## Filters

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
  details* (see [below](suggestions.md#confirmed-by-details)) and *Located photo nearby* (a photo with a
  location was taken within 15 minutes, so the place is almost surely known). They are a good
  place to start.
- **In the photo**: *People*, *Animals*, *Vehicles* (the module `objects`) and, in Work, *Little
  background* (see [below](suggestions.md#people-and-animals-in-the-details)).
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
  [locked folder](locked-folder.md) is open): without them, with the other photos, or only
  them, without the timeline; with both on and either on "only", the gallery shows the archive and
  the locked folder together. In Work also **Processing errors** of the modules, by module and
  reason.

When the filters change, the gallery stays at the photo you were looking at; when the new filters
leave that photo out, at the photo taken closest to it.

**On a phone** the panel opens from the **Filters** button above the photos (with the number of
filters on) as a sheet from the bottom of the screen. The filters apply at once; the button at
the bottom shows how many photos they leave and goes back to them.

## Photos in the gallery

- **Badges** in the corner of a photo: a pin means the photo has a location; a blue clock means
  a photo with a location was taken within 15 minutes, filled when by the same camera (the
  stronger hint) and outlined when by another one, such as a phone; an orange crosshair means
  GeoCLIP has a confident guess for it; purple photos mean a confidently similar photo has a
  location; a check mark means the place of a similar photo is
  [confirmed by details](suggestions.md#confirmed-by-details); a play sign marks a video. The 15 minutes are a setting
  (`STEWARD_TIME_NEIGHBORS_NEARBY_MINUTES`).
- **Months and days**: within a month, the photos are grouped by the day they were taken, under
  the day of the week, the date and the number of photos.
- **The timeline** on the right shows the years. Click or drag on it to jump to a month.
- Click a photo to open its card. When you come back, the gallery opens at the same place.
- **Press and hold** a photo (mouse or finger) to see it large over the gallery, without opening
  its card; let go to close it. A video plays at once, in a loop and muted; **Settings → Gallery**
  turns its sound on (a browser may still start it muted). A 360° photo turns slowly as a sphere, once in 40 seconds.
  A Live Photo plays its moving part once, muted.
- **Rest the mouse** on a photo to see its file name, when it was taken (with the day of the
  week), the camera and the size. **Settings → Gallery** turns this off; then only the file name
  is shown.

The filter and the order are kept in the address of the page, so a filtered view can be
bookmarked. The order goes everywhere the gallery does: the months and the days, the photos of a
day, **←** and **→** in the photo card, and Shift + click when choosing; **Reset** leaves it as
it is. Videos only, oldest first, is a quick way to put the videos of a few years into an album
in the order they were taken.

## Several photos at once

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
  a new one. See [Albums](albums.md).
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
  [Photos with no sign of a place](groups.md#photos-with-no-sign-of-a-place).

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
