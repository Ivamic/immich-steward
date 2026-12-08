// SPDX-License-Identifier: AGPL-3.0-or-later
// An <img> of the gallery loads its thumbnail as the browser loads lazy images: when it comes
// near the screen, decoded off the main thread. One still loading when it goes farther than a
// screen from the screen is dropped (its address taken away: the browser cancels the request,
// and the core does not ask Immich for it), and asked for again if it comes back. Shown with the
// class `loaded` once drawn (the tile fades it in).
//
// 0.18 first had its own queue here (at most 8 at a time, those on screen first, D-299): the
// jumps of a scroll then stuttered, 748 ms of long tasks in 6 jumps against 273 ms this way
// (`bench/scroll.bench.ts`, median of 4, 2026-12-08).
import type { Action } from 'svelte/action';

// A screen above and below: farther, a thumbnail still loading is dropped.
const NEAR_MARGIN = '100% 0px';

interface Watched {
	near: boolean;
	changed(): void;
}

const watched = new WeakMap<Element, Watched>();
let near: IntersectionObserver | null = null;

/** One observer for all the tiles: of the screen with a screen around it. */
function observer(): IntersectionObserver {
	near ??= new IntersectionObserver(
		(entries) => {
			for (const entry of entries) {
				const state = watched.get(entry.target);
				if (!state) continue;
				state.near = entry.isIntersecting;
				state.changed();
			}
		},
		{ rootMargin: NEAR_MARGIN }
	);
	return near;
}

export const thumbnail: Action<HTMLImageElement, string> = (img, initial) => {
	let url = initial;
	const loading = () => img.hasAttribute('src') && !img.complete;
	const state: Watched = {
		// Until the observer says: the browser's lazy loading decides.
		near: true,
		changed() {
			if (!state.near && loading()) img.removeAttribute('src');
			else if (state.near && !img.hasAttribute('src')) img.src = url;
		}
	};
	const drawn = () => img.classList.add('loaded');
	img.addEventListener('load', drawn);
	img.loading = 'lazy';
	img.decoding = 'async';
	img.src = url;
	watched.set(img, state);
	observer().observe(img);

	return {
		update(next) {
			// Another version of the thumbnail (the photo turned or edited).
			if (next === url) return;
			url = next;
			img.classList.remove('loaded');
			img.src = url;
		},
		destroy() {
			near?.unobserve(img);
			watched.delete(img);
			img.removeEventListener('load', drawn);
			// A request under way goes with the tile.
			if (loading()) img.removeAttribute('src');
		}
	};
};
