// SPDX-License-Identifier: AGPL-3.0-or-later
// The thumbnails of the gallery come in order of need (D-299): those on screen first, a few at a
// time; one scrolled past before its turn is never asked for, one under way is dropped.
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

// `MAX_LOADING` of `lib/gallery/thumbnailQueue.ts`.
const AT_A_TIME = 8;

/** Four photos a day: more tiles on a screen than places in the queue. */
const dense = library().flatMap((photo, n) =>
	[0, 1, 2, 3].map((k) => ({
		...photo,
		id: `${photo.id.slice(0, -4)}${String(n * 4 + k).padStart(4, '0')}`,
		local_taken_at: photo.local_taken_at.replace('T12', `T${12 + k}`)
	}))
);

/** Thumbnails asked for, in order, and those the browser dropped; Immich never answers. */
async function silentThumbnails(page: Page) {
	const asked: string[] = [];
	const dropped = new Set<string>();
	const id = (url: string) => new URL(url).pathname.split('/')[3];
	page.on('requestfailed', (request) => {
		if (request.url().includes('/thumbnail')) dropped.add(id(request.url()));
	});
	await page.route('**/api/assets/*/thumbnail*', (route) => {
		asked.push(id(route.request().url()));
		// No answer: the queue stays full.
	});
	return { asked, dropped };
}

/** Ids of the tiles from the top of the screen to `screens` screens down. */
const within = (page: Page, screens = 1) =>
	page.evaluate(
		(screens) =>
			[...document.querySelectorAll<HTMLAnchorElement>('a.tile')]
				.filter((a) => {
					const box = a.getBoundingClientRect();
					return box.bottom > 0 && box.top < screens * window.innerHeight;
				})
				.map((a) => a.dataset.asset ?? ''),
		screens
	);

test('the tiles on screen are asked for first, a few at a time', async ({ page }) => {
	await fakeCore(page, dense);
	const { asked } = await silentThumbnails(page);
	await page.goto('/');
	await expect.poll(() => asked.length).toBe(AT_A_TIME);
	// Still that many: the rest wait for a place.
	await page.waitForTimeout(300);
	expect(asked).toHaveLength(AT_A_TIME);
	const visible = await within(page);
	expect(visible.length).toBeGreaterThan(0);
	// All of the places went to tiles on screen.
	expect(visible.length).toBeGreaterThanOrEqual(AT_A_TIME);
	expect(asked.every((id) => visible.includes(id))).toBe(true);
});

test('tiles scrolled past are dropped or never asked for', async ({ page }) => {
	await fakeCore(page, dense);
	const { asked, dropped } = await silentThumbnails(page);
	await page.goto('/');
	await expect.poll(() => asked.length).toBe(AT_A_TIME);
	const underWay = [...asked];
	// About to come on screen, but waiting for a place.
	const waiting = (await within(page, 2)).filter((id) => !asked.includes(id));
	expect(waiting.length).toBeGreaterThan(0);

	await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
	await expect.poll(async () => (await within(page)).length).toBeGreaterThan(0);

	await expect.poll(() => underWay.every((id) => dropped.has(id))).toBe(true);
	// The places went to the tiles at the bottom.
	await expect.poll(() => asked.length).toBeGreaterThan(AT_A_TIME);
	expect(asked.filter((id) => waiting.includes(id))).toEqual([]);
});
