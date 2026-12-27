# GPS tracks

[← Using the app](usage.md)

*Beta.* The **Tracks** page (in the menu while working) keeps the tracks recorded by a GPS
logger, a watch, a phone app or Google Timeline. The files are read on your server and never
leave it. It reads:

- **GPX** (most loggers, watches and apps: OsmAnd, GPSLogger, Strava, Komoot, Garmin and others),
  **TCX**, **KML** and **GeoJSON** (for example an export of Dawarich or OwnTracks);
- **Google Timeline**: the export of the phone (*Settings → Location → Location services →
  Timeline → Export Timeline data* on Android; in Google Maps on an iPhone), and the older
  Google Takeout (`Records.json`, the monthly files of the Semantic Location History);
- a **ZIP** of any of these (the other files in it are left out).

## Adding files

**Add files** (or drop them anywhere on the page) loads them **into** the device the file names, a
device you choose, or a new one you name; files dropped onto a device go into that device. Each file says what it did: how many of its points are new,
that it was loaded before, or that every point was there already.

A file seldom says which device recorded it: often only the name of the app. Such a device is
marked **New** until you **Rename** it, or **Join** it to a device you have (its files, points and
cameras go there); the next file that says the same goes to the same device. A file loaded into
the wrong device is moved with **Move to…**; deleting a file removes the points it added.

## No points twice

The same file is refused the second time, and a device keeps one point a
second: a newer export of the same history (Google Timeline exports all of it every time) adds
only what is new. Very close points (under 5 m and a minute apart) are left out when a file is
read.

## Days and files

A device shows its **Days**, by month, the latest open: each opens the Day,
with how many of its photos are there and how many are still to place (**Only days with photos to
place** keeps those). **Files** lists its files by month (or by loading date, or by name), with a
search by name; a file of one day opens it, a file of many (a Google Timeline) shows its days. A
device can be folded away.

## Cameras that went with a track

A track gives a point only to the photos of the
cameras joined to it for that day: on a day of the device, add the cameras you carried with it
that day (a camera, a video camera, the phone itself), any number, and take them off again at any
time; the same can be done on the Day. On another day the camera may have gone with another
device, or with none.

A track belongs to your account (partners do not see it) and goes into the backups.

## Tracks on the Day

A track gives points only to the photos of the cameras linked with it that day, in **Links** over
the time scale (see [Who was together](day.md#who-was-together)). A camera whose photos with a location already lie
on the track at their times is offered there under **Seem to have been together**. For a camera
linked with a track, **Place on the map** puts each of its photos without a location where the
track was at its time, as pins not confirmed yet: look them over, move one if need be, then
**Confirm all**. The pin on the lane of a track opens the window right there.

**Also photos that already have a location** (off at first) takes those along: when the track is more
precise than the phone, for example. The window says how many there are, and for how many the camera
recorded the location; under each camera it says how many of its photos were taken while the track
was not recording, and so stay where they are. They too are only pins until you confirm them, and each can be undone after.

A track of the day has a lane of its own on the time scale, filled where it has points, and a
thin line on the map, broken where it has none for more than five minutes. A break of up to an hour with the track going on
within 50 m of where it stopped is a stay, not a break: a logger that writes only on the move. A photo without a
location of a camera joined to it is offered the point of the track at its time: the clock of its camera with its shift,
in the time zone of the day. The chosen photo then says "On the track …", and **Set here** saves
that point; once the clock of the camera changes, the photo is offered to be set again, as one
set on the way. A photo that is outside every track is offered a point on the way of its camera,
or of the cameras linked with it, as before. When no photo of the day knows its time zone, the Day guesses the zone of the tracks
from their longitude and says so: set the clock of a camera by the track, then the guess no longer
matters.

### The clock of a camera by the track

In the clock panel of a camera, **By the track** looks for the shift at which the
photos of that camera with a location lie nearest a track of the day (at least two of them; the
tracks it is joined to first, else every track of the day),
from −14 to +14 hours, and says how near they are on average; it says so when a shift an hour off
fits almost as well. **Try** tries that shift like one typed in: nothing is saved until **Take
into account**. This is the quickest way to set the clock of a camera without GPS: take a few
photos with a phone that records where it is (or set two or three places by hand), load the
track, and let the track tell the shift.

## The time of a track

A logger keeps the time of the satellites, but a file can still be off: a
format without a zone read in the wrong one, a device whose clock was set by hand. **Time shift**
in the row of the track (one per file of the day) and in the row of a file on the Tracks page
shifts all the points of the file, typed as the shift of a camera's clock (`+1:00`, `-0:30`,
`+2d 3:00`). The points move at once; a point landing on a second the device already has from
another file is left out, and the page says how many.
