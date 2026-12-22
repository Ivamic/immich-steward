# Albums

[← Using the app](usage.md)

The app changes albums of Immich on your click only, at once, and each change can be undone from
its notice. Photos never leave the library this way: taking a photo out of an album or deleting an
album leaves the photo where it was.

## Putting photos into an album

**Add to album** in the bar of chosen photos, or in the details
of the photo card (key **A** in both), opens a window with your albums, the ones changed lately
first. Type to find one, or type a new name and pick **New album "…"**; the arrows and Enter work
too. A box before each album tells whether the photos are in it already: a check when all of them
are, a dash when some ("already here: 3 of 5"), empty when none. Picking an album with some of the
photos adds the others. The notice says how many were added and how many were there already;
**Undo** takes out again only the photos added now, and deletes an album made by this step.

## The Albums page

The page shows your albums and the ones shared with you as tiles: the cover, the number
of photos, when they were taken. A shared album has a mark; one shared with you may be changed
only if its owner made you an editor. Search by name, and sort the albums by the latest change, by
name or by when the photos were taken.

- A click on an album opens it in the gallery of the app, with all its photos and every filter
  and order of the gallery (videos only, oldest first, …). The arrow opens it in Immich.
- **New album** makes an empty one. The pencil beside the name renames an album, the bin deletes
  it after asking: for everyone it is shared with, while its photos stay in the library. Only the
  owner of an album can rename or delete it.

## The API key

Changing albums needs the permissions `albumAsset.create`, `albumAsset.delete`,
`album.create`, `album.update` and `album.delete`. A key the app made gets them when you sign in
with your password again (**Sign out**, then sign in). A key you made yourself keeps the
permissions you gave it: add these in Immich (Account Settings → API Keys). Without them the
buttons are off, and the hint names the permission that is missing.
