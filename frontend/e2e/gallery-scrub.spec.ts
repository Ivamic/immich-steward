// SPDX-License-Identifier: AGPL-3.0-or-later
// The scrubber dragged fast (D-310): the months flying by are neither fetched nor drawn; where the
// drag stops, even still held, they are.
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, type FakePhoto } from './fake-api.js';

/** Four years of photos, two a day, newest first. */
function years(): FakePhoto[] {
	const photos: FakePhoto[] = [];
	for (let day = Date.UTC(2024, 11, 31); day >= Date.UTC(2021, 0, 1); day -= 86_400_000) {
		const date = new Date(day).toISOString().slice(0, 10);
		for (const hour of ['18', '09']) {
			const n = photos.length;
			photos.push({
				id: `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`,
				local_taken_at: `${date}T${hour}:00:00`,
				type: 'IMAGE',
				people: false,
				camera: 'Canon|EOS R6',
				width: 4000,
				height: 3000
			});
		}
	}
	return photos;
}

/** Some tile is on screen. */
async function tilesInView(page: Page) {
	await expect
		.poll(() =>
			page.evaluate(() =>
				[...document.querySelectorAll('[data-asset]')].some((tile) => {
					const box = tile.getBoundingClientRect();
					return box.bottom > 0 && box.top < window.innerHeight;
				})
			)
		)
		.toBe(true);
}

/** The months asked for, in order. */
function monthsAsked(page: Page): string[] {
	const asked: string[] = [];
	page.on('request', (request) => {
		const month = new URL(request.url()).searchParams.get('month');
		if (month && new URL(request.url()).pathname === '/api/assets') asked.push(month);
	});
	return asked;
}

test.beforeEach(async ({ page }) => {
	await page.setViewportSize({ width: 1280, height: 800 });
	await fakeCore(page, years());
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();
});

test('the months a fast drag flies by are not fetched; where it stops, they are', async ({
	page
}) => {
	const asked = monthsAsked(page);
	const bar = (await page.locator('.scrubber').boundingBox())!;
	const x = bar.x + bar.width / 2;
	await page.mouse.move(x, bar.y + 5);
	await page.mouse.down();
	for (let i = 1; i <= 20; i++) {
		await page.mouse.move(x, bar.y + (bar.height * 0.9 * i) / 20);
	}
	// Still held, still: the drag has stopped.
	await tilesInView(page);
	await page.mouse.up();
	// Four years down, a few months at the end, not all on the way. A busy machine may hold a
	// move longer than the pause that means a stop, and the months there are fetched then: a
	// couple at most of the 36 on the way.
	expect(asked.length).toBeGreaterThan(0);
	expect(asked.length).toBeLessThan(12);
	expect(asked.at(-1)! < '2022').toBe(true);
	expect(asked.filter((month) => month >= '2022').length).toBeLessThanOrEqual(3);
});

test('a pause while still held shows the months there', async ({ page }) => {
	const bar = (await page.locator('.scrubber').boundingBox())!;
	const x = bar.x + bar.width / 2;
	await page.mouse.move(x, bar.y + 5);
	await page.mouse.down();
	for (let i = 1; i <= 10; i++) await page.mouse.move(x, bar.y + (bar.height * 0.5 * i) / 10);
	const asked = monthsAsked(page);
	// Held, not moving: the months where it stopped come.
	await tilesInView(page);
	expect(asked.length).toBeGreaterThan(0);
	await page.mouse.up();
});
