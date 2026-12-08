// SPDX-License-Identifier: AGPL-3.0-or-later
// An <img> of the gallery loads its thumbnail as the browser loads lazy images: when it comes
// near the screen, decoded off the main thread. One still loading when its tile goes (its month
// farther than `NEAR_VIEWPORT` from the screen, MonthSection) is dropped: its address taken away,
// the browser cancels the request, and the core does not ask Immich for it. Shown with the class
// `loaded` once drawn (the tile fades it in).
//
// 0.18 first had its own queue here (at most 8 at a time, those on screen first, D-299), then an
// observer of each tile to drop it a screen away: the drag along the scrubber stuttered, both
// cost more than they saved (`bench/scroll.bench.ts`, D-306).
import type { Action } from 'svelte/action';
import { queuedThumbnail } from './thumbnailQueued.js';

const lazyThumbnail: Action<HTMLImageElement, string> = (img, initial) => {
	let url = initial;
	const drawn = () => img.classList.add('loaded');
	img.addEventListener('load', drawn);
	img.loading = 'lazy';
	img.decoding = 'async';
	img.src = url;

	return {
		update(next) {
			// Another version of the thumbnail (the photo turned or edited).
			if (next === url) return;
			url = next;
			img.classList.remove('loaded');
			img.src = url;
		},
		destroy() {
			img.removeEventListener('load', drawn);
			// A request under way goes with the tile.
			if (!img.complete) img.removeAttribute('src');
		}
	};
};

// TEMPORARY, for comparing on staging (D-306); removed before the release. `?thumbs=queue` loads
// the thumbnails as the first 0.18 builds did, `?thumbs=0.17` as 0.17 did (lazy, never dropped),
// `?thumbs=new` goes back to the above; the choice is kept by the browser.

/** As 0.17: the browser's lazy loading alone. */
const plainThumbnail: Action<HTMLImageElement, string> = (img, initial) => {
	const drawn = () => img.classList.add('loaded');
	img.addEventListener('load', drawn);
	img.loading = 'lazy';
	img.decoding = 'async';
	img.src = initial;
	return {
		update(next) {
			if (img.getAttribute('src') === next) return;
			img.classList.remove('loaded');
			img.src = next;
		},
		destroy() {
			img.removeEventListener('load', drawn);
		}
	};
};

type Mode = 'new' | 'queue' | '0.17';
const KEY = 'steward.thumbs';

function chosenMode(): Mode {
	try {
		const asked = new URL(location.href).searchParams.get('thumbs');
		if (asked === 'new' || asked === 'queue' || asked === '0.17') {
			if (asked === 'new') localStorage.removeItem(KEY);
			else localStorage.setItem(KEY, asked);
		}
		const kept = localStorage.getItem(KEY);
		return kept === 'queue' || kept === '0.17' ? kept : 'new';
	} catch {
		return 'new';
	}
}

/** The way thumbnails load now (see `chosenMode`). */
export const thumbnailMode: Mode = typeof window === 'undefined' ? 'new' : chosenMode();
if (thumbnailMode !== 'new') console.info(`Thumbnails load as in mode "${thumbnailMode}"`);

export const thumbnail: Action<HTMLImageElement, string> =
	thumbnailMode === 'queue'
		? queuedThumbnail
		: thumbnailMode === '0.17'
			? plainThumbnail
			: lazyThumbnail;
