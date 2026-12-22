// SPDX-License-Identifier: AGPL-3.0-or-later
// An <img> of the gallery loads its thumbnail as the browser loads lazy images: when it comes
// near the screen, decoded off the main thread. One still loading when its tile goes (its month
// farther than `NEAR_VIEWPORT` from the screen, MonthSection) is dropped: its address replaced,
// the browser cancels the request, and the core does not ask Immich for it. Shown with the class
// `loaded` once drawn (the tile fades it in).
//
// 0.18 first had its own queue here (at most 8 at a time, those on screen first, D-299), then an
// observer of each tile to drop it a screen away: the drag along the scrubber stuttered, both
// cost more than they saved (`bench/scroll.bench.ts`, D-306).
import type { Action } from 'svelte/action';

export const thumbnail: Action<HTMLImageElement, string> = (img, initial) => {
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
			// A request under way goes with the tile. By another address, not by taking `src` away: the
			// tile is out of the page by now, and Chrome then keeps such an image for good, and the
			// whole gallery it was in with it (`e2e/memory.spec.ts`).
			if (!img.complete) img.src = 'data:,';
		}
	};
};
