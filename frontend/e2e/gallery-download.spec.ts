// SPDX-License-Identifier: AGPL-3.0-or-later
// Downloading the chosen photos and opening one in Immich (D-311): in the mode "View" beside the
// album, in the mode "Work" under "⋯"; one photo as its original, several in one ZIP.
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();

async function choose(page: Page, count: number) {
	for (let i = 0; i < count; i++) {
		const tile = page.locator('.st-tile-cell').nth(i);
		await tile.hover();
		await tile.locator('.st-tile-check').click();
	}
	return page.getByRole('toolbar', { name: 'Actions on the chosen photos' });
}

test.beforeEach(async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();
	await page.getByRole('radio', { name: 'View' }).click();
	await expect(page.locator('[data-asset]').first()).toBeVisible();
});

test('one photo: its original, and it opens in Immich', async ({ page }) => {
	const bar = await choose(page, 1);
	const id = await page.locator('[data-asset]').first().getAttribute('data-asset');

	const saved = page.waitForEvent('download');
	await bar.getByRole('button', { name: 'Download' }).click();
	expect(new URL((await saved).url()).pathname).toBe(`/api/downloads/original/${id}`);

	const opened = page.waitForEvent('popup');
	await bar.getByRole('button', { name: 'Open in Immich' }).click();
	expect(new URL((await opened).url()).pathname).toBe(`/api/assets/${id}/in-immich`);
});

test('several photos: one ZIP; Immich opens only one', async ({ page }) => {
	const bar = await choose(page, 3);
	const asked = page.waitForRequest(
		(request) => request.url().endsWith('/api/downloads') && request.method() === 'POST'
	);
	const saved = page.waitForEvent('download');
	await bar.getByRole('button', { name: 'Download' }).click();
	expect((await asked).postDataJSON().ids).toHaveLength(3);
	expect(new URL((await saved).url()).pathname).toBe('/api/downloads/ticket-3');
	await expect(bar.getByRole('button', { name: 'Open in Immich' })).toBeDisabled();
});

test('without the permission downloading is off and says why', async ({ page }) => {
	await page.route('**/api/downloads/allowed', (route) =>
		route.fulfill({ json: { allowed: false, permission: 'asset.download' } })
	);
	const bar = await choose(page, 1);
	const button = bar.getByRole('button', { name: 'Download' });
	await expect(button).toBeDisabled();
	await button.hover({ force: true });
	await expect(page.getByText('Downloading needs the permission asset.download')).toBeVisible();
});

test('in the mode Work they are under "⋯"', async ({ page }) => {
	await page.getByRole('radio', { name: 'Work' }).click();
	const bar = await choose(page, 1);
	await expect(bar.getByRole('button', { name: 'Download' })).toHaveCount(0);
	await bar.getByRole('button', { name: 'More actions' }).click();
	const menu = bar.getByRole('menu');
	await expect(menu.getByRole('menuitem', { name: 'Download' })).toBeEnabled();
	await expect(menu.getByRole('menuitem', { name: 'Open in Immich' })).toBeEnabled();
});

test('the card downloads its original, from its button and with Shift + D', async ({ page }) => {
	const id = photos[0].id;
	await page.goto(`/photo/${id}`);
	const button = page.getByRole('navigation').getByRole('button', { name: 'Download' });
	let saved = page.waitForEvent('download');
	await button.click();
	expect(new URL((await saved).url()).pathname).toBe(`/api/downloads/original/${id}`);

	await page.locator('body').click({ position: { x: 1, y: 1 } });
	saved = page.waitForEvent('download');
	await page.keyboard.press('Shift+D');
	expect(new URL((await saved).url()).pathname).toBe(`/api/downloads/original/${id}`);
});
