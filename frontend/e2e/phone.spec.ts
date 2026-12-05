// SPDX-License-Identifier: AGPL-3.0-or-later
// The filters on a phone (D-276): no panel beside the photos, a button that opens it as a sheet
// from the bottom, and the button at the bottom of the sheet back to the photos.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

test.beforeEach(async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();
});

test('the filters open in a sheet from the bottom and apply at once', async ({ page }) => {
	await expect(page.getByRole('complementary', { name: 'Filters' })).toHaveCount(0);
	await page.getByRole('button', { name: 'Filters' }).click();
	const sheet = page.getByRole('dialog', { name: 'Filters' });
	await expect(sheet).toBeVisible();
	if (process.env.SCREENSHOTS) await page.screenshot({ path: 'test-results/phone-sheet.png' });

	const only = sheet
		.getByRole('radiogroup', { name: 'People' })
		.getByRole('radio', { name: 'only' });
	expect((await only.boundingBox())!.height).toBeGreaterThanOrEqual(44);
	await only.click();
	await expect(page).toHaveURL(/people=only/);

	const withPeople = photos.filter((p) => p.people).length;
	await sheet.getByRole('button', { name: `Show ${withPeople} photos and videos` }).click();
	await expect(sheet).toHaveCount(0);
	await expect(page.getByRole('button', { name: 'Filters · 1' })).toBeVisible();
	if (process.env.SCREENSHOTS) await page.screenshot({ path: 'test-results/phone-gallery.png' });
});

test('the filters, the type and the order are one row', async ({ page }) => {
	const filters = await page.getByRole('button', { name: 'Filters' }).boundingBox();
	const videos = await page.getByRole('radio', { name: 'Videos', exact: true }).boundingBox();
	const order = await page.getByRole('button', { name: 'Newest first' }).boundingBox();
	expect(Math.abs(filters!.y - videos!.y)).toBeLessThan(8);
	expect(Math.abs(filters!.y - order!.y)).toBeLessThan(8);
	expect(order!.x + order!.width).toBeLessThanOrEqual(390);
});

test('the map takes the same sheet', async ({ page }) => {
	await page.goto('/map');
	await expect(page.getByRole('complementary', { name: 'Filters' })).toHaveCount(0);
	await page.getByRole('button', { name: 'Filters' }).click();
	const sheet = page.getByRole('dialog', { name: 'Filters' });
	// Only what the map filters by.
	await expect(sheet.getByRole('button', { name: /To do/i })).toHaveCount(0);
	await expect(sheet.getByRole('radiogroup', { name: 'People' })).toBeVisible();
});
