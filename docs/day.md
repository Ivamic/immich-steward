# The Day on the map

[← Using the app](usage.md)

*Beta.* The **Day** page shows the photos of every camera of one day on one time: those with a
location draw the way of each camera on the map, and a photo without one gets a point on that way
by its time. It is made for days when a phone recorded where you were and another camera (a
camera without GPS, a partner's phone) did not. It opens from the menu **Day** (on the latest day
with a photo without a location), from the route icon beside a day of the gallery, and from the
card of a photo.

## Who was together

A photo without a location follows the way of its own camera. People with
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

## The map, the list and the time scale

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

## Placing photos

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

## Clearing locations

**Clear locations…** beside the date takes the locations away from the photos checked in the list, or,
with none checked, from all your photos of the day (those of the cameras you hid are left out). Copies
of a file laid on one tile are cleared with it. A partner's photos are never touched. Choose what to
clear; nothing is chosen beforehand:

- **Only those set in Steward**: a photo that had a location before Steward set one gets that back, the
  others are left without one. A location changed in Immich afterwards is not Steward's any more, and stays.
- **All but those the camera recorded**: also those set in Immich or in another app. A photo with a
  location in its file keeps it, or gets it back if another was set over it.

The window then says how many photos are without a location, how many are back to the one before, and how
many were left as they were. **Undo** puts back all of the last clear of the day, also when you come back
to the day later; photos placed again since are left as they are.

A location that is in the file itself cannot be cleared: Immich reads it from the file again. To replace
such locations by those of a track, see [Tracks on the Day](tracks.md#tracks-on-the-day).

## Keys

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

## The clock of a camera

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

## The time in Immich

A shift of a clock stays in Steward until you write it. Under the clock of a camera, **Write the
time to Immich…** first shows what would change: how many photos of the day (or of all the photos
of its shift), a few as Immich shows them now and as it will, and those left out (videos, dates
marked approximate, dates changed in Immich, already written). Only **Write** changes the dates
in Immich: the clock plus its shift, with the offset of the zone Immich has for the photo. **Undo
the write** puts back what was there, except for photos whose date was changed since. Only your
own photos are written, never a partner's.
