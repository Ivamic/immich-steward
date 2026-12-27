# Checks

[← Using the app](usage.md)

_Beta._ The **Checks** page lists photos that do not fit in the library, for you to look at. For now it
looks for one thing: places a camera seems to have jumped between. A camera is in one place at a
time, so when it is in Lisbon at 10:02, in Marseille at 10:03 and in Lisbon again at 10:04, one of
the two places is wrong: set by mistake, or recorded by a phone that lost its position for a moment.

The page looks at the photos each time you open it. It needs no [worker](workers.md), sends nothing
anywhere, and writes nothing to Immich until you ask for it.

## The list

- **Too fast**: the camera went more than 500 m away and came back within a day, and one of the two
  moves was faster than 150 km/h.
- **Maybe just a walk**: the camera went back and forth between the same two places several times,
  but slowly enough to be true.

**Repeated jumps: from** says how many times a camera has to go between the same two places to be
listed when it was never too fast: from 2 to 10, 3 unless you change it. With 2, ordinary trips
there and back show too. A single jump that is too fast always shows.

## A case

The two places are **A** and **B**, on the map, on the scale that shows how the camera jumped from
photo to photo, and on each photo. Up to ten photos before and after the jumps are there too, for
comparison. The app does not say which place is wrong: the smaller side is not always the mistake.

- **Choose all A** or **Choose all B**, or choose photos one by one, then **Set place A** (or **B**):
  each photo gets the location of the photo of that place nearest to it in time. **Undo** in the
  notice puts them all back; later, each photo has its history in the [photo card](photo-card.md).
- **Open on the Day** shows the chosen photos, checked, among everything else taken that
  [day](day.md). There they can be dragged to another point together.
- Under **⋯**: one location of your choice for all of them, and the other actions on several photos.
- **All is right**: both places are true. The case moves to the list of that name and is not shown
  again while its photos stay where they are. **Check again** brings it back.

A case set right leaves the list by itself.

## What is left out

Photos whose place you marked as known only roughly, photos whose date you marked wrong or rough,
scans, and photos with a made-up time (more than five of a camera in the very same second). Photos
of the [locked folder](locked-folder.md) take part only while it is open, and photos of partners not
at all.

Your answers and the setting are in the [backup](updating.md).
