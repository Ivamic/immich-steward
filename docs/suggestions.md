# Suggestions

[← Using the app](usage.md)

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
- **GPS track** (pentagons), once you have loaded a track (see [GPS tracks](tracks.md)): where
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
  [no sign of a place](groups.md#photos-with-no-sign-of-a-place) gets its suggestions folded, with a note:
  its view tells nothing of the place. A part of the photo drawn with **R** is searched as usual.
  On a real family library about half of its suggestions were right within 1 km, and more than eight
  out of ten of its confident ones.
- **GeoCLIP** (orange squares): recognizes the place by its look, anywhere in the world. Its
  answer is an area, so the circle around it is wide.

## Confidence

The bars next to a suggestion show how sure the module is: one bar is weak, two
are normal, three (green, with the word *confident*) are confident. The percentage is the
module's own score and is comparable only within one module. Weak suggestions are folded under
"*N more weak suggestions*": they usually get only the region right. The circle on the map
(and the ± distance) is how far off the suggestion may be.

Hover a suggestion in the list to highlight it on the map, and the other way round. Click a
suggestion (not its **Choose** button), or press **Shift** and its number, to move the map to it
without picking it.

## Run a module again

**Run again** starts a module on this photo once more, ahead of the background queue (for
example after you excluded a camera). If no worker runs that module right now, the card says so
and the run waits.

**Recognize a part of the photo** (key **R** for GeoCLIP) runs the module on a frame you draw:
useful when people or a car cover most of the picture and the place is only in the background.

Modules can be hidden in the card or put in another order on the **Settings** page; a hidden
module keeps running, and a line under the suggestions lets you show it for a while.

## Photos of partners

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

## Confirmed by details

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
The threshold, the order and how many photos are compared are in [Settings](status.md#settings).

## People and animals in the details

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
