# Satellite and street-level images

[← Using the app](usage.md)

What helps to find and check a point on the map of the [photo card](photo-card.md): satellite
imagery, photos of the street taken by other people, and your own photos taken nearby. Satellite
and street-level sources are off until you switch them on.

## Satellite imagery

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

## Street-level images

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
  panorama, takes the way it looks as the [direction](photo-card.md#direction) of the photo (±30°).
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

## Your photos nearby

*Beta*, as the street-level images. **Your photos nearby**, beside **Street-level images** under
the map, shows your own photos with a location near the point instead, with or without the photos
of your partners as the [suggestions](suggestions.md) are. Many of them never come up among the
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
  [for the similar photos](suggestions.md#confirmed-by-details); then **Compare N more** takes the next ones, as
  long as there are any within the radius. The very same scene is marked ✓ (*maybe* from 50
  points) and goes first; the window draws lines between the points both show. A photo compared
  before the [masks](suggestions.md#people-and-animals-in-the-details) of now, with 50 points or more, keeps
  its old answer meanwhile and is compared again with the next batch.
- A photo found the same scene this way is also suggested under **Similar photos** with its
  location, as if it had been found among them.
- **Put the point here** moves the point to where that photo was taken; **Open the photo** opens
  its card.

Nothing leaves the server: the photos are your own and the comparison runs on your workers.
