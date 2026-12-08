// SPDX-License-Identifier: AGPL-3.0-or-later
// Choosing photos in the gallery (D-303): the circle of a day in the margin, with "–" for part of
// the day and ✓ for all of it; the bar of actions over the middle of the gallery, its actions
// by the mode; the account in the header.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

// Two days of six photos.
const photos = library()
	.slice(0, 12)
	.map((photo, n) => ({ ...photo, local_taken_at: `2024-08-0${n < 6 ? 2 : 1}T12:00:00` }));

test.use({ viewport: { width: 1280, height: 900 } });

test.beforeEach(async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();
});

test('the circle of a day: in the margin, part of the day, all of it, none', async ({ page }) => {
	const day = page.getByRole('button', { name: /Choose the photos of/ }).first();
	const heading = page.getByRole('heading', { level: 3 }).first();
	const tile = page.locator('[data-asset]').first();
	// The date and the tiles keep one edge; the circle stands left of both.
	const [circle, title, first] = [
		await day.boundingBox(),
		await heading.boundingBox(),
		await tile.boundingBox()
	];
	expect(Math.round(title!.x)).toBe(Math.round(first!.x));
	expect(circle!.x + circle!.width).toBeLessThanOrEqual(first!.x);
	// Not against the filter panel: a gap of at least 6 px.
	const panel = await page.locator('.panel').boundingBox();
	expect(circle!.x - (panel!.x + panel!.width)).toBeGreaterThanOrEqual(6);

	await page
		.getByRole('button', { name: /^Choose / })
		.nth(1)
		.click({ force: true });
	await expect(day).toHaveAttribute('aria-pressed', 'mixed');
	await day.click();
	await expect(day).toHaveAttribute('aria-pressed', 'true');
	await expect(page.getByRole('toolbar')).toContainText('6 chosen');
	await day.click();
	await expect(day).toHaveAttribute('aria-pressed', 'false');
	await expect(page.getByRole('toolbar')).toHaveCount(0);
});

test('the bar of actions: over the middle of the gallery, the actions of the mode', async ({
	page
}) => {
	await page
		.getByRole('button', { name: /Choose the photos of/ })
		.first()
		.click({ force: true });
	const bar = page.getByRole('toolbar', { name: 'Actions on the chosen photos' });
	await expect(bar.getByRole('button', { name: 'Set location' })).toBeVisible();
	await expect(bar.getByRole('button', { name: 'Location not applicable' })).toBeVisible();
	await expect(bar.getByRole('button', { name: 'No sign of a place' })).toBeVisible();

	const [box, gallery] = [await bar.boundingBox(), await page.locator('.main').boundingBox()];
	expect(Math.abs(box!.x + box!.width / 2 - (gallery!.x + gallery!.width / 2))).toBeLessThan(2);

	// View: an album is the main action, turning is under "⋯".
	await page.getByRole('radio', { name: 'View' }).click();
	await page
		.getByRole('button', { name: /Choose the photos of/ })
		.first()
		.click({ force: true });
	await expect(bar.getByRole('button', { name: 'Set location' })).toHaveCount(0);
	await expect(bar.getByRole('button', { name: 'Add to album' })).toHaveClass(/st-btn--primary/);
	await bar.getByRole('button', { name: 'More actions' }).click();
	await expect(bar.getByRole('menu').getByRole('button', { name: 'Rotate 180°' })).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(bar.getByRole('menu')).toHaveCount(0);
});

test('the account: its letter and name, signing out in its menu', async ({ page }) => {
	const account = page.getByRole('button', { name: 'Account Test: sign out' });
	await expect(account).toContainText('T');
	await account.click();
	await expect(page.getByRole('menuitem', { name: 'Sign out' })).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('menuitem', { name: 'Sign out' })).toHaveCount(0);
});
