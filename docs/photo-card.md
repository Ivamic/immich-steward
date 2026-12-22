# The photo card

[← Using the app](usage.md)

The card has three columns: the **map** on the left, the **panel** with the actions and the
suggestions in the middle, and the **photo** with its details on the right. On a narrow screen
the panel and the details share one column with tabs.

## Choose the place

There are several ways to put a point on the map:

- **Choose a suggestion**: the **Choose** button of a suggestion, or its number key **1** to
  **9**.
- **Click the map.** Drag the point to correct it.
- **Search an address or a place** in the search field (e.g. "Kotor, old town").
- **Type coordinates** in the coordinates field, e.g. `42.4249, 18.7713` (latitude, longitude),
  and press Enter.

The picked point is a pin with a green dot. The grey pin is the location the photo already has
in Immich, if any.

### Copying coordinates

The copy button in the coordinates field copies the picked point, and
the one next to the location in the details copies the location the photo already has, e.g. to
paste it into the field of another photo or into a map site. It also works when the app is
opened over plain `http://`; if the browser still refuses, the coordinates are selected and Ctrl+C
copies them.

### Google Maps

The button next to it opens the same point in Google Maps in a new tab:
**Google satellite** (the satellite view, close up) or **Street View nearby** (the nearest street
panorama, if Google has one there). Only the coordinates go to Google, and only when you click.

Satellite imagery, street-level images and your own photos around the point help to check it:
[Satellite and street-level images](map-images.md).

## Save, skip or mark as not applicable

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

The modules propose places in the panel: [Suggestions](suggestions.md).

## The photo

- **Enlarge** (key **Z**, or a click on the photo) shows it in full size.
- **[** and **]** rotate a photo that lies on its side; the modules started after that get it
  rotated. The rotation is kept only in the card until you press **Save rotation in Immich**;
  **Undo rotation** turns it back. Saving it needs the API key permissions `asset.edit.get`,
  `asset.edit.create` and `asset.edit.delete`; keys created by Steward 0.3.0 and later have them.
- **A video** plays in the card with the usual controls, in the version Immich plays in its own
  app. It has no rotation buttons.
- **A 360° photo** is shown as a sphere: drag it to look around, zoom with the wheel or two
  fingers; full size (**Z**) is a sphere over the whole screen. The button with a picture beside
  **Enlarge** shows it flat, as the file is, and the one with a globe as a sphere again; the browser
  remembers the choice.
- **A Live Photo** has a button with its mark (a dashed circle around ▶) beside **Enlarge**: it plays
  the moving part of the photo, muted, over the photo, which comes back when it ends.
- **A photo in an Immich stack** shows the photos of the stack, in the mode **View** in a column
  beside the photo, in **Work** in a row below it: the open one outlined, the one Immich shows
  first marked 1, those with a location with a pin; each opens its card. When the open photo has a
  location and some photos of the stack have none, **Save this place for N more photos of the
  stack** writes it to those, as a location for several chosen photos does; the others keep theirs.
- **Open in Immich** (the arrow in the top right corner) opens the photo in Immich in a new tab.

On a phone, move the map with two fingers: one finger scrolls the page.

## The details of the photo

Below the photo are:

- when it was taken, and the camera;
- its albums, as labels: a click on one shows that album in the gallery, the cross takes the photo
  out of it (after asking; only in albums you may change). **Add to album** (or **A**) puts the
  photo into another one;
- its [group](groups.md), with a link;
- whether it is marked as showing no sign of a place, by you or by the app, with **Take the mark
  off**. **No sign of a place** under the actions marks the photo;
- its current location and, when known, its direction.

### Direction

The **direction** is which way the camera looked, shown as a cone on the map. It comes from a
[street-level image](map-images.md#street-level-images) and is kept in the app only; **Forget** drops it.

When the point moves a little, the direction stays: the camera still looked the same way. Moved
more than 100 m (by any means, also by undo), it is another place, and the direction goes when the
point is saved; the card says so beforehand.

## When it was taken

The card shows the time the **camera clock** showed. A camera that writes no time zone leaves
Immich to take its clock for UTC. Once such a photo gets a location (in Immich, in Steward or
elsewhere), Immich shows it moved to the zone of the place: 19:34 becomes 21:34 in Rome.

Steward keeps the clock of the camera, so the photos of a camera stay in order, and the card adds
the time Immich shows ("in Immich 21:34 (Europe/Rome)").

**When Steward saves or undoes a location** of such a photo, it waits for Immich to read the photo
again and, if Immich moved its time, writes the date back: the clock of the camera with the offset
Immich chose for the place (`19:34:43+02:00`). Immich then shows the clock again and knows the
moment. A photo with a zone of its own, or one whose date was changed in Immich, is left alone.
Undoing a location keeps the date written.

**Photos Immich moved earlier** are listed under **Status → Times moved by Immich**; **Fix in
Immich** writes their dates the same way.

**How Steward tells** a moved photo from one whose zone is right: by what it saw of the photo
before, by the time in the name of the file (`IMG_20221016_162144.jpg`), or by the date in the
original file. The last one reads the first 256 KB of the original, once for each such photo, and
needs the API key permission `asset.download`; without it such a photo keeps the time Immich shows.

**A camera whose clock was off** is lined up on [the Day](day.md) by a shift of its
clock; the time with the shift can then be [written to Immich](day.md#the-time-in-immich). The card of a
written photo says the shift and can undo it alone.

## The date of a photo

The calendar button beside the date opens **Date of the photo**. On top is the date, with where it
comes from: the clock of the camera, or set right and what the clock showed; also the time Immich
shows when it is another.

**How right** the date is, you choose below: **Exact**, to the hour, the day, the month, the year,
or **Unknown**. A photo whose date is not exact is no neighbor in time of others (its time would
lead them astray), and the Day shows it apart or leaves it out.

**To set the date right** (a scan, a camera whose clock was reset), press the pencil beside it. The
field is as exact as you chose below.

- The photo then lies on that date in the gallery and on the Day, without the shift of its camera's
  clock, and the sync keeps it whatever Immich has. The card marks the date with a pencil.
- Set to the day, month or year, it keeps its time of day. Set exactly, it is a neighbor in time
  again.
- **Back to the camera's date** gives the photo its clock again.
- **Write the date to Immich** in the card, for a date set to the day or better, writes it there as
  the time of the place; nothing goes by itself. **Undo** puts back what Immich had; Steward keeps
  the date set right either way.

## The precision of the place

Beside **Save location** you choose how precise the place is: **Exact**, **To the district**, **To
the city**, **To the region** or **To the country**. Change it later under **⋯ → Place precision**.

An approximate place is no reference for similar photos or your own photos nearby; for neighbors in
time it counts with a circle of its size (about 2 km for a district, 10 km for a city).

How right the date is and how precise the place is are kept in Steward only; neither goes to Immich.
The gallery filters **Date marked** and **Place approximate** find such photos, and **Mark the
date** and **Place precision** in the bar of chosen photos mark many at once.

## Keyboard keys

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
