# The locked folder

[← Using the app](usage.md)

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

## Open and closed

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
