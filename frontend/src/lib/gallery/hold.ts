// SPDX-License-Identifier: AGPL-3.0-or-later
// The gallery rebuilt (the size or shape of the tiles, the width of the window, the filter panel
// folded) stays at the photo the user looked at (D-302): the anchor is a photo, not pixels. The
// first photo in view is kept with its place on the screen; after the rebuild the page scrolls so
// that it is there again.

export interface Held {
	/** The photo (its tile's `data-asset`). */
	id: string;
	/** The top of its tile from the top of the window, px. */
	top: number;
}

/** The first photo whose tile shows below `top` (the bars over the gallery), with its place.
 * Only the months near the screen are looked through: the others have no tiles. */
export function firstInView(root: ParentNode | null | undefined, top: number): Held | null {
	for (const month of root?.querySelectorAll<HTMLElement>('[data-month]') ?? []) {
		const box = month.getBoundingClientRect();
		if (box.bottom <= top) continue;
		if (box.top >= window.innerHeight) break;
		for (const tile of month.querySelectorAll<HTMLElement>('[data-asset]')) {
			const place = tile.getBoundingClientRect();
			if (place.bottom > top && tile.dataset.asset) {
				return { id: tile.dataset.asset, top: place.top };
			}
		}
	}
	return null;
}

/** Scrolls so that the held photo is where it was; false when its tile is not there. */
export function putBack(root: ParentNode | null | undefined, held: Held): boolean {
	const tile = root?.querySelector(`[data-asset="${CSS.escape(held.id)}"]`);
	if (!tile) return false;
	const off = tile.getBoundingClientRect().top - held.top;
	if (Math.abs(off) >= 1) window.scrollBy({ top: off, behavior: 'instant' });
	return true;
}
