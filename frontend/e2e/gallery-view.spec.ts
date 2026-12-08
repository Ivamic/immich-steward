// SPDX-License-Identifier: AGPL-3.0-or-later
// How the gallery shows its photos (D-301): the size of the tiles in steps, their shape and how
// the photo sits in them, kept in the personal settings.
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();

/** The tiles in the first row of the first day, and the size of the first one. */
async function firstRow(page: Page) {
	const tiles = page.locator('.grid').first().locator('[data-asset]');
	const boxes = await tiles.evaluateAll((all) =>
		all.map((tile) => {
			const box = tile.getBoundingClientRect();
			return { top: Math.round(box.top), width: box.width, height: box.height };
		})
	);
	return {
		columns: boxes.filter((box) => box.top === boxes[0].top).length,
		width: boxes[0].width,
		height: boxes[0].height
	};
}

test('the filter panel keeps its width beside thumbnails of their real size', async ({ page }) => {
	// The gallery took its width from its content: thumbnails as large as Immich sends them
	// asked for several screens, and the panel was squeezed to a strip.
	await fakeCore(page, photos);
	for (const width of [1920, 1280]) {
		await page.setViewportSize({ width, height: 900 });
		await page.goto('/');
		await expect(page.locator('[data-asset] img').first()).toBeVisible();
		await expect
			.poll(() => page.locator('.panel').evaluate((e) => e.getBoundingClientRect().width))
			.toBe(304);
		const gallery = await page.locator('.main').evaluate((e) => e.getBoundingClientRect().right);
		expect(gallery).toBeLessThanOrEqual(width);
	}
});

test.describe('on a wide screen', () => {
	test.use({ viewport: { width: 1280, height: 900 } });

	test.beforeEach(async ({ page }) => {
		// Every photo on one day, so that a row is full.
		await fakeCore(
			page,
			photos.map((photo) => ({ ...photo, local_taken_at: '2024-08-01T12:00:00' }))
		);
		await page.goto('/');
		await expect(page.locator('[data-asset]').first()).toBeVisible();
	});

	test('the size, the shape and the fit change the tiles and are kept', async ({ page }) => {
		const before = await firstRow(page);
		expect(before.height).toBeCloseTo(before.width, 0);

		const size = page.getByRole('slider', { name: 'Tile size' });
		await size.fill('0');
		await expect.poll(async () => (await firstRow(page)).columns).toBeGreaterThan(before.columns);
		await size.fill('4');
		await expect.poll(async () => (await firstRow(page)).columns).toBeLessThan(before.columns);

		// The squares at the ends step it: at the largest, only the smaller one does.
		const larger = page.getByRole('button', { name: 'Larger', exact: true });
		const smaller = page.getByRole('button', { name: 'Smaller', exact: true });
		await expect(larger).toBeDisabled();
		await smaller.click();
		await expect(size).toHaveValue('3');
		await expect(larger).toBeEnabled();
		await larger.click();
		await expect(size).toHaveValue('4');

		await page
			.getByRole('radiogroup', { name: 'Tile shape' })
			.getByRole('radio', { name: '4:3' })
			.click();
		await expect
			.poll(async () => {
				const row = await firstRow(page);
				return Math.round((row.height / row.width) * 100);
			})
			.toBe(75);

		await page
			.getByRole('radiogroup', { name: 'How the photo sits' })
			.getByRole('radio', { name: 'Fit' })
			.click();
		const picture = page.locator('[data-asset] img').first();
		await expect(picture).toHaveCSS('object-fit', 'contain');

		// Kept: the same after the page is opened again.
		const kept = await firstRow(page);
		await page.reload();
		await expect(page.locator('[data-asset]').first()).toBeVisible();
		await expect.poll(async () => (await firstRow(page)).columns).toBe(kept.columns);
		await expect(page.getByRole('slider', { name: 'Tile size' })).toHaveValue('4');
		await expect(picture).toHaveCSS('object-fit', 'contain');
	});
});

test.describe('on a phone', () => {
	test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

	test('the view opens in a sheet; three columns by default', async ({ page }) => {
		await fakeCore(
			page,
			photos.map((photo) => ({ ...photo, local_taken_at: '2024-08-01T12:00:00' }))
		);
		await page.goto('/');
		await expect(page.locator('[data-asset]').first()).toBeVisible();
		expect((await firstRow(page)).columns).toBe(3);

		await page.getByRole('button', { name: 'View' }).click();
		const sheet = page.getByRole('dialog', { name: 'View' });
		await expect(sheet).toBeVisible();
		await sheet.getByRole('slider', { name: 'Tile size' }).fill('1');
		await expect.poll(async () => (await firstRow(page)).columns).toBe(5);
	});
});
