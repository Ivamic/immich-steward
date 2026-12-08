// SPDX-License-Identifier: AGPL-3.0-or-later
// TEMPORARY, for comparing on staging (D-306): the queue of the first 0.18 builds. Removed before
// the release together with `thumbnailQueue.ts` and the switch in `thumbnail.ts`.
// An <img> of the gallery takes its thumbnail through the queue (`thumbnailQueue`, D-299): asked
// for when it comes within a screen of the screen, ahead of the others while on it, dropped when
// it goes farther. Shown with the class `loaded` once drawn (the tile fades it in).
import type { Action } from 'svelte/action';
import { ThumbnailQueue, type Ticket, type Urgency } from './thumbnailQueue.js';

// A screen above and below: asked for before it comes on screen.
const NEAR_MARGIN = '100% 0px';

export const thumbnails = new ThumbnailQueue();

interface Watched {
	onScreen: boolean;
	near: boolean;
	changed(): void;
}

const watched = new WeakMap<Element, Watched>();
let onScreen: IntersectionObserver | null = null;
let near: IntersectionObserver | null = null;

/** Two observers for all the tiles: of the screen, and of the screen with a screen around. */
function observers(): [IntersectionObserver, IntersectionObserver] {
	const seen =
		(key: 'onScreen' | 'near') =>
		(entries: IntersectionObserverEntry[]): void => {
			for (const entry of entries) {
				const state = watched.get(entry.target);
				if (!state) continue;
				state[key] = entry.isIntersecting;
				state.changed();
			}
		};
	onScreen ??= new IntersectionObserver(seen('onScreen'));
	near ??= new IntersectionObserver(seen('near'), { rootMargin: NEAR_MARGIN });
	return [onScreen, near];
}

export const queuedThumbnail: Action<HTMLImageElement, string> = (img, initial) => {
	let url = initial;
	let ticket: Ticket | null = null;
	let objectUrl: string | null = null;
	const state: Watched = { onScreen: false, near: false, changed };

	const drawn = () => img.classList.add('loaded');
	img.addEventListener('load', drawn);

	function changed() {
		if (objectUrl || img.getAttribute('src')) return;
		if (!state.onScreen && !state.near) {
			ticket?.cancel();
			ticket = null;
			return;
		}
		const urgency: Urgency = state.onScreen ? 'visible' : 'near';
		if (ticket) {
			ticket.setUrgency(urgency);
			return;
		}
		const mine = thumbnails.request(url, urgency);
		ticket = mine;
		mine.done.then(
			(loaded) => {
				if (ticket !== mine) return URL.revokeObjectURL(loaded);
				ticket = null;
				objectUrl = loaded;
				img.src = loaded;
			},
			() => {
				if (ticket !== mine) return;
				ticket = null;
				// The browser asks for it itself and shows what it can (an error stays visible).
				img.src = url;
			}
		);
	}

	function reset() {
		ticket?.cancel();
		ticket = null;
		if (objectUrl) URL.revokeObjectURL(objectUrl);
		objectUrl = null;
		img.removeAttribute('src');
		img.classList.remove('loaded');
	}

	const [screen, around] = observers();
	watched.set(img, state);
	screen.observe(img);
	around.observe(img);

	return {
		update(next) {
			// Another version of the thumbnail (the photo turned or edited).
			if (next === url) return;
			reset();
			url = next;
			changed();
		},
		destroy() {
			screen.unobserve(img);
			around.unobserve(img);
			watched.delete(img);
			img.removeEventListener('load', drawn);
			reset();
		}
	};
};
