# Groups

[← Using the app](usage.md)

The **Groups** page gathers the photos of one view by itself: the same yard, the same stretch of
beach, the same room, with a location or without. Its use is simple: when the photos with a location
agree on a spot, the others can get that place in one step. Along the way it shows places that do
not fit, and photos that tell nothing of where they were taken.

Groups need the vectors of **Similar photos**, so they need a [worker](workers.md) with that module.
The first time, the app compares every photo with the others: about 40 ms per photo, more than an
hour for 100 000 photos, in the background; the page shows how far it got. New photos are then
added on their own. Nothing is written to Immich until you save a location.

A group means "these photos look alike". That is often the same place, but it can be the same pet,
the same people or the same kind of scene. What tells you it is a place is the map: photos with a
location that lie together. A photo is in one group at most.

## The list of groups

Groups you named come first, then the largest. The views narrow the list:

- **Place can be set**: the photos with a location share one spot and others have none, the most to
  gain first. This is the place to start. It takes at least 3 photos with a location, and 70 % of
  them within 1 km of each other.
- **With photos without a location**, **With photos with a location**.
- **Spread out on the map**: the photos with a location lie more than 1 km apart. A good place to
  look for mistakes.
- **No sign of a place** and **Dissolved**: see below.

Groups in a [folder](#folders) are shown as the tile of the folder; **Without folders**, after the
line, lists all the groups. The list loads as you scroll, and coming back from a group opens it
where you left it. The pencil next to the name of a group renames it in place. Groups are chosen
with the circle on their cover, as photos are; **Into a folder** puts the chosen ones into a folder.

## The page of a group

The map shows the photos with a location; those that lie close form a number. A click on a point or
a number chooses its photos, another click takes them off the choice. Below are all the photos of the
group, with filters: **Center** (the photos closest to the rest, marked with a crosshair), **With a
location**, **Without a location** and, while some are chosen, **Chosen**. **Least similar first**
puts on top the photos that may not belong here, with a number from 0 to 1.

Photos are chosen as in the [gallery](gallery.md#several-photos-at-once), and the bar at the bottom is the same,
with **Take out of the group** and **No sign of a place** added. Press and hold a photo to see it
large. A photo opened from a group goes back to it, at the same place.

## Setting the place of a group

When most photos with a location lie in one spot, the page says how many, and **Set the place**
opens the location window with that spot and all the photos without a location. Look at the spot
on the map before you save: **the photos with a location can themselves be wrong**. Several wrong
ones in one place look just like a right one. The page tells how many of them were placed in
Steward, which may be a sign that the spot rests on guesses rather than on a camera. The save can be
undone like any other.

The **Set location** window suggests the spots of the group for photos you chose by hand as well, so
a group that lies in two places can be set part by part.

## Looking inside a group

Above the photos, **In a row** can be changed to:

- **By month**, oldest first. A subject may have moved: a pet in one house for years, then in
  another. Letters tell the spots apart, A being the largest, and each month shows which ones it
  has, so the border shows as A, A, A, B, B. The buttons choose the photos without a location of
  the month, of **this and earlier** months, or of **this and later** ones. **Spots:** above the
  months chooses the photos of a spot, which shows them on the map.
- **By similarity**: the group falls into scenes, by the rule of the groups made stricter. **Loose**,
  **Medium** and **Strict** are three levels; photos in no scene are under *The rest*. This is only
  a look: the group stays as it is.

## Finding what does not fit

- **Apart from the main spot**: a filter and violet points on the map for the photos more than 1 km
  from the place most of the group shares. It shows only in a group with such a place. These photos
  are not called wrong: the main spot itself may be the mistake, when most of the photos carry the
  same wrong coordinates.
- **Other groups in this spot**: other views of the same place, found by coordinates, not by
  similarity. A kitchen and a bedroom do not look alike, but they are in one house.
- **Just short of this group**: similar photos that are in no group. Choose those that belong here
  and add them, or mark them.
- **Maybe the same scene**: other groups that look like this one, with how alike they are, and
  **different places** when their main spots lie more than 1 km apart. Put them into one
  [folder](#folders) to see them together.

## Photos with no sign of a place

Some photos tell nothing of where they were taken: a pet up close, a document, a plate of food. Worse,
a pet photographed in two places links them. Mark such photos, one by one or a whole group:

- They are no longer a source of suggestions: other photos do not get their place from them.
- They link nothing, so a group that held together only through them falls apart at the next
  rebuild.
- Nothing changes in Immich, and a marked photo still gets suggestions in its own card, which says
  that it is marked.

A marked photo stays with its group, shown apart under **No sign of a place**: it was still taken
there, so **Set the place** can include it. **Bring back** returns it. The view **No sign of a
place** in the list shows the marked groups and all the single photos, which can come back as
chosen, or all at once with **Bring all back**. That cannot be undone. Photos are marked from the
bar of chosen photos anywhere (gallery, map, a group, a folder) and from the photo card.

**The app marks photos too.** A photo with at least 3 of its 30 most similar photos marked by you, at
least 0.5 alike, gets the mark. Your marks count, of single photos and of whole groups; those of the
app do not, so the marks do not spread by themselves. When your marks go, so do the app's that rested
on them. In the list, **Marked by you** and **Marked by the app** (✨) tell them apart: **Confirm the
chosen** makes a mark of the app yours, **Bring back** takes it off, and the app does not mark that
photo again (nor one you took out of a marked group) until you mark it yourself. **Settings → Groups**
turns this off or sets how many marks and how alike.

**Maybe no sign of a place**, from the view **No sign of a place**, finds photos to look at; nothing
is marked until you choose:

- **By description**: the smart search of Immich finds photos that match "documents", "a dog up
  close", "food" and other ready descriptions, or your own. Only the text goes to Immich, which
  needs its smart search (machine learning) on. The ready descriptions are in English, which every
  model of Immich understands; write your own in the language of the model your Immich uses.
- **Alike but far apart**: photos whose most similar photos with a location look alike and lie more
  than 10 km apart, the same view in many places.
- **Groups scattered on the map** leads to that view of the list.

Mark what tells nothing, not everything with a pet in it: a pet that lives at one place may be just
what tells the place. If the photos with a location of a group agree on a spot, the group is useful,
whatever holds it together.

## Turned photos

The tab **Turned photos** of the Groups page lists the photos that seem to lie on their side: the orientation
module of a worker looks at every photo once, as Immich shows it. They come in two groups,
*turn right* and *turn left* (upside down only when turned on in the
[settings](configuration.md#suggestions)), the surest first, as Immich shows them now.
**Show after the turn** (orange) shows the previews as the photos would look once turned, with an
orange note above them; **Show as in Immich now** goes back. The browser remembers the choice.

Choose photos (as in the gallery, **Choose all** for a group) and:

- **Turn in Immich**: each photo is turned by the turn of its group, the same way as the rotate
  of the gallery (it keeps your other edits in Immich). Once Immich has made the new preview,
  the photo leaves the list and the modules look at it again.
- **Not turned**: the photo is right as it is (a view from above, a reflection, a picture on
  purpose at an angle) and is not offered again, unless its image changes. The notice can undo it.
  The filter **Kept as they are** shows these photos as Immich has them; **Offer again** puts the
  chosen ones back in the list.

Nothing is written to Immich until you press **Turn in Immich**.

## Folders

A folder keeps groups together: one place seen from many sides (yard, kitchen, street of a house), or
all the documents. The groups themselves do not change, and a group is in one folder at most.
**To a folder…** on the page of a group, or **Into a folder** for the groups chosen in the list,
puts them into a folder or a new one.

The page of a folder shows its groups:

- **All together**: all their photos, the map with a color per group, and the legend of the groups:
  choose some to see only their photos and points. When most photos with a location share one spot,
  **Set the place** works as in a group, with the spots of the whole folder in the location
  window.
- **By group**: their tiles, renamed with the pencil, **Change the folder** and **Take out of the
  folder**, for one group or for the chosen ones.

A folder can be renamed, deleted (its groups stay) and have all its groups marked with **No sign of a
place**. Photos and groups opened from a folder lead back to it. Rebuilds keep the folders, as they
keep names.

## Changing groups

- **The name** is yours to give, in the field on top, or with the pencil on its tile.
- **Take out of the group**: the photo leaves and stops linking to that group; **Taken out** shows
  it, and **Bring back** returns it.
- **Dissolve**: the photos of the group stop linking to each other and may join other groups, or
  stay in none. The view **Dissolved** brings it back, with its name.

The groups are built again by themselves after such changes, in about a minute, as new photos come,
and once a day. What you did stays: names, folders, photos added or taken out, marks. Groups are not
merged: put groups of one place into a [folder](#folders) instead.

**Settings → Groups** sets how strict groups are, each family member on their own; a change rebuilds
them in the background:

- **Similarity of close photos**, 0.47 by default: higher gives smaller, more exact groups, lower
  gives larger ones that may mix different places.
- **Close photos needed to hold a group together**, 3 by default.
- **Only mutual neighbors**: leave it on; without it, groups can chain into thousands of photos from
  different places.

Under **No sign of a place**, the marks of the app: on or off, how many photos marked by you among
the most similar (3), and how alike (0.5); higher gives fewer marks.

Large groups whose photos lie in different places, beaches for example, are split with a stricter
similarity by themselves. **Compare all photos again** repeats the first pass and is rarely needed.
**Build the groups from scratch** removes names, your changes to groups and marks on whole groups;
marks on single photos stay, and folders stay, empty.
