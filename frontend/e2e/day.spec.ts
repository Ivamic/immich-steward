// SPDX-License-Identifier: AGPL-3.0-or-later
// The Day on the map (D-319): the photos of every camera of a day on one time, a time scale with
// a lane per camera, and a photo without a location set on the way of the day by hand.
import { expect, test } from '@playwright/test';
import { day } from './day-data.js';
import { fakeCore } from './fake-api.js';

test('a photo of the day is set on the way of the day', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, undefined, {
		days: { latest: '2024-05-14', by: { '2024-05-14': day } }
	});

	// From the menu: the latest day with a photo without a location.
	await page.goto('/day');
	await expect(page).toHaveURL(/\/day\/2024-05-14$/);
	await expect(page.getByRole('heading', { level: 1 })).toContainText('2024');
	await expect(page.getByRole('heading', { name: 'Without a location: 2' })).toBeVisible();
	await expect(page.getByRole('img', { name: 'Time scale of the day' })).toBeVisible();
	await expect(page.locator('.timeline .badge')).toHaveText(['−1 h 7 min']);

	await page.getByTitle('IMG_0050.JPG · 10:00').first().click();
	const chosen = page.getByRole('region', { name: 'IMG_0050.JPG' });
	await expect(chosen).toContainText('On the way between PHONE_1.HEIC and PHONE_2.HEIC');
	await expect(chosen).toContainText('≈ 10:00 on the time of the day');

	await chosen.getByRole('button', { name: 'Set here' }).click();
	// Shown at once as set; the next photo to place is chosen.
	await expect(page.getByRole('heading', { name: 'Without a location: 1' })).toBeVisible();
	await expect(page.getByRole('region', { name: 'IMG_0051.JPG' })).toBeVisible();
	// On the scale, a stroke with a location now: three of four.
	await expect(page.locator('.timeline .mark:not(.mark--hollow)')).toHaveCount(3);

	// The day before with photos without a location: Shift + ←.
	await page.locator('body').click({ position: { x: 5, y: 5 } });
	await page.keyboard.press('Shift+ArrowLeft');
	await expect(page).toHaveURL(/\/day\/2024-05-10$/);
});
