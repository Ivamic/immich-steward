// SPDX-License-Identifier: AGPL-3.0-or-later
// The hat on the logo through 15 January 2027, and what it hides.
import { expect, test, type Page } from '@playwright/test';
import { fakeCore } from './fake-api.js';

async function open(page: Page, now: string) {
	await page.clock.setFixedTime(new Date(now));
	await fakeCore(page);
	await page.goto('/about');
	await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
}

test('the hat hides the snow, which is in nobody’s way', async ({ page }) => {
	await open(page, '2026-12-25T12:00:00');
	await expect(page.locator('canvas.snow')).toHaveCount(0);
	const hat = await page.locator('.hat svg').boundingBox();
	expect(hat!.width).toBeGreaterThan(20);
	await page.locator('.hat').click();
	await expect(page).toHaveURL(/\/about$/);
	const snow = await page.locator('canvas.snow').boundingBox();
	expect(snow).toEqual({ x: 0, y: 0, ...page.viewportSize()! });
	// Under the snow the page works, and the logo leads to the gallery as ever.
	await page.locator('.st-brand .word').click();
	await expect(page).toHaveURL(/\/$/);
	await expect(page.locator('canvas.snow')).toBeVisible();
});

test('no snow for those who asked for less motion', async ({ page }) => {
	await page.emulateMedia({ reducedMotion: 'reduce' });
	await open(page, '2027-01-15T23:00:00');
	await page.locator('.hat').click();
	await expect(page.locator('canvas.snow')).toHaveCount(0);
});

test('after the holidays the logo is as before', async ({ page }) => {
	await open(page, '2027-01-16T00:30:00');
	await expect(page.locator('.st-brand')).toBeVisible();
	await expect(page.locator('.hat')).toHaveCount(0);
});
