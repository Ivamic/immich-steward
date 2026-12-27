# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). While the version is 0.x, anything may change
between releases.

## [Unreleased]

## [0.21.0] - 2026-12-27

### Added

- **Clear locations on the Day**: of the photos checked, or of the whole day. Either only those set in
  Steward, with the location from before back, or all but those the camera recorded. The clear is undone
  as a whole, also later.
- **Place photos by the track**: a window of its own, opened by the pin on the lane of a track on the
  Day. It lists the photos by camera, says what the track cannot place and why, and shows the chosen
  ones on the map before anything is saved. Photos that already have a location can be taken too:
  they are off until you check them, with how far the track moves them.
- **What is new, in the app**: a few points in your language, offered in the header after an update
  and, from the next version on, before it, with those of the versions you skipped. Later they are in
  **Settings → Updates**. They come with the app, or from the same address the update check asks.
- **Checks**: a page with the places a camera seems to have jumped between, too fast to be true or
  over and over. Look at both on the map, put the photos at the right one, open them on the Day, or
  say that all is right. How many repeated jumps count is a setting.

### Changed

- A break of up to an hour in a GPS track that goes on within 50 m of where it stopped counts as a
  stay: photos taken then get a point too.
- On the Day, the GPS tracks linked with cameras are above them, on the time scale and in **Links**.
- The pages still being tried out (**Day**, **Tracks**, **Checks**) are marked **β** in the menu.
- Every pop-up notice can be closed, also while a location is on its way: it is saved all the same,
  and the notice comes back only if that fails.

### Fixed

- **A restored backup knows which dates are already written to Immich.** Backups left out the dates
  written with the shift of a camera clock: after the database was lost and restored, the Day
  showed those photos shifted twice and offered to write the shift again, on top of the first. The
  dates written and what they replaced are now in the backup, so undo works after a restore too.
  Backups made before do not have them; the restore says so, and the dates of the same photos must
  not be written again after it.
- Partners left out of the suggestions stay so after a restore.
- The Day no longer shows a location as set in Steward after it was changed in Immich.

### Security

- Workers: Transformers 5.27, for CVE-2026-145808. The part of it concerned, a server for models, was
  never started by the worker. New versions of Transformers also fetch code from Hugging Face and run
  it unless told not to; the worker tells them not to and downloads only the weights of the models.
- Pillow stays at 13.0.0, which has CVE-2026-137940 and no fix yet: it is in `ImageMath`, which
  neither the app nor the worker uses.
- Building the web UI: postcss-selector-parser 7.2.1, for CVE-2026-144684 (not part of the app).

### Documentation

- The guide [Using the app](docs/usage.md) is split: a short start with the first photos, and a page
  for each part of the app. The names of two buttons in it are those of the app again.

## [0.20.0] - 2026-12-22

### Added

- **Previews in JPEG XL**, which Immich 4 suggests, are read by the app and by the workers. The
  workers need an update for it; an older one keeps working with JPEG and WebP previews.
- Something small for the holidays, through 15 January.

### Changed

- The strip of a video, with its length, runs along the top of the tile. The markers at the bottom,
  such as the location, are now level on all the tiles of a row.
- What could not be read is told with a **Try again** button, in the gallery, on the map, on the photo
  card, the Day, the tracks, the albums and the groups. An answer that does not come within a minute
  is told too, instead of a page that loads forever.
- A tab left open during an update of the server loads the new version with the next page opened in
  it, once nothing is on its way to Immich.

### Fixed

- **A location could be saved to the photo shown before.** When the server was slow and you had gone
  on to the next photo, the card still worked on the one before until the answer came: a location,
  a mark, a turn or "Skip" went to it. The card now changes only the photo it shows, and a late
  answer for another photo is dropped.
- The gallery could show the photos of the filter chosen before, when its answer came last. The
  requests nobody waits for any more are cancelled, so they no longer hold up the others.
- A server that is starting or out of reach is no longer taken for a sign-out: the page says so, and
  comes back by itself.
- An answer that is not from Steward, such as a page of a proxy in front of it, is an error, not an
  empty gallery.
- A page whose code could not be loaded says so in your language, with a button to load it again.
- **A tab used for long grew heavy.** Each visit to the gallery left its tiles in the memory of the
  browser when thumbnails were still loading as you left it.
- The menu item Day could take you to the latest day after you had already gone to another page.
- The button that sets the place for the photos of a group no longer reads "Set it on 1 photos".
- A model that breaks down and gives NaN or infinity instead of numbers is told as such in the list
  of failed photos, and such numbers can no longer get in the way of writing to the database.

### Security

- Build tools updated: vite (a development server open to the network) and semver. Neither is part
  of the released images.

### Documentation

- The README is much shorter and starts with what Steward does. How to build the app and take part
  is in the new [CONTRIBUTING.md](CONTRIBUTING.md).
- Privacy: the list of what the app writes to Immich now names dates, albums and the API key too.

## [0.19.3] - 2026-12-19

### Added

- **Immich 4.** Steward works with Immich v4.x as well as v3.x; before, signing in to Immich 4
  was refused as an unsupported version. Places, dates and the permissions of the app's API key
  are now changed with `PATCH`, the method Immich 4 documents and every Immich 3.x takes too.
  An Immich user without a name (Immich 4 sends none) gets their email as the name in Steward.
  Checked against real Immich 3.4.3 and 4.0.0: places, dates, password sign-in, the API key
  and the locked folder.
- **Why some photos of the Day cannot be ticked.** Under the list of the Day a line tells it, only
  when such photos are in the tab: a photo with the location from the camera is dragged one at a
  time, and the location of a partner's photo is only to look at.

### Immich 3 stays supported

Steward keeps working with Immich 3. From 0.19.3 on, releases are tried by hand on Immich 4, and
Immich 3 is checked by automated tests against a real Immich 3 server before each release:
places, dates, password sign-in, the API key and the locked folder.

### Documentation

- Troubleshooting: what to do when the workers cannot read any photo because Immich makes its
  previews in JPEG XL, which Immich 4 suggests.
- Workers: regenerating all thumbnails in Immich makes the modules look at every photo again.

## [0.19.2] - 2026-12-16

### Added

- **One precision for all the places not confirmed yet.** The bar of the drafts on the Day has the
  precision picker: the choice goes to every draft and is saved with them. It reads "Different"
  while the drafts have different precision.

### Fixed

- **Photos of the locked folder on the Day** ([#43](https://github.com/Ivamic/immich-steward/issues/43)).
  While the folder is unlocked, they stand in line with the other photos of the day, with a lock on
  the tile. Your own photos near a point take them in too.
- **The time of a locked photo is kept as that of any other**, while the folder is unlocked: the
  camera clock is read from its file, its date is kept on that clock when a place is saved, and
  the shift of a camera clock is written to it and undone. A photo of a folder locked meanwhile is
  left for the next time.
- While places not confirmed yet were on the Day, the points offered to the other photos were
  taken from the way of any camera; they keep to the photo's own camera and the cameras linked
  with it again.

## [0.19.1] - 2026-12-14

### Added

- **Coordinates on the Day.** A field under the chosen photo takes the coordinates of a place, typed
  or pasted: the photo goes there as a place not confirmed yet, and Enter confirms it.
- **One line for cameras linked together.** Besides the line of each camera, a group of linked
  cameras gets one wide, pale line through all their photos by time. It is turned on and off in
  the Links window.

### Fixed

- A place saved on the photo card shows on the Day at once when you come back, not only after the
  few seconds to cancel are over; the Day loads again once it is written or undone.
- Long camera names in the Links window no longer run over each other.

## [0.19.0] - 2026-12-13

The day and its clocks. A new page lays the photos of every camera of a day on one time, so that
the way of a phone gives a place to the photos of a camera without GPS; the clocks of the cameras
are lined up there, and the time with the shift can be written to Immich. GPS tracks can be loaded and
give a place at the time of a photo. Your own photos near a point join the matching of details.

### Added

- **Your photos nearby** (*beta*), a tab beside the street-level images under the map of the
  card: your own photos with a location near the point, nearest first, compared with the photo
  point by point on a worker (module **Matching details**) a batch at a time; the radius (250 m)
  and the batch (25) are in **Settings → Matching details**. A photo found the same scene is also
  suggested under **Similar photos**.
- **The Day on the map** (*beta*), a new page (menu **Day**; the route icon beside a day of the
  gallery and in the card of a photo): the photos of every camera of a day on one time. The
  ways of the cameras on the map, a point offered on the way for each photo without a location
  (set by hand, saved and undone as always), and a time scale with a lane per camera, the
  evening before and the morning after included, night and twilight behind it as the sun was
  where the photos were. Arrows go to the days next to it (with Shift: the days with photos
  without a location). A camera can be hidden to work with the others; the list beside the map
  shows all the photos of the day, those to place and those on the map, with where each
  location comes from (the camera, set in Steward, just now); a long press shows a photo large.
  The chosen photo and its buttons stay in view while the list scrolls, and the page fits the
  window with the time scale. Choosing a photo keeps the zoom of the map. The cameras are
  listed on the time scale: their circle shows or hides one, their name sets its clock, with
  how many of its photos have a location ("10/100"). A photo is put on the map by dragging its
  pin, or its tile from the list; a click elsewhere on the map lets the photo go. Places put so
  are drafts, hollow on the map and dashed on the way and the scale, until confirmed one by one
  or all at once; the points offered for the other photos follow them at once, and they
  outlive a reload of the page. Leaving the day with drafts asks first. The chosen photo is
  marked plainly in the list and brought into view, with its thumbnail beside its buttons; a
  photo dragged from the list goes as a pin with it in its head, and the pin on the map shows the
  photo too (**Photo on the pin**, off for a plain pin). A calendar goes to a date: the days
  with photos only, counted as the Day lays them (the shifts of the clocks, the cameras left
  out), a dot on those with photos without a location.
- **GPS tracks** (*beta*), a new page (menu **Tracks**, while working): files of a logger, a
  watch, a phone app or Google Timeline — GPX, TCX, KML, GeoJSON, the Timeline export of the
  phone (Android and iPhone) and the older Takeout (`Records.json`, Semantic Location History),
  one by one or in a ZIP — read on the server only, nothing leaves it. A file seldom names its
  device: the next file that says the same goes to the same device, a new one is marked so until
  you name it or join it to one you have; a file can be moved to another device or deleted with
  the points it added. The same file twice is refused, and a device keeps one point a second, so
  a newer export of the same history adds only what is new. The cameras that went with a device
  on a day are joined to it for that day (any number, and taken off again), on the page or in
  **Links** on the Day, which offers a camera whose photos already lie on the track;
  a track gives a point only to the photos of the cameras joined to it that day, and **Place on the
  map** beside such a camera puts all its photos without a location on the track as pins to
  confirm. The days of a
  device are listed by month, each opening the Day and saying how many of its photos are still to
  place; the files are grouped by month, sorted and found by name, and files dropped anywhere on
  the page (or onto a device) are loaded. On the Day, a track has a lane over the cameras and a thin line
  on the map; a photo without a location is offered the point of a track at its time (after the
  shift of its camera's clock), set by hand as always and offered again once the clocks change.
  **By the track** in the clock panel of a camera finds the shift that lays its photos with a
  location on a track, and tries it when asked. The card suggests the point of a track as a
  module of its own (**GPS track**). The tracks go into the backups. A track whose time is off (a
  zone taken wrong, a clock off) is shifted as the clock of a camera: **Time shift** in the row of
  a file and beside the track in **Links** on the Day moves its points at once.
- **Camera clocks:** how far off the clock of a camera is, tried on the Day at once and taken
  into account for the day, the journey, from the day on or always; set by buttons (by the hour,
  ten minutes or a minute), typed, by the real time of a photo typed in (the shift follows, and
  the time follows the shift), or by dragging the lane of the camera along the time scale; a clock that goes off day
  by day; the shift of a day near offered (with a word when the camera took nothing for days
  between); where the clock seems set back within a day (the file numbers go on, the time goes
  back), a new shift from that photo; **New shift from this photo** beside a chosen photo starts a
  shift there by hand (a camera set to another zone during a journey), tried on the photos from
  it on, those before keeping theirs. A partner's camera takes the shift its owner set unless
  you set your own. Nothing is written to Immich.
- **Photos with their time zone lie by the moment they were taken:** on the Day, in its
  calendar, in Nearby in time and in the mark and filter "nearby in time" of the gallery, a
  photo whose zone is in its file (most phones) is laid by
  when it was taken, in the zone of the day, so a phone that changed its zone on the way (a
  flight) stays in order without a shift; its clock panel says so. Cameras without a zone go by
  their clock and its shift as before.
- **Nearby in time** (the card, the chosen photos, the mark and filter of the gallery) takes the
  shifts of the clocks.
- **The date of a photo** can be marked wrong, or approximate to the day, the month or the year
  (the calendar button beside the date in the card; **Mark the date** for the chosen photos; a
  filter of the gallery). Such a photo is no neighbor in time of another; on the Day, one right
  to the day is shown apart, at no time of it. Kept in Steward only. The window shows the date and
  where it comes from, and below how right it is; the pencil beside the date sets it right,
  exactly, to the hour, the day, the month or the year: the gallery, the Day
  and Nearby in time take it, without the shift of its camera's clock, and the sync keeps it. Set
  to the day or better, **Write the date to Immich** in the card writes it there too, and undoes it.
- **Place precision:** a place can be marked right only to the district, the city, the region
  or the country, when it is saved (beside **Save** in the card, in the place of the chosen
  photos, beside **Place here** on the Day) or later (the card; **Place precision** for the
  chosen photos; a filter of the gallery). Nearby in time and the Day take such a photo with a
  circle of its size (about 2, 10, 100 or 300 km); Similar photos, Matching details and Your
  photos nearby do not take it as a reference. Kept in Steward only.
- **The camera clock is kept** when Immich moves a photo in time. A camera that writes no
  time zone leaves Immich to take its clock for UTC; once such a photo gets a location (in
  Immich, in Steward or elsewhere), Immich moves its time to the zone of the place, 19:34
  becoming 21:34 in Rome. Steward now keeps the clock of the camera, so the photos of one camera
  stay in order beside each other and beside the other cameras: the gallery, the Day, the
  calendar and Nearby in time. The card of such a photo says the time Immich shows. Whether a
  photo was moved is told by what Steward saw of it before, the time in the name of the file
  (`IMG_20221016_162144.jpg`), or the date in the original file, read from its first bytes when
  the API key has the optional `asset.download` permission; without it, a photo nothing else
  tells about keeps the time Immich shows.
- **The time stays put in Immich when Steward sets a location.** After a location is saved or
  undone in Steward (the card, the chosen photos, the Day), Steward waits for Immich to read the
  photo again; if Immich moved the time of a photo without a zone of its own, Steward writes its
  date back as the clock of the camera with the offset Immich chose for the place
  (`19:34:43+02:00`), so Immich shows 19:34 again and knows the moment. Photos with a zone of their
  own, or whose date was changed in Immich, are left as they are. Photos Immich moved before are
  listed under **Status → Times moved by Immich**, with **Fix in Immich** to put their clocks back
  the same way.
- **Each camera on its own way on the Day, and who was together:** a photo without a location
  follows the way of its own camera. **Links** over the time scale joins cameras (yours and a
  partner's) and tracks that went together into groups for the day: a photo of a camera in a
  group is set on the ways and tracks of the whole group. Pairs whose photos already lie on each
  other's way are offered; a member is taken out or a group undone in the window or from the
  bracket beside the lanes of the group, which stand together on the scale. Places already set
  stay when a group is undone (they are offered again only when the clock changes), so a day
  partly together and partly apart is placed in two steps. Each lane has buttons for only this
  camera, its clock and hiding it.
- **Street-level images and your photos nearby on the Day:** the column of the chosen photo has
  the strips of the card, around its pin; one picked puts the photo there as a draft. The map of a
  day opens on its tracks too, so a day without a photo with a location shows where it went.
- **The suggestions of a photo on the Day:** a photo chosen without a location shows its strong
  suggestions under it (as the card has them, the weak left out), numbered as their markers on
  the map, each with how far it is from the ways of the cameras that day and the photo it rests
  on (a click shows it large); **Here**, a click on its marker or its number on the keyboard puts
  the place there, to confirm as any other. A chosen photo clicked again lets go. On a wide screen
  the chosen photo has a column of its own beside the list (four tiles across), so its
  suggestions and the list both keep their room.
- **Placing photos on the Day by keys and together:** **N** and **Shift+N** choose the next and
  the previous photo to place; **Enter** confirms the place of the chosen photo or sets it on the
  way; **Ctrl+Enter** confirms all; **S** (**Same place**) puts the chosen photo where the last
  one went, with its precision; **Esc** lets go. Ctrl+click or Shift+click checks photos in the
  list, and a checked tile dragged onto the map takes them all there, to confirm as any draft.
  The circle of how exact a place is shows around the chosen photo (a place right only to the
  district, the city…, or the point offered on the way). A suggestion "nearby in time" that rests
  only on photos of the same camera lying on its way that day is left out there: the way shows as
  much; those of another camera stay. The arrows to the days next to one, the first and the last
  day, and the day the page opens on lay the photos as the calendar does (the shifts of the
  clocks, the cameras hidden, the dates marked rough), so they no longer lead to an empty day.
  The photos of the evening before and the morning after are small and pale on the map, and so
  are the ways to them, so that where the day starts and ends shows.
- **Photos set on the way, set again once the clocks change:** a photo set with **Set here** (or
  Enter) on the Day remembers it; when the clock of a camera is changed later and the way goes
  elsewhere at its time, the Day says how many such photos are off the way (or would be, while a
  shift is tried) and **Review…** lists them, how far each would move, to set the checked ones
  on the new point. Their new points show as rings on the map. Nothing moves by itself; places
  set by hand are never offered.
- **The time with the shift of the clock, written to Immich** (by a button, not by itself): under
  the clock of a camera on the Day, **Write the time to Immich…** shows first how many photos of
  the day (or of the whole shift) would change, by day, a few as they are and as they will be,
  and those left out (videos, rough dates, dates changed in Immich, written already); **Write**
  then sets their dates in Immich to the clock plus its shift, with the offset of the zone Immich
  has for each. **Undo the write** puts back what Immich showed, unless a date was changed since;
  the card of such a photo says the shift written and can undo it alone. Steward keeps the clock
  of the camera, so the Day lays the photos as before. Your own cameras only.
- **The time scale of the Day** keeps its hours in place while the cameras below scroll, so many
  cameras no longer squeeze the map; the cameras can be ordered (by photos, by name, by the first
  photo). The crosshair beside a camera (or Alt with a click on its circle) shows only that camera,
  again all of them; **Show all** brings back the hidden ones. A zoomed scale moves sideways by
  dragging, by Shift with the wheel or by the sideways wheel. The camera of a partner is marked
  with their name, and so is a partner's photo in the list of the day, which is only to look at
  and cannot be dragged; a partner's photos without a location are left out of the Day and its
  calendar, as they tell nothing there (a partner's camera shows how many photos it has); the hidden cameras go below the others, and a camera hides or shows at once.

## [0.18.0] - 2026-12-09

The gallery: its tiles and its timeline. One photo tile everywhere, a view of the gallery to
choose, a scrubber that stays smooth in a large library, Immich stacks, 360° photos as a sphere,
Live Photos that move, and downloading.

### Added

- **Download and Open in Immich** for the chosen photos: one photo comes as its original file,
  several as one ZIP made by Immich (the API key needs `asset.download`; without it the button
  says so). In the mode "View" they stand beside "Add to album", in "Work" under "⋯". The
  card of a photo downloads its original too, from a button beside "Open in Immich" or with
  Shift + D.
- **An Immich stack as one photo:** in the mode "View" a stack is one tile, its primary photo
  (or the first one the filter keeps) with the count of its photos, as Immich shows it; the
  check box "Stack as one photo" under the filter "Immich stacks", on by default, shows every
  photo when off. In "Work" every photo of a stack is there, marked, never joined.
  The card of a photo in a stack shows its photos (in "View" in a column beside the photo, in
  "Work" in a row under it; those with a location bear a pin), and when the open photo has a
  location it offers to save it for the photos of the stack that have none.
- **Live Photos move:** the card plays the moving part from a button with the Live mark, and
  pressing and holding one in the gallery plays it once, muted.
- **360° photos as a sphere:** the card shows a 360° photo as a sphere to look around in (drag,
  wheel, two fingers), full size too; a button shows it flat instead, and the browser remembers
  the choice. Pressing and holding one in the gallery turns it slowly. The viewer (Photo Sphere
  Viewer with three.js, MIT) loads with the first 360° photo only.
- **Filter "Immich stacks"** in "Which photos" (without / with / only): the photos Immich keeps
  together in a stack. Every sync reads the stacks of Immich; the API key needs the optional
  permission `stack.read`, which a key made by the app gets at the next sign-in with the password.
  Without it a warning mark beside the filter tells why it finds nothing and what to do.
- **Filters "360°" and "Live Photo"** in "Which photos" (without / with / only), in the gallery
  and on the map, each with the mark its photos bear on the tiles.
- **A 360° street-level panorama as from the photo:** in the window of a panorama matched with
  the photo, **As from the photo** shows the part of it where the photo looks, as wide as the
  photo (cut in the browser, with the lines of the points both show); **Whole panorama** is the
  flat view as before; **Look around** shows it as a sphere turned the same way.
- **A mark in the menu when the server has a problem:** beside **Status**, red when something
  does not work (the core, Immich, the database, pgvector), amber when a setting of the server
  should change; on a phone on the menu button. The state is checked every few minutes.
- **The database running out of shared memory** is recognised: PostgreSQL in Docker has 64 MB
  of `/dev/shm`, and a large query of the gallery beside the work of the workers could need
  more and fail with "could not resize shared memory segment". The page says so in words
  instead of "Something went wrong", the log tells what to do, and **Status** counts these
  failures since the database started, with the line to add to `compose.yaml`.
- **A new image of the database with other rules of sorting text** (a new C library in
  `pgvector/pgvector`, "collation version mismatch" in its log) is handled: the core rebuilds
  the indexes that depend on these rules when it starts and records the new version. If it
  cannot, **Status** shows the two commands to run.

### Changed

- **Processing is now Status**, and is in the menu in both modes: the state of the server comes
  first (the core, Immich, the database), then the library and the workers. The old address
  `/processing` leads to it.
- **`compose.yaml` gives the database 256 MB of shared memory** (`shm_size: 256mb`).
- **Map, close up:** a picture of a place has a tail under it, and the tip of the tail is where
  the photo was taken (the middle of the picture was, with nothing to show it).
- **Choosing and the actions on the chosen photos:** the circle that chooses a whole day stands in
  the margin left of the date and shows when only part of the day is chosen. The bar of actions
  stands in the middle of the gallery, not of the window. In the mode "Work" it opens with the
  location actions (set a location, skip, not applicable, no sign of a place), then the album,
  then the turns; in the mode "View" the album comes first and the rest sits under "⋯".
- **The header:** the account is a circle with the first letter and the name, with sign out in
  its menu; the buttons follow in the order mode, locked folder, language, theme, about. In a
  narrow window the menu ☰ starts with the account and sign out, and scrolls when taller than
  the screen.
- **The photo card on a medium screen** (about 800 to 1280 px) shows the photo on top of the
  side column, above the coordinates, instead of in the other tab, now called "Details". A 360°
  photo turns slowly when it opens, until you touch it, so that it is seen to be a sphere.
- **The gallery stays at the photo you look at** when it is laid out again: a new size, shape or fit
  of the tiles, the filter panel folded or unfolded, a narrower or wider window. The scrubber on
  the right sets off the year you are in, always shows the newest year, and measures its marks once the gallery has settled
  rather than on every frame.
- **The view of the gallery:** a slider of five steps sets the size of the tiles, which now fill
  the row; the tiles are square or 4:3; the photo fills its tile, cropped, or fits in it whole.
  Kept in the personal settings. The small and the large square at the ends of the slider step
  the size down and up. On a phone the view opens in a sheet from the button beside the
  order, and the steps are six to two columns (three, as before, by default).
- **One photo tile everywhere:** the gallery, the page of a group, the candidates, the turned
  photos, a folder and the photos marked for the trash show a photo the same way. The kind of
  media is told by the edge of the tile: a video by a dark strip along the bottom with ▶ and its
  length, a panorama and a 360° photo by dark sides; a Live Photo and a 360° photo also get the
  mark Immich gives them top right (a dashed circle around ▶, an arrow around). Each corner has
  one job: the check top left, the mark and a problem top right, the hints bottom left (strongest first, up to three, then
  "+N"), a state bottom right. A marker is drawn only for the exception: "has a location" shows
  only where photos with and without one are mixed. A small tile keeps the strongest hint alone,
  in the shape its module has on the map.
- **Thumbnails of the gallery load as the browser needs them:** only those near the screen are
  asked for, and one still loading when its month leaves the page is dropped, so the server no
  longer asks Immich for a thumbnail nobody waits for. Scrolling, jumping and dragging along the
  scrubber through a large library are as smooth as in 0.17.
- **Dragging along the scrubber fast** no longer fetches and draws the months flying by: they
  show their heading and wait, and the photos come where the drag stops, even while still held.
- **Thumbnails, album covers and videos no longer hold a connection to the database** while
  Immich is asked: a quick scroll took all of them, and the rest of the app (the gallery, the
  workers) waited.
- **A location saved or undone** now brings the photos like it up to date at once, in the
  background, and the request no longer waits for that. The badge and the filter "similar with a
  location" of those photos change right away instead of after the daily pass, and their
  comparisons of details go ahead of the rest of the background queue. Photos of partners who
  take your photos as suggestions are looked at too.
- **Status page (Processing before), Matching details:** the card tells which workers compare in the background
  (those with a graphics card) and which take only the comparisons started by hand, warns when no
  worker with a graphics card is connected or it is outside its hours, and sums up what the
  locations saved in the last 24 hours queued.

### Fixed

- **Street-level images compared up to 15 times faster where most are 360° panoramas** (needs the
  worker of this release): the worker gave the model all the views at once, eight of each
  panorama, 321 for 40 panoramas. That took 6.6 GB on a graphics card of 6 GB, which Windows then
  spills to the memory of the system, and the comparison took one and a half minutes instead of
  ten seconds; on a server without a graphics card, as much of its memory. Now 32 at a time, the
  same answers.
- **Matching details:** a photo whose comparison was already waiting in the queue missed a photo
  like it that had just got a location, and was compared with it only a day later.
- A failing step of the background scheduler no longer keeps the steps after it from running.

## [0.17.1] - 2026-12-07

### Fixed

- **Matching details: photos with nothing left to compare with** no longer stay among the
  errors for good. A photo whose comparison had failed (e.g. when the GPU of its worker stopped),
  and whose similar photos were all compared since, was queued by neither **Run again** nor the
  background pass; now it is noted as looked at and leaves the errors.

### Security

- Dependencies were checked before the release (pip-audit, pnpm audit): `filelock`, used by the
  worker's models, was updated to 4.3.3 (30 advisories, all needing another local account with
  access to the lock directory; none reachable in the worker).

## [0.17.0] - 2026-12-06

The filters of the gallery in a panel of their own.

### Added

- **The filter panel** on the left of the gallery, in sections: Sets, To do, Hints, In the photo,
  Which photos, Service, and in View a Place section. Each section shows how many of its filters
  are on and resets alone; the panel folds into a strip of icons and finds a filter by name or by
  what it does (key **/**). The filters on are chips above the photos.
- **Without / with / only**, all three in view, for every mark: a filter can now leave photos
  out, e.g. the photos with people.
- **Sets:** ready ones in Work (a place can be set, problems, without location with people) and
  your own, saved under a name, with their number of photos.
- **New filters:** orientation (landscape, portrait, square), several cameras at once, **Not in an
  album**, vehicles, *At least one of the hints below*, the period by a preset or a year of the library; in
  View, all photos / with a location / without one. Albums shared with you show their owner.
- **To do** shows the number of photos of each group under the other filters.
- **The first visit** asks whether to open View or Work.
- **On a phone** the filters open as a sheet from the bottom, large enough for a finger, and the
  filters, the type and the order are one row.

### Changed

- **The map** has the same panel, with what means something for photos with a location; it now
  also filters by people, animals and vehicles.
- **When the filters change** the gallery stays at the photo you were looking at, or at the photo
  taken closest to it when the new filters leave it out.
- **The sync** keeps how long a video plays, the video part of a Live Photo and 360° photos, and
  the sides of a photo after its rotation; the first sync after the update reads the whole
  library again.
- **The log of the matching of details** says how many photos each pass looked at, not only how
  many it queued.

### Fixed

- **The title of the browser tab** no longer stays "About" after leaving that page.
- **A photo turned from the gallery** keeps its mark until its new thumbnail is drawn; it showed
  the old one for a few seconds.
- **The heading of every day** has its year.
- **The dates of the albums** and the number of photos follow the language of the app, not of
  the browser.
- **A button that is on** (e.g. the orientation chosen) looks as a chip that is on, everywhere.

## [0.16.0] - 2026-12-05

Photos of partners as suggestions, and faster matching of details.

### Added

- **Photos of partners** (Immich partner sharing) serve as suggestions in Time neighbors, Similar
  photos and the matching of details, when the partner uses the app on the same server. They are
  marked with the partner's name, open only to look at, and are never changed; archived, locked
  and trashed photos are not used. **Settings → Partners** lists them and can leave each one out;
  a single photo can do without them (**Use partners' photos** in its suggestions). Needs the API
  key permission `partner.read`.
- **Processing page:** each worker from 0.16 on shows the state of its cache (memory and disk
  against their limits, hits in the last hour and since the start).

### Changed

- **A comparison of details started by hand** waits for a worker with a graphics card while one
  is online, instead of going to whichever worker asks first.

### Performance

- **Queuing the matching of details** costs about half as much (one search of similar photos per
  photo instead of two); comparisons redone with new masks are queued after the new photos.
- **A worker does not download the photos it already knows:** photos to compare with come with a
  fingerprint, and the worker downloads only what its cache lacks.

### Fixed

- **The map** no longer loses its buildings after satellite imagery when the zoom was changed
  meanwhile (MapLibre GL 6.20).
- **A worker whose graphics card stopped working** gives its job back and stops with exit code 3
  instead of failing one job after another.

## [0.15.3] - 2026-12-03

The workers keep taking jobs after photos are removed from Immich.

### Fixed

- **The workers stopped taking jobs** (`POST /lease: HTTP 500` in the log of the worker, `module
  job … has no run` in the log of the app) once a photo was removed from Immich while a job for
  it waited in the queue: the job stayed without its photo, and every worker that asked for work
  got an error on it. Such jobs are now dropped when the photo goes, and the ones left by earlier
  versions are dropped by the update; nothing needs to be done by hand.
  ([#37](https://github.com/Ivamic/immich-steward/issues/37))
- **Street-level images** on the photo card: showing or hiding them no longer drops the point
  just put on the map (and the coordinates typed in).

## [0.15.2] - 2026-12-01

Matching details keeps a fast worker busy.

### Fixed

- **Matching details in the background** kept a worker with a graphics card waiting: the app
  queued at most 50 photos a minute, and since 0.15.1 such a worker compares a hundred and more.
  The app now queues twice what the workers took in the last minute (50 to 500 at a time), so a
  fast worker gets as much as it can take and a slow one no more than before. Each round of
  queuing stops after 20 seconds, so as not to keep the database busy, and the log says how long it
  took.
- **The log of the app** now has its own messages, at the level of `STEWARD_LOG_LEVEL`
  (`info` by default): what was queued for the workers, synced, backed up. Only those of the web
  server showed up, so the log could not tell, e.g., why a queue was empty.

## [0.15.1] - 2026-12-01

Faster matching of details, and a compass on the maps.

### Performance

- **The cache of the worker**: the distinctive points of a photo and its map of people and
  animals are kept, in memory and on the disk of the worker, and taken from there the next time
  the photo is compared. The answers are exactly the same. A comparison with 20 photos that comes
  again: 0.7 s with a graphics card (7 s in 0.15.0), 10 s on a CPU (71 s). On by default
  (512 MB of memory, 8 GB on the disk, in the models volume, never more than a third of its free
  space); the photos of the locked folder are never written to the disk. See
  [the cache of the worker](https://github.com/Ivamic/immich-steward/blob/main/docs/workers.md#the-cache-of-the-worker).
- **People and animals in the details**: the masks are grown about 100 times faster, with the very
  same pixels.
- **The geometry of the pairs** is checked on the CPU while the graphics card matches the next pair,
  and the photos are read ahead. Together with the masks: a comparison with 20 photos seen for the
  first time takes 2.6 s with a graphics card instead of 7 s.
- The worker writes to its log where the time of a comparison went (reading, points, masks,
  matching, geometry) and how much came from the cache.

### Added

- **Compass on the maps**: a map turned with the right mouse button (or two fingers) shows which
  way is north; a click on the compass turns it back to north and flat. The buttons of the maps
  have titles in every language of the app.

### Security

- Dependencies were checked before the release (pip-audit, pnpm audit): nothing in the app or its
  images; `cross-spawn`, used only by the tools that build the web UI, was updated to 7.1.2
  (GHSA-ghv9-86vm-4v8m).

## [0.15.0] - 2026-11-29

People and animals left out of the matching details, View and Work, nightly backups, and hints
for videos.

### Added

- **Other open-source projects**: a link on the About page to [ivamic.github.io](https://ivamic.github.io),
  the page with all the projects of the author.
- **View and Work**: a switch in the header. **View** is for looking at the library — the gallery
  shows all the photos without the filters and badges of the work, the card shows the photo large
  with its details and a small map; **Work** is the app as before. Remembered for each account.
- **In the timeline**: a button in the photo card opens the gallery at this photo, with the
  whole library shown (as in Immich).
- **Processing**: the workers keep their order (the ones at work first, by name).
- **View**: the map of the card shows only the place of the photo, above its details, and
  **Change the place** opens the window of the place of several photos for this one.
- **Suggestions of a module**: run again and "a part of the photo" are icons after its name; the
  matching of details is a part of its own under the suggestions, with its state and its two
  buttons.
- **People and animals in the details**: before two photos are compared point by point, the
  people and animals of both are left out (masks of YOLO26s-seg, AGPL-3.0): the same person or dog
  on two photos made most wrong "confirmed by details" (all 32 of 486 in a family library; with
  masks 2 of 475). A pair compared with masks is confirmed from 80 shared points, one without from
  100; both are settings. The masks are drawn in the window of the shared details. Settings,
  **Compare again** in the card and **Forget the comparisons** on Processing. See
  [usage](docs/suggestions.md#people-and-animals-in-the-details).
- **People and animals** (worker module `objects`): what is in every photo and video, found once,
  in the background. The gallery has the filters **With people** and **With animals**; a photo
  with next to no background says so, and the gallery (Work) has the filter **Little
  background**. After an update only the pairs from 50 shared points with people or animals are
  compared again; weaker ones could not be confirmed either way.
- **Hints for videos**: similar photos and matching details now look at videos too, by their
  preview (the cover frame of Immich); a video with a location is a sample for the photos like it.
  Measured on 1754 videos with GPS: at equal similarity as reliable as photos. GeoCLIP and the
  orientation stay with the photos.
- **Backups** (Settings → Backups): every night a backup of what you decided — the history of the
  locations written, directions, marks, groups and folders, settings — into the folder `backups`
  next to `compose.yaml`, the newest of the last days and weeks kept; a download at any time; a
  restore command (`python -m steward.backup restore`). What the modules computed is not backed
  up: it is computed again. See [Backup](docs/updating.md#backup).

### Fixed

- **Map, close up**: the pictures of places stood off their places, the more the more of them
  were in view (each moved down by the ones before it). They now stand where the photo shown on
  them was taken (not on the average of the photos of the place).

### Security

- Dependencies were checked before the release (pip-audit, pnpm audit): nothing was found.

### Upgrade notes

- `compose.yaml` and `.env` need no change: `docker compose pull && docker compose up -d`. A
  `compose.yaml` from 0.15.0 also mounts the folder `backups` for the nightly backups; with an
  older one, Settings → Backups says how to add it.
- **Update the workers.** While the masks are on (the default), a worker before 0.15 compares no
  details. The worker module `objects` downloads its weights (40 MB) from GitHub on first use. A
  worker installed from source needs `uv sync` after the update (PyTorch 2.14 or newer).
- If `STEWARD_AUTO_MODULES` is set in `.env`, add `objects` to it; the default has it.
- After the update the pairs compared before are compared again where a photo shows people or
  animals, the ones with the most points first (on a worker with a GPU); until then they confirm
  as before, from 100 points.

## [0.14.0] - 2026-11-25

Street-level images next to the photo: compare them with it on a worker, and keep which way the
camera looked.

### Added

- **Street-level images** in the photo card (*beta*, marked so in the card and the settings): turn on **Street-level images** under the map to see
  photos of the street within 100 m of the point (the one you put, or the location of the photo),
  nearest first, from Panoramax and Mapillary, to compare with your photo by eye. Each shows how
  far it is and which way it looks, and lies on the map as a point with its view; a click shows it
  large, with its author and license, and **Put the point here** moves the point to where it was
  taken. 360° panoramas scroll sideways. Sources are switched on in **Settings → Street-level
  images** (Mapillary needs your own access token); only the coordinates of the point go to them,
  the images come through the app server and are not stored
  ([privacy](docs/privacy.md#what-leaves-your-server)).
- **Compare with the photo**, over the street-level images: a worker with the new module
  *street-level images* (worker 0.14) ranks them by how alike they look to the photo (MegaLoc;
  a 360° panorama is cut into views around the horizon) and matches the most alike point by point
  (ALIKED + LightGlue, as matching details). Images that show the very same scene go first, marked
  ✓ with the number of points (from 100; *maybe* from 50); the window draws lines between those
  points. The direction comes from the points themselves, by all the matched images together, and
  is said over the strip (with a warning when they disagree); **Take the direction** keeps it
  without moving the point, **Put the point here** takes it with the point. The width of view of
  the photo is found from the points as well, not assumed. **Search around this image**
  looks for more images around a match, the point staying where it is; the matches found before
  stay, and only the new images are compared. The images reach the worker through the app server;
  the photo does not leave the home network. Runs only when asked.
- **Direction of a photo**: **Put the point here** on a street-level image also takes the way the
  image looks, about the way the photo looks if it shows the same view (±30°; not from a 360°
  panorama). It is saved with the location and shown as a cone on the map and as *Direction* in
  the card (north-east, 48° ±30°), where it can be forgotten. It is kept in the app only: Immich
  has no field for it. Moved more than 100 m, the photo loses its direction, found at another
  place; the card says so before the point is saved.
- **Esri's new free plan**: from 2027-02-25 Esri gives a credit of $50 a month for all services
  of the account instead of 2 million basemap tiles, about 333,000 tiles. Settings puts the usage
  against the limit of the day and says when it changes and that the credit is shared.

- **Reset the found turns**, on **Turned photos** and at the *orientation* module on
  **Processing**: forgets what the module found, so that it looks at the photos again, newest
  first (for instance after a new version of its model). The photos marked **Not turned** are left
  alone unless you untick the option; photos being turned right now are left out. The window says
  how many photos the module will look at. Nothing changes in Immich.

### Fixed

- In the photo card, the keys pressed in a window over it (the matching details of a similar
  photo) also acted on the card: an arrow opened the next photo, Esc left the card. A window open
  over the card now keeps its keys.

### Security

- Dependencies were checked before the release (pip-audit, pnpm audit): nothing was found.

### Upgrading

`compose.yaml` did not change since 0.6: as always

```sh
docker compose pull
docker compose up -d
```

(with `--profile worker` if you run the worker on the server). The database gets two small
migrations on the first start. Coming from 0.5 or older, see
[Updating](https://github.com/Ivamic/immich-steward/blob/main/docs/updating.md#coming-from-05-or-older).

- **Street-level images are off** until you switch a source on in **Settings → Street-level
  images**; Mapillary needs your own access token there.
- **Workers changed** (the new module *street-level images*, needed for **Compare with the
  photo**). The worker in Docker updates with the commands above and runs the new module unless
  `STEWARD_WORKER_MODULES` names the modules: then add `street`. A worker from source: check out
  the release and sync with the new extra, e.g.
  `uv sync --python 3.12 --frozen --no-dev --package steward-worker --extra geoclip --extra similar --extra details --extra orientation --extra street --extra cuda`
  (see [Workers](https://github.com/Ivamic/immich-steward/blob/main/docs/workers.md)); its
  `--modules`, if given, need `street` too. The new module uses the weights of *similar photos*
  and *matching details*, nothing more is downloaded. An older worker keeps working, without
  the comparison.

## [0.13.2] - 2026-11-24

### Fixed

- **Turned photos**: a photo turned from the list could be offered again when the page was opened
  anew before Immich had made its new previews, and a second **Turn in Immich** turned it twice
  (on its side became upside down). A photo being turned now leaves the list at once for every
  page, and a turn asked from a page loaded earlier leaves the photo alone once the list no longer
  offers it.
- **Rotate** in the gallery and on the photo page: a photo still being turned in the background is
  no longer turned once more on top of it. The selection leaves it out (the notice says how many),
  the photo page says to wait. A turn interrupted by a restart of the app is not made twice.
- **Rotate** no longer waits for a long background job: the daily pass of the *similar photos*
  badge took hours on a large library, and a turn asked meanwhile started only after it. The
  jobs you wait for now run beside the background ones, one after the other in the order asked:
  two selections turned one after the other no longer run at the same time.
- A photo opened from **Turned photos**, **No sign of a place** or **Maybe no sign of a place**
  goes back there with **Back** or Esc, with the filter it had, instead of to the gallery. The
  button says *Back* wherever it leads elsewhere than the gallery.
- Undoing the same location change twice at the same moment no longer runs both.

## [0.13.1] - 2026-11-23

### Fixed

- **Turned photos**: once every photo shown in a group was turned or kept, the page stayed empty
  without **Show more**, and the next photos came only after a reload. A group running short now
  loads its next photos by itself, **Show more** no longer skips photos kept as they are, and the
  photos just turned stay hidden until Immich has made their new previews.

### Documentation

- [Workers](docs/workers.md#updating-a-worker): how to update a worker, in Docker or from source,
  with the commands for each case.
- The README describes the app in sections: finding the location and working with photos.

## [0.13.0] - 2026-11-22

Turned photos found by a new worker module, and schedules for the workers.

### Added

- **Turned photos**, a new tab of Groups: a new worker module, *orientation*, looks at every photo
  once and lists the ones that seem to lie on their side, in two groups (turn right, turn left),
  as Immich shows them; **Show after the turn** shows how they would look turned. **Turn in
  Immich** turns the chosen ones, each by the turn of its group, as the rotate of the gallery
  does; **Not turned** keeps a photo as it is and it is not offered again (the filter *Kept as
  they are* shows them and can offer them again). Nothing is written to Immich until you press
  the button. The model is an EfficientNetV2-S (MIT, about 80 MB, downloaded from Hugging Face on
  first use); on a family library of 15 000 photos about 98 % of the clear cases it listed were
  really turned. Upside-down photos are listed only with `STEWARD_ORIENTATION_UPSIDE_DOWN=true`:
  they are rare and often reflections. Each group shows the rotate icon of the way its photos
  will turn.
- **Worker schedules**: on the Processing page, **Schedule** on a worker sets the hours of the
  week it takes background jobs (a grid of days by hours, painted by dragging), e.g. a laptop only
  at night. A job it holds it finishes; what you start yourself it takes at any hour. The hours
  are those of the server's clock: set `TZ` in `.env` (e.g. `TZ=Europe/Berlin`), otherwise the
  server counts in UTC; the window shows which zone is used.

### Fixed

- Adding more than 2000 photos to an album failed with "Something went wrong". Actions on the
  chosen photos (albums, location, review status, rotation, groups and their trash) now go in
  batches of 2000; location suggestions for more than 2000 photos come from an even sample of
  them. A request the app cannot take now says why.
- The **Add a device** commands for a worker on a graphics card left out matching details.
- A worker asking for its next job waited seconds on a large library (a lookup without an index):
  workers now go from one photo to the next at once, and the background queue holds enough photos
  for fast modules (2000 instead of 500).
- On the Map page, the check marks of the chosen photos no longer scroll over the bar above the
  list (*All in view*, *Choose all*).

### Security

- Dependencies were checked before the release. The moderate minimatch issue in the build tools
  (the linter, not in the images) is gone with ESLint 10.15 and typescript-eslint 8.73; nothing
  else was found.

## [0.12.0] - 2026-11-16

Albums: putting photos into albums of Immich from the gallery, and an Albums page.

### Added

- **Add to album** for the chosen photos in the gallery, groups and the map, and in the photo card
  (key **A**): into an existing album or a new one. A box before each album tells whether the
  photos are in it already, all of them or some. The notice says how many were added and how many
  were there; **Undo** takes out only the photos added now, and deletes an album made by this step.
- **Take out of the album**: for the chosen photos when the gallery shows one album, and in the
  photo card, where the albums are labels with a cross (after asking). **Undo** puts them back.
- **The Albums page**: your albums and the shared ones, with cover, number of photos and period;
  search, three sort orders, a new album, renaming and deleting your own (the photos stay in the
  library). An album opens in the gallery with all its filters, or in Immich. Opening the page
  brings the albums up to date with Immich (made, renamed or deleted there).
- **Oldest first** in the gallery: the months, the days, the photos, paging in the photo card and
  Shift + click follow the order; it is kept in the address of the page.
- Changing albums needs new, optional permissions of the API key: `albumAsset.create`,
  `albumAsset.delete`, `album.create`, `album.update`, `album.delete`. Without them the buttons
  are off and name the permission missing.

### Changed

- Signing in with the Immich password gives the app's API key the permissions a newer version of
  the app needs, keeping the ones it has; the key itself stays the same. A key you made is not
  changed.
- When the session is over, the app goes to the sign-in page at once and comes back to the same
  page after signing in.
- A location saved for a photo: the photos without a location that look like it are compared
  with it at once (matching details), not at the daily second look.

### Fixed

- A window closed when a selection of text made in it ended outside it.
- A month of the gallery whose photos could not be loaded stayed empty for good; it now says so,
  with **Try again**, and tries again when it comes near the screen.
- The mark **Confirmed by details** did nothing in **Set location** for chosen photos; it now
  shows the shared details, as in the photo card. In both, it shows the similar photo that shares
  the most details.
- Installing a worker from source could fail with "Microsoft Visual C++ 14.0 or greater is
  required": uv picked the newest Python, for which some libraries have no ready-made builds.
  The repository now pins Python 3.12 in `.python-version`, and the commands in
  [Workers](docs/workers.md) pass `--python 3.12`.

### Security

- Dependencies were checked before the release: nothing new. Still open, in the build tools only
  and not in the images: minimatch (moderate, in the linter) and deepmerge (low, no fix yet).

## [0.11.0] - 2026-11-15

Suggestions of similar photos confirmed by matching details.

### Added

- **Matching details**, a new worker module: it compares a photo with its most similar photos
  point by point ([ALIKED](https://github.com/Shiaoming/ALIKED) and
  [LightGlue](https://github.com/cvg/LightGlue)) and counts the details both show that fit one
  geometry. A suggestion of similar photos whose photo shares at least 100 details with yours is
  **Confirmed by details**: it is marked, counts as sure, stands first, and its block goes before
  the other modules. On a family library (300 photos with camera GPS against their 20 most
  similar) such a suggestion was right within 1 km 95 % of the time; a similarity high enough to
  be marked confident, 86 %, and for half as many photos.
- **The shared details of two photos**: a click on the mark shows the photo and the similar one
  side by side, with lines between the details they share; the window can be enlarged, and the
  pair under the pointer stands out. The tooltip of a similar photo says how many details it
  shares with the photo.
- **Compare details** in the block of similar photos of the photo card: on any worker, ahead of
  the queue. By itself the comparison runs for the photos without a location, only on a worker
  with a graphics card (`details` in `STEWARD_AUTO_MODULES`); a photo not confirmed is looked at
  again a day later, for the photos that got a location since.
- **Confirmed by details** in the gallery: a filter and a check mark on the tiles.
- **Settings → Matching details**, personal: from how many shared details a suggestion is
  confirmed (100), whether similar photos with a confirmed suggestion go before the other
  modules, how many photos a photo is compared with (20 by itself, 5 from the button).
- **Processing** shows matching details as a module: its counts, pause, failures.

### Changed

- `STEWARD_AUTO_MODULES` is `geoclip,similar,details` by default.
- The worker of the server image also runs matching details (only the comparisons started from a
  photo card: it has no graphics card).

### Fixed

- The photo card stopped looking for the result of a worker module after the first answer that
  changed nothing: a job longer than a couple of seconds showed its result only after the page
  was loaded again. In the card since 0.2.0.

### Security

- Dependencies were checked before the release: nothing new. Still open, in the build tools only
  and not in the images: minimatch (moderate, in the linter) and deepmerge (low, no fix yet).
- The weights of matching details are downloaded from pinned addresses and checked against their
  SHA-256 before they are loaded.

## [0.10.0] - 2026-11-14

The locked folder of Immich, opened with your PIN code; Google Maps for any point; a page about the
app; three states for the archive filter and quick links in Settings.

### Added

- **The locked folder of Immich**: connected once in **Settings → Locked folder** with the Immich
  password (the app keeps the Immich session it opens, not the password; you see and can end it in
  Immich among the authorized devices) and opened with the Immich PIN code from the lock in the
  header. While it is open, its photos are synced, processed and shown in the gallery and on the
  map with the **Locked folder** filter, with a lock on each tile. While it is closed, they are
  nowhere in the app, workers do not get them (**Processing** says how many wait), their card
  shows only a lock and the way to open the folder, and as hints for other photos (similar photos,
  time neighbors) they show a lock instead of the photo, with no name and no link. The folder
  closes after `STEWARD_LOCKED_IDLE_MINUTES` (15) without a click or key press, not while its
  photos are being processed (up to an hour), and on signing out. Immich does not limit wrong PIN
  codes; the app waits 5 minutes after 5 in a row. Locked photos are not put into groups.
  Disconnecting ends the session in Immich and forgets the locked photos.
- **Google Maps** next to the coordinates of a photo (the picked point and the current location,
  in the photo card and in the location window of selected photos): **Google satellite** and
  **Street View nearby** open the point in a new tab. Only the coordinates go to Google, on a
  click.
- **About**: the ⓘ icon after the language opens the versions of the app, of Immich and of the
  workers, the license with a link to the source code of the running version, the third-party
  models, maps and icons, AI assistance and how to support the project. It opens without signing
  in too.
- **Settings**: a list of the sections beside them (above them on a phone), each with its own
  address, e.g. `/settings#locked`.

### Changed

- **Archive** (was *Show archive*) and **Locked folder** in the filters have three states, one
  click to the next: not shown, with the other photos, or only them (without the timeline).
  Older links with `archived=true` keep working.
- The images take the latest Debian fixes when they are built, even before the Python base image
  is rebuilt.

### Fixed

- A photo moved into the locked folder (or deleted) in Immich between two syncs no longer shows as
  a broken image until the daily full sync: the first refused image hides it.

### Security

- Dependencies were checked before the release. Updated: `opentelemetry-api` 1.45.2 (a slow
  regular expression on trace context the app never reads from outside), SvelteKit 3.1.1 and its
  static adapter 4.0.1 (advisories for other adapters and for Vercel, which the app does not use).
  Still open, in the build tools only and not in the images: minimatch (moderate, in the linter)
  and deepmerge (low, no fix yet).

## [0.9.0] - 2026-11-07

A map of your photos, folders of groups, photos with no sign of a place found and marked by the app
as well, and suggestions of similar photos that know how far apart those photos lie.

### Added

- **Map**: a new page with your photos with a location. Far out, the photos of a place are a
  circle with their number, counted on the server for the part of the world in view only, so a
  large library stays quick; a click zooms in. From zoom 5 the photos in view are listed beside
  the map (under it on a phone). From zoom 12, with no more than 200 places in view, each place
  shows its newest photo: one photo opens with a click, several narrow the list to that place
  (**All in view** / **Selected place**). The filters of the gallery that mean something for photos
  with a location apply; the map sources, satellite imagery and the heat map are those of the photo
  card. Where the map is lives in the address, so **Back** from a photo leads to the same place.
- **Folders of groups**: groups of one place (yard, kitchen, street) or all the documents kept
  together; the groups themselves do not change, and rebuilds keep the folders. In the list a
  folder is one tile; **Without folders** lists all the groups. The page of a folder shows its
  groups all together (all their photos, the map with a color per group, a legend to show some of
  them, the place most of them share and the location window with the spots of the whole folder)
  or one by one, where they are renamed, moved to another folder or taken out, one or several at
  once. A folder can be renamed, deleted (its groups stay) and have all its groups marked.
- **Maybe the same scene**, on the page of a group: other groups that look like it, with how alike
  they are and a warning when their main spots lie more than 1 km apart, to put into one folder.
- **The app marks photos with no sign of a place too**: a photo with at least 3 of its 30 most
  similar photos marked by you, at least 0.5 alike, gets the mark. Only your marks count (of single
  photos and of whole groups), so the marks do not spread by themselves; when yours go, the app's
  that rested on them go too. **Marked by you** and **Marked by the app** tell them apart; a mark of
  the app can be confirmed, and one you take back is not set again. **Settings → Groups** turns
  this off or sets how many marks and how alike.
- **Maybe no sign of a place**: a page of photos to look at, found by a description through the
  smart search of Immich (ready descriptions and your own; only the text goes to Immich), or alike
  photos with a location that lie more than 10 km apart. Nothing is marked until you choose.
- **The mark "no sign of a place" from anywhere**: the photo card and the bar of chosen photos of
  the gallery, the map, a group or a folder.
- **Groups renamed in place** with a pencil, and **chosen** with a circle, as photos are, to put
  several into a folder at once.

### Changed

- **Similar photos: how sure a suggestion is depends on how far apart the five most similar photos
  lie.** In one spot it can be trusted more; spread out, less, and the card says so above the
  suggestions. Measured on a family library, at a middling similarity (0.22 to 0.35): a suggestion
  whose similar photos share a spot is right within 1 km 81 to 89 % of the time, one whose similar
  photos lie apart 44 to 52 %. The badge of similar photos in the gallery follows the same rule.
- **A photo marked as showing no sign of a place** gets its suggestions of similar photos folded,
  with a note, and no badge of similar photos in the gallery. A part of the photo is searched as
  usual.
- **The bar of chosen photos**: what decides their own location first (set a location, skip,
  location not applicable), then turning them, then the actions of the page apart.
- "No sign of a place" has its own icon, apart from "location not applicable".

### Security

- Dependencies were checked before the release: nothing known in what the app ships. Two
  advisories concern only the tools that build the web interface (minimatch, moderate, in the
  linter; deepmerge, low, no fix yet); they are not in the images.

## [0.8.0] - 2026-10-31

Groups: photos of one view gathered by themselves, so that a place known for some of them can be
set on the others in one step, and a place that does not fit shows.

### Added

- **Groups: photos of one view, gathered by themselves.** A new page, tab **Environment**. The
  app compares every photo with the others, with a location or not, and gathers those that look
  like the same view. It needs the vectors of **Similar photos**, nothing else, and nothing is
  written to Immich until you confirm it.
- **Place can be set**: a view of the groups where the photos with a location share one spot and
  others have none, the most to gain first. The page of such a group opens the location window
  with that spot, to look at on the map and confirm; it tells how many of those photos were placed
  in Steward. The photos with a location can themselves be wrong, so nothing is set by itself.
- **The page of a group**: a map of its photos with a location, all its photos with filters, the
  center of the group, the most and the least similar photos, and the bar of actions of the gallery.
  A click on the map chooses its photos; the filter **Chosen** shows them.
- **Photos of a group by month or by similarity.** By month, letters show the spots of each month,
  so a subject that moved to another place shows, and the photos without a location can be chosen
  for the month, up to it or from it. By similarity, the group falls into scenes at three levels of
  strictness; this is only a look, the group stays as it is.
- **Apart from the main spot**: a filter and violet points for the photos more than 1 km from the
  place most of the group shares. They are not called wrong: the main spot itself may be.
- **Other groups in this spot**: other views of one place, found by coordinates.
- **Just short of a group**: photos in no group that nearly belong, to add or to mark.
- **No sign of a place**: a mark for a group or for single photos (a pet, a document) that tell
  nothing of where they were taken. They stop being a source of suggestions and link nothing; the
  mark changes nothing in Immich. A marked photo stays with its group, shown apart, and may still
  get its place. The photos can come back one by one, as chosen, or all at once.
- **Take a group apart**, with a way back, and **take photos out of a group**; a rebuild keeps what
  you did: names, photos added or taken out, marks. **Settings** set how strict groups are, and
  rebuild them from scratch.
- **Photo card**: the group of the photo, with a link, and whether it is marked. A photo opened from
  a group goes back to it, with the same view at the same height.
- **Large scattered groups are split.** Photos may look alike and be far apart, as beaches: a group
  of 300 photos or more that shares no spot is built again, stricter.

### Changed

- **One way of choosing photos everywhere**: the circle is on the left, on hover, and on every photo
  while some are chosen. On a touch screen, where nothing hovers, it always shows, in the gallery too.
- **Similar photos** no longer suggest places from photos marked as showing no sign of a place.
- A long job no longer holds up the others: the count for the badge of similar photos now goes in
  slices.

### Security

- **certifi 2026.10.23**: the bundled store trusted a root certificate whose intermediate
  authorities were compromised (GHSA-6q48-6c7w-9gw2). It is used for the connections to Immich over
  TLS and for downloading models.
- **setuptools 84.2.1**, a dependency of PyTorch (CVE-2026-59890, GHSA-xmj3-9gf7-h52w). The flaws
  are in building and installing packages, which the app does not do.

## [0.7.0] - 2026-10-29

Videos play, a badge for photos that look like a located one, the gallery by day, workers
managed from the **Processing** page, and the app on a phone.

### Added

- **Videos play**: in the photo card with the usual controls, and in the gallery on a long press,
  at once, in a loop and muted (a badge tells why). **Settings → Gallery** turns the sound of that
  preview on. The video is the one Immich plays itself, streamed through the app; seeking works.
  Videos have no rotation buttons: Immich cannot save a turned video.
- **A worker says in its log when the app on the server recommends a newer worker**, with the
  commands that bring it to the version of the app (Git for a worker from source, Docker for the
  image). Only releases that change the worker ask for it, as does the **Processing** page; an
  older worker of the same major version keeps working. It asks only the app, not GitHub, and
  checks again whenever it reconnects, e.g. after the server was updated.
- **Gallery: days within a month.** The photos of a month are grouped by day, under the day of
  the week, the date and the number of photos; a circle before the date chooses the whole day.
- **Processing: modules of a worker are switches.** A module turned off is not given to that
  worker, from its next job on, without editing `.env` or a restart.
- **Processing: Add a device.** Ready commands to start a worker on another computer (Docker on
  Linux or Windows, an NVIDIA card on Windows or Linux), with the address and the name filled in;
  the worker token only for administrators of Immich.
- **Gallery: a similar photo with a location.** A purple badge and a filter for photos without a
  location that look confidently like a photo with one (`STEWARD_SIMILAR_CONFIDENT_FROM`, 0.8 by
  default). Counted in the background: once a day, for new photos as their vectors come, and on
  **Count similar photos again** on the **Processing** page.
- **Set location for several photos: a larger look at a chosen photo** on hovering its thumbnail,
  and the photo large on a long press on touch screens, as in the gallery.
- **Workers guide: start the GPU worker with one file** (`start-worker.cmd` on Windows,
  `start-worker.sh` on Linux) instead of typing the commands every time.

### Changed

- **Gallery on a phone**: the filters open from a **Filters** button (with the number of filters
  on), and three photos fit in a row.
- **Map in the photo card on a phone**: two fingers move it, one finger scrolls the page.
- **Map bar on a phone**: one button with the map and the heat map on, beside the zoom; the rest
  opens under it.
- **Photo card on a phone**: the photo comes first, right under the buttons to the previous and
  next photo, then the map and the place; the details of the photo are folded under a button at
  the end.

### Fixed

- **The header fits a phone and a narrow window.** What does not fit goes into a menu: the
  account, the language and the theme, and on a phone the pages too. Before, the page scrolled
  sideways and the navigation was cut.
- **Heat map close up**: it no longer shows rows of spots along a grid, slightly off the real
  places. A cell is drawn where its photos are on average, and close up the map switches to cells
  of about 11 m instead of 100 m (loaded only when the map comes that close).
- A pre-release counts as older than its release: a server on 0.6.0-rc.2 did not see 0.6.0 as a
  newer version, and the **Processing** page did not offer an update to a worker on a pre-release.

## [0.6.0] - 2026-10-26

Updating with `docker compose pull` alone from now on, a heat map of your located photos, and
quicker reviewing in the gallery.

### Added

- **Updating with `docker compose pull` alone.** `compose.yaml` pulls the images of the major
  version (tag `0`) and reads the settings from `.env`, so it stays the same within a major
  version. Every release carries `compose.yaml` and `example.env`, so a new install needs no git.
- **The app tells when a newer version is out**: a badge in the header and **Settings → Updates**
  with the version and a button to check now. Twice a day the server asks GitHub for the number
  of the latest release; it can be turned off.
- **Heat map** of your photos with a location over the map of the photo card and of
  **Set location**: where you already have many photos, to find the place quickly.
- **Gallery: a located photo nearby.** A clock badge on photos without a location when a photo
  with one was taken within 15 minutes, filled for the same camera and outlined for another one,
  and a filter for these photos (`STEWARD_TIME_NEIGHBORS_NEARBY_MINUTES`).
- **Copy the coordinates** in the photo card and in **Set location**, also over plain `http://`.
- **Search in the camera and album filters**, by any part of the name.
- **A large preview on a long press** on a gallery tile.
- **Photo details on hover** over a gallery tile: file name, time taken, camera, size. It can be
  turned off in **Settings → Gallery**, the first personal setting.
- Workers and the app accept each other across the versions of a major version; the
  **Processing** page shows a worker that must be updated, and "version … available" for an
  older one.

### Changed

- The bar over the map is always shown (with the heat map switch).
- The README leads with what the app does.

### Fixed

- The timeline on the right of the gallery no longer goes under the filters when they wrap.
- The badges of the gallery tiles are centered.

### Upgrading

**Once, from 0.5 or older:** get the new `compose.yaml` (download it from the release, or
`git pull`), remove a line `STEWARD_VERSION=…` from `.env` if you have one, then
`docker compose pull && docker compose up -d`. Changes of your own to `compose.yaml` go into
`compose.override.yaml`. See [Updating](docs/updating.md#coming-from-05-or-older). After this,
every update is `docker compose pull && docker compose up -d`.

- `compose.yaml` changed: the settings are read from `.env` (`env_file`); `.env` itself stays.
- Database migrations 0022 and 0023 are applied when the core starts.
- Workers of 0.4.x and 0.5.x work with this version; update them when convenient.
- New optional setting: `STEWARD_TIME_NEIGHBORS_NEARBY_MINUTES` (default 15).
- An older version no longer starts on the database of this one; to go back, see the release
  notes.

## [0.5.1] - 2026-10-25

The user interface in German, French and Italian.

### Added

- **German, French and Italian user interface.** The language follows the browser (`de-CH`,
  `fr-CH` and other regional variants included) and can be changed in the header. The
  translations were made with the help of AI; corrections by native speakers are welcome.
- README in German, French, Italian and Russian.

### Fixed

- Keyboard shortcuts `[`, `]` (rotate) and `?` (list of shortcuts) on keyboards where these
  symbols are typed on another key: `[` and `]` with AltGr + 8 and 9 on a German keyboard chose
  suggestion 8 or 9 instead, `?` did nothing on a French one.

### Upgrading

Nothing to do besides updating the core: no database changes, nothing new in `.env`. Workers of
0.4.x and 0.5.0 work with this version.

## [0.5.0] - 2026-10-25

Satellite imagery under the map, and actions on several photos at once in the gallery.

### Added

- **Satellite imagery on the map**: Sentinel-2 cloudless by EOX (no key, a layer per year
  2016–2025), Esri World Imagery and MapTiler Satellite (with your own key). All off by default;
  set up in **Settings → Map sources** with a short summary of each provider's terms, the key
  (stored encrypted, shown masked, checked with the provider on saving), the tiles the app loaded
  with a reset (by hand or monthly), and for MapTiler optionally the exact usage with a service
  token. Over the map: choose the plain map or a source, **Auto by zoom** (a far and a near source)
  and labels over the imagery; the bar shows what **Auto** switches between, with a gear to its
  settings, and the settings explain what a zoom level shows. **Areas** in the same bar draws the
  circles of the suggestions filled, as an outline or not at all. A source whose key is refused
  or whose limit is used up is skipped. The browser loads the tiles straight from the provider;
  see [Privacy](docs/privacy.md) and
  [Configuration](docs/configuration.md#satellite-imagery-in-settings).
- **Several photos at once** in the gallery: choose photos with the circle in their corner
  (Shift + click for a range), then in the bar at the bottom **Set location** for all of them
  (a map as in the photo card, with suggestions from what is already known: the places of the
  chosen photos, the photos just before and after them, confident module results; photos with a
  location are overwritten only when asked; undone together), **Rotate** them in Immich in the
  background (videos are left as they are), **Skip for now** or **Location not applicable**. See
  [Using the app](docs/gallery.md#several-photos-at-once).
- A photo whose location you saved a moment ago counts as a **time neighbor** of the next photo
  at once, while its save can still be cancelled.

### Changed

- The map attribution is 12 px (Esri's minimum) and names the satellite source shown.
- The remarks under a suggestion ("another camera", "neighbor's location was set by hand") take
  one line; the whole text is shown on hover.

### Fixed

- The photo card no longer scrolls the page when the pause bar or an error is shown above it.
- The pause bar in the gallery no longer runs under the timeline of years.
- The photo card fetches its suggestions again once a location saved on another photo reaches
  Immich, so that photo shows up among the time neighbors without waiting for a sync.

### Upgrading

The database is updated by itself when the core starts (map sources per account, and a batch id
in the location history). Nothing new in `.env`: the map sources are set up in **Settings**.
Workers of 0.4.x work with this version; there is nothing new for them, so updating them is
optional. Rotating several photos uses the same `asset.edit` permissions of the Immich API key as
rotating one.

## [0.4.1] - 2026-10-25

### Security

- **Pillow 13.0.0** (was 12.3.0) in the core and worker images: it fixes many vulnerabilities in
  the image decoders (among them CVE-2026-112393, CVE-2026-112398, CVE-2026-112403,
  CVE-2026-112900 and CVE-2026-96639), reachable because the app decodes photos it gets from
  Immich. GeoCLIP 1.2.3 asks for Pillow below 13 only as a precaution; the app overrides that.
  Thanks to the user who reported it.
- The core and the worker decode only the formats Immich can send them: JPEG, PNG, WebP, AVIF,
  GIF and BMP in the core (Immich sends other originals, such as HEIC, RAW or TIFF, as a JPEG or
  WebP copy), JPEG, WebP and PNG in the worker (it gets only previews and parts cut by the
  core). Other formats that Pillow could open (TIFF, PDF, EPS, FlashPix and others) are refused
  as unreadable images.

## [0.4.0] - 2026-10-24

A new look: the app is now called **Steward for Immich**, has a new logo, light and dark themes,
and every screen is redesigned. What the app does and how it works stays the same.

### Added

- **Themes**: light, dark, or as in the system, switched in the header and remembered in the
  browser. In the dark theme the map is shown dimmed.
- **Keyboard shortcuts window**: press `?` in the photo card (or the keyboard button).
- **Shift+1…9** in the photo card shows a suggestion on the map without picking it.
- A **legend** of the modules on the map, and loading placeholders and empty states in the
  gallery and the suggestions.
- `STEWARD_MAP_STYLE_URL_DARK`: an own map style for the dark theme (by default the map is
  dimmed instead).

### Changed

- **New name and logo** shown in the app and in the README: "Steward for Immich". The
  repository, images, compose project and the `STEWARD_*` settings keep their names.
- **New design** of every screen: the gallery filters are a row of chips (the period and the
  processing errors open a small panel), the photo card has a toolbar with labelled previous /
  next buttons, the save, skip and not applicable buttons with their keys, and the suggestions
  show a confidence meter. The markers of the modules have their own shape and color; the
  similar photos module is now purple (green marks a confirmed location).
- Fonts (IBM Plex) and icons (Lucide) come with the app; nothing is loaded from other sites
  except the map tiles.
- After rotating a photo, a block under it saves the rotation in Immich or undoes it; for a
  video it explains that the rotation works in the card only.
- Camera names no longer repeat the make ("Canon EOS 550D", not "Canon Canon EOS 550D").

### Fixed

- Year labels of the timeline mark where the year begins; when there is no room, the label is
  left out instead of moving to a later month.
- Month titles in Russian ("Август 2019 г.", not "Август 2019 Г.").

### Upgrading

No database changes. Workers of 0.3.x work with this version; there is nothing new for them, so
updating them is optional.

## [0.3.2] - 2026-10-23

Smaller improvements: the modules in the photo card can be ordered and hidden, the failures of
every module can be found in the gallery, and the Library page is now two pages, Processing and
Settings.

### Added

- **Order of the modules in the photo card**, per account: on the new Settings page, drag a
  module by its handle (or use the arrows) and choose which modules the card shows. By default:
  time neighbors, similar photos, GeoCLIP. The suggestions are numbered in this order. A hidden
  module keeps running (pausing is separate); the card leaves it out of the list and the map and
  names it in one short line below the suggestions, where a click shows it in the card until the
  page is reloaded.
- **Next sync**: the Processing page shows when the next automatic sync and the next full one
  are due.
- **Processing errors of every module** in the gallery filter (it used to list GeoCLIP only):
  choose a module, or any module, then a reason. The reasons are grouped by whose trouble they
  are: the photo and Immich, the worker, the module itself. The failure counts of a module on the
  Processing page name the same group.

### Changed

- The Library page is split in two: **Processing** (the library and its sync, workers, modules,
  status) and **Settings** (the modules in the photo card for now). Old links to `/library` open
  Processing.
- The gallery filter "Not processed" is now called "Processing errors".

### Fixed

- The thumbnails of the neighbor photos in the suggestions and on the map follow the photo when
  it is rotated or edited in Immich (they could show the old thumbnail for a long time).
- The pause menu closes on a click outside it and on Esc.
- A worker started with the address of Immich instead of the app (port 2283 instead of 8780) says
  so in its log, instead of a bare "HTTP 404".

### Upgrading

The database gets a new table on start (migration 0019). Workers of 0.3.1 work with this
version; updating them is only needed for the clearer message about a wrong address.

## [0.3.1] - 2026-10-22

Improvements from using similar photos on a full library: background runs can be paused, the
Library page shows what each worker is doing, new photos are run first, and the photo card is
quicker to work with.

### Added

- **Pause**: the background runs of every worker module, or of one, can be paused on the Library
  page, for the whole installation. Runs started from a photo still go, and runs in progress are
  finished. While anything is paused, a thin bar above the gallery and the photo card says so,
  with a button to resume.
- **What a worker is doing**: the Library page shows whether each worker is downloading a model
  (only the first time), loading it into memory and for how long, working or waiting for jobs.
  The photo card says when the worker is loading the model of a module, so that a slow first
  photo does not look like nothing works. A worker of this version still works with an older
  app, and an older worker with this one.
- **New photos first**: photos that a sync finds new in the library are run before the rest of it,
  whatever the size of the queue (runs started from a photo still go first, and a pause holds
  them too). The photos of the first sync of an account are not "new".
- **Workers that are gone** can be removed from the Library page; those not seen for 30 days are
  removed by themselves. A removed worker that connects again shows up again.
- **Pause for a while**: besides "until resumed", a module or all of them can be paused for
  30 minutes, 1 hour, 12 hours or a day; the runs then resume by themselves.

### Fixed

- A restarted worker no longer waits up to 3 minutes with "another running worker is called
  …": on a stop it says goodbye at once (before the photo it works on is done, so Docker's 10 s
  are enough), and it keeps its id across restarts (in the models volume for Docker), so even a
  killed worker is let in again at once. The job a killed worker left goes back to the queue
  when it starts again, instead of after its lease (up to 5 minutes).
- Photos in the trash of Immich are no longer counted in the progress, the failures and the
  search index of the modules.
- Enter in the photo card saves the location even when a button pressed with the mouse keeps the
  focus (it used to press "Choose" of the suggestion again).

### Changed

- Suggestions are numbered through all the modules (1, 2, 3… in the list and on the map), the
  same as their keyboard keys; each module used to start from 1.
- The Library page has a block per module: its pause, the workers running it and what they are
  doing, the counts of its runs with a progress bar, its search index and failures. "Pause all"
  is above the modules.
- The top menu stays in view when scrolling.
- Each worker is a block on the Library page, with its state shown once; the module blocks say
  which workers run them.
- The worker no longer logs a deprecation warning of PyTorch about GeoCLIP's own code.
- Save notices are in the bottom left corner; when saving fast, only the newest one and failures
  are shown, the rest behind "N more notices".
- The Save / Skip / Not applicable buttons and the picked point stay in view in the photo card;
  only the search and the suggestions below them scroll.

## [0.3.0] - 2026-10-22

A second module in the worker finds photos of the same place in your own library; photos can be
rotated in the app and the rotation saved to Immich.

### Added

- **Similar photos**: the worker computes a vector of every photo with
  [MegaLoc](https://github.com/gmberton/MegaLoc), a model made for recognizing places, and the
  app suggests where the most similar photos with a location were taken, grouped by place, with
  their thumbnails (green diamonds on the map). It runs automatically: first on the photos with a
  location, which are what it searches among, then on the photos without one. The search runs
  when a photo is opened, so it always includes the locations set since; it only looks in the
  library of the person who looks at the photo. The Library page shows how much of the index is
  built. It also works on a part of the photo. Settings: `STEWARD_SIMILAR_MIN_CONFIDENCE`,
  `STEWARD_SIMILAR_WEAK_BELOW`, `STEWARD_SIMILAR_CONFIDENT_FROM`, and
  `STEWARD_SIMILAR_INCLUDE_ESTIMATED` (whether locations set in the app count, on by default).
- **Rotate a photo** in the card with the buttons under it or the keys `[` and `]`: the photo, the
  full-size view and the part picker show it rotated, and modules started then get it rotated.
  **Save rotation in Immich** turns it there too, as an Immich edit (the original file is not
  changed, other edits stay); this needs the `asset.edit.get`, `asset.edit.create` and
  `asset.edit.delete` permissions, which keys created from now on have.
- When a photo is rotated or edited in Immich, the next sync notices its new previews, and the
  worker modules (GeoCLIP too) look at it again.

### Changed

- The worker runs similar photos and GeoCLIP (`STEWARD_WORKER_MODULES`, default
  `similar,geoclip`); both run automatically (`STEWARD_AUTO_MODULES`, default `geoclip,similar`).
  The order of `STEWARD_WORKER_MODULES` is the priority of their background photos: the index
  of similar photos first by default. Photos started from a card still go first.
- `STEWARD_WORKER_ONE_MODEL=true` keeps one model in memory at a time, for machines short of
  memory. Otherwise both may be loaded at once, so the memory limit of the worker container is
  now 6 GB instead of 4 GB (`STEWARD_WORKER_MEMORY_LIMIT`).
- Each worker module has its own display thresholds; before, GeoCLIP's applied to all.
- Thumbnail addresses change with the previews, so the browser never shows old ones after a
  photo was rotated or edited.

### Fixed

- Photos edited in Immich (rotated, cropped) are shown and given to the modules as Immich shows
  them. Before, the app got their images from before the edits.

### Upgrade notes

- `git pull` is needed for the new `compose.yaml` (new settings, worker modules and memory
  limit). On the first start, the database migrations add the vectors table; on its first use,
  the worker downloads the MegaLoc model (0.9 GB).
- The first pass of similar photos over the library takes a while: about 0.3 to 0.6 seconds per
  photo on a server CPU (a day or two for 100,000 photos), about 0.1 seconds on an NVIDIA GPU.
  Until the photos with a location are in the index, similar photos has little to suggest.
- The vectors take about 17 KB per photo in the database (some 2 GB for 130,000 photos).
- To save rotations in Immich with a key created before this version, add the `asset.edit.*`
  permissions to it in Immich (Account Settings → API Keys).

## [0.2.5] - 2026-10-21

### Fixed

- "Recognize a part of the photo" is offered for videos too: the part is cut from the frame of
  the preview, the one GeoCLIP looks at for the whole video. Before, the button was missing.

## [0.2.4] - 2026-10-21

GeoCLIP can look at a part of the photo only; the gallery returns to the photo you came from,
and its timeline is labeled as in Immich.

### Added

- **Recognize a part of the photo**: next to GeoCLIP's Run again, a window shows the photo in
  full size (zoom with the wheel, move it with the right or middle button or with Space held)
  to draw a frame around the part to look at, e.g. a building behind a crowd. The result is
  shown as its own block, "GeoCLIP — part of the photo", next to the one for the whole photo,
  with dashed markers on the map; hovering it outlines the part on the photo. The key R opens
  the window. Runs on a part do not count in the Library page, the filters or the automatic
  runs. Any worker can do them: the app cuts the part from the full-size photo itself.
- Time neighbors: "Only this camera" keeps the photos of the photo's own camera only, on the
  next photos as well.

### Changed

- Back from a photo, the gallery opens where that photo is (the last one viewed, after
  stepping through others), like Immich's `?at=`; the browser's back button returns there too.
- The timeline scrubber labels a year at January, as Immich does, instead of at December, and
  shows a dot per month.
- Keyboard shortcuts work whatever the keyboard layout: on a Cyrillic one, for instance, the
  key of R is R.

## [0.2.3] - 2026-10-20

The reason why GeoCLIP failed on a photo is kept and shown, with a way to find those photos
and run them again; workers on other computers, with Docker or an NVIDIA GPU, are documented.

### Added

- Installation guide: workers on other computers in the home network, with Docker (Linux,
  Windows) or on an NVIDIA GPU (Windows, Linux), how to check, stop and update them
  ([docs/workers.md](docs/workers.md#a-worker-on-another-computer)).
- The Library page lists photos a module failed on by reason, with links to show them and to
  run them again.
- Gallery filter "Not processed": photos whose latest run of GeoCLIP failed, for any or one
  reason; the photo card then steps through them.
- "Open in Immich" link in the photo card. `STEWARD_IMMICH_PUBLIC_URL` sets the address used
  in the browser when `STEWARD_IMMICH_URL` is not reachable from it (e.g. a container name).

### Fixed

- When the app could not get a photo from Immich (a broken file, for instance), its GeoCLIP run
  waited for three time-outs of 5 minutes and failed as "lease_expired", without the reason.
  Now it fails at once with the reason; when Immich does not answer at all, the photo waits in
  the queue without using up its attempts.
- A worker reports a request the app refused instead of dropping the job silently.
- Two workers with the same name on different computers shared one entry, and stopping one
  showed the other as gone. Now the second one is refused while the first runs, with a clear
  message in its log.
- On Windows, a worker stopped with Ctrl+C now writes "stopped" to its log, as on Linux.

## [0.2.2] - 2026-10-18

### Added

- Ready-made Docker images on GitHub Container Registry, published for every release:
  `ghcr.io/ivamic/immich-steward-core` (`amd64`, `arm64`) and
  `ghcr.io/ivamic/immich-steward-worker` (`amd64`). `docker compose up -d` downloads them, so
  the images no longer have to be built on the server; `--build` still builds them from source.
- `STEWARD_VERSION` in `.env` to stay on a particular release.
- `THIRD_PARTY_NOTICES.md`: licenses of the software inside the images (also in `/app` of the
  images).

### Changed

- Updating is now `git pull`, `docker compose pull` and `docker compose up -d`
  ([docs/updating.md](docs/updating.md#updating)).

## [0.2.1] - 2026-10-18

### Changed

- The app has its own icon (a map pin with a picture) instead of the default Svelte logo.
- README: screenshots, how to give feedback and contribute, how to support the project.

### Added

- Security policy (`SECURITY.md`) with private vulnerability reporting.

## [0.2.0] - 2026-10-18

GeoCLIP suggests locations by the look of a photo, in a worker on the server or on another
computer; a photo card where the map always stays in view.

### Added

- Workers: separate processes that run heavy location modules for the core, on the same server
  or on another computer (they only connect to the core, which gives them the photos). Shared
  token `STEWARD_WORKER_TOKEN`, job queue with priorities, retries and leases.
- **GeoCLIP** location module: suggests up to five areas by the look of a photo. Runs
  automatically on photos without a location while a worker is connected
  (`STEWARD_AUTO_MODULES`; accounts take turns, newest photos first), or on request with **Run**
  in the photo card.
- Optional `worker` service in Docker Compose (CPU), with a model cache, a memory limit and an
  option to wait while the machine is busy (`STEWARD_WORKER_MAX_LOAD`).
- GeoCLIP suggestions are shown by confidence: below 25 % they are hidden as noise, 25–50 % are
  folded as weak ("probably only the region is right"), from 75 % they are marked as confident
  (`STEWARD_GEOCLIP_*`). The thresholds come from a check on photos with known locations.
- Confidence of every suggestion as a percentage next to its bar.
- Gallery filter "Confident GeoCLIP guess": photos without a location that GeoCLIP places
  confidently, ready to be checked and saved one after another.
- Gallery markers: a pin on a white disc for photos with a location (instead of a hard to see
  green dot), an orange crosshair for confident GeoCLIP guesses.
- Workers and the progress of module runs on the Library page.

### Changed

- Photo card in three columns that fill the window: the map always stays in view, the panel to
  pick the location and the suggestions scroll on their own, the photo and its details are on
  the right. On medium screens the two side columns become tabs; on small screens everything is
  stacked. Compact suggestion rows; hovering a row highlights its marker and the other way round.
  A click on a suggestion row shows it on the map without picking it; hovering a neighbor's
  thumbnail shows it enlarged.
- The main actions (Save, Skip, Not applicable) are at the top of the panel and bigger; Save turns
  green as soon as a point is picked, so that it is not forgotten.

## [0.1.0] - 2026-10-17

First usable version: review photos without location by hand, with suggestions from photos
taken close in time.

### Added

- Sign-in with an Immich email and password (the app creates and keeps its own API key) or
  with an API key. Each user sees only their own library. Sessions last 90 days and are
  extended on use.
- Sync of assets and albums from Immich v3.x: automatic every 15 minutes, full sync daily or on
  request.
- Gallery with a month timeline and scrubber, filters by group (without location, with
  location, skipped, not applicable), type, camera, album, dates and archive.
- Photo card: large map, address search (Photon), coordinate input (decimal or degrees),
  photo viewer with full-size zoom, keyboard shortcuts.
- Writing locations to Immich: a five-second window to cancel, history of changes with undo,
  the tag `steward/estimated` on every written location.
- "Skip" and "not applicable" marks that keep photos out of the to-do list.
- Location module contract and the first module, **time neighbors**: located photos within
  ±3 hours, interpolation between the photos before and after, the route drawn on the map with a
  before/after gradient, previews of the neighbor photos, cameras that can be excluded.
- Docker Compose setup (app + PostgreSQL with pgvector) and an installation guide
  ([docs/install.md](docs/install.md)).
- English and Russian user interface.

[Unreleased]: https://github.com/Ivamic/immich-steward/compare/v0.21.0...HEAD
[0.21.0]: https://github.com/Ivamic/immich-steward/compare/v0.20.0...v0.21.0
[0.20.0]: https://github.com/Ivamic/immich-steward/compare/v0.19.3...v0.20.0
[0.19.3]: https://github.com/Ivamic/immich-steward/compare/v0.19.2...v0.19.3
[0.19.2]: https://github.com/Ivamic/immich-steward/compare/v0.19.1...v0.19.2
[0.19.1]: https://github.com/Ivamic/immich-steward/compare/v0.19.0...v0.19.1
[0.19.0]: https://github.com/Ivamic/immich-steward/compare/v0.18.0...v0.19.0
[0.18.0]: https://github.com/Ivamic/immich-steward/compare/v0.17.1...v0.18.0
[0.17.1]: https://github.com/Ivamic/immich-steward/compare/v0.17.0...v0.17.1
[0.17.0]: https://github.com/Ivamic/immich-steward/compare/v0.16.0...v0.17.0
[0.16.0]: https://github.com/Ivamic/immich-steward/compare/v0.15.3...v0.16.0
[0.15.3]: https://github.com/Ivamic/immich-steward/compare/v0.15.2...v0.15.3
[0.15.2]: https://github.com/Ivamic/immich-steward/compare/v0.15.1...v0.15.2
[0.15.1]: https://github.com/Ivamic/immich-steward/compare/v0.15.0...v0.15.1
[0.15.0]: https://github.com/Ivamic/immich-steward/compare/v0.14.0...v0.15.0
[0.14.0]: https://github.com/Ivamic/immich-steward/compare/v0.13.2...v0.14.0
[0.13.2]: https://github.com/Ivamic/immich-steward/compare/v0.13.1...v0.13.2
[0.13.1]: https://github.com/Ivamic/immich-steward/compare/v0.13.0...v0.13.1
[0.13.0]: https://github.com/Ivamic/immich-steward/compare/v0.12.0...v0.13.0
[0.12.0]: https://github.com/Ivamic/immich-steward/compare/v0.11.0...v0.12.0
[0.11.0]: https://github.com/Ivamic/immich-steward/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/Ivamic/immich-steward/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/Ivamic/immich-steward/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/Ivamic/immich-steward/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/Ivamic/immich-steward/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/Ivamic/immich-steward/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/Ivamic/immich-steward/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/Ivamic/immich-steward/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/Ivamic/immich-steward/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/Ivamic/immich-steward/compare/v0.3.2...v0.4.0
[0.3.2]: https://github.com/Ivamic/immich-steward/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/Ivamic/immich-steward/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/Ivamic/immich-steward/compare/v0.2.5...v0.3.0
[0.2.5]: https://github.com/Ivamic/immich-steward/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/Ivamic/immich-steward/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/Ivamic/immich-steward/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/Ivamic/immich-steward/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/Ivamic/immich-steward/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/Ivamic/immich-steward/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Ivamic/immich-steward/releases/tag/v0.1.0
