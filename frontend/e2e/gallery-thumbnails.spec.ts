// SPDX-License-Identifier: AGPL-3.0-or-later
// The thumbnails of the gallery are asked for as they come near the screen, not the whole
// library; one still loading when the gallery goes far past it is dropped (D-306).
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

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

test('only the tiles near the screen are asked for', async ({ page }) => {
	await fakeCore(page, dense);
	const { asked } = await silentThumbnails(page);
	await page.goto('/');
	await expect(page.locator('a.tile').first()).toBeVisible();
	const visible = await within(page);
	expect(visible.length).toBeGreaterThan(0);
	await expect.poll(() => visible.every((id) => asked.includes(id))).toBe(true);
	await page.waitForTimeout(300);
	// The lazy loading of the browser looks a few screens ahead at most (Chrome: up to 3,000 px).
	const around = await within(page, 6);
	expect(asked.every((id) => around.includes(id))).toBe(true);
	expect(asked.length).toBeLessThan(dense.length / 4);
});

test('tiles scrolled far past while loading are dropped', async ({ page }) => {
	await fakeCore(page, dense);
	const { asked, dropped } = await silentThumbnails(page);
	await page.goto('/');
	await expect(page.locator('a.tile').first()).toBeVisible();
	const visible = await within(page);
	await expect.poll(() => visible.every((id) => asked.includes(id))).toBe(true);

	await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
	await expect.poll(async () => (await within(page)).length).toBeGreaterThan(0);

	// Immich never answered them: they were still loading, and they go.
	await expect.poll(() => visible.every((id) => dropped.has(id))).toBe(true);
	// The tiles at the bottom are asked for.
	const bottom = await within(page);
	await expect.poll(() => bottom.every((id) => asked.includes(id))).toBe(true);
});
