// SPDX-License-Identifier: AGPL-3.0-or-later
// A 360 degree photo (D-305): it turns slowly as a sphere in the quick look of a long press, and
// the card shows it as a sphere to look around in, or flat when so chosen (kept by the browser).
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

// A sphere is drawn by WebGL, in software in a headless browser: slow on a busy machine.
const READY = { timeout: 20_000 };

const photos = library();
const sphere = photos.find((p) => p.spherical && p.type === 'IMAGE')!;
const flat = photos.find((p) => !p.spherical && p.type === 'IMAGE' && !p.live)!;

test.beforeEach(async ({ page }) => {
	await fakeCore(page, photos);
});

test('the quick look of a 360 degree photo turns it as a sphere', async ({ page }) => {
	await page.goto('/');
	const tile = page.locator(`[data-asset="${sphere.id}"]`);
	await tile.scrollIntoViewIfNeeded();
	const box = (await tile.boundingBox())!;
	await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
	await page.mouse.down();
	const peek = page.getByRole('dialog');
	await expect(peek.locator('[data-sphere="ready"]')).toBeVisible(READY);
	await expect(peek.locator('.psv-container canvas')).toBeVisible();
	await page.mouse.up();
	await expect(peek).toBeHidden();

	// A flat photo stays as it was.
	const other = page.locator(`[data-asset="${flat.id}"]`);
	await other.scrollIntoViewIfNeeded();
	const second = (await other.boundingBox())!;
	await page.mouse.move(second.x + second.width / 2, second.y + second.height / 2);
	await page.mouse.down();
	await expect(page.getByRole('dialog').locator('img.large')).toBeAttached();
	await expect(page.locator('[data-sphere]')).toHaveCount(0);
	await page.mouse.up();
});

test('the card shows a 360 degree photo as a sphere, or flat when chosen', async ({ page }) => {
	await page.goto(`/photo/${sphere.id}`);
	const card = page.locator('figure.preview');
	await expect(card.locator('[data-sphere="ready"]')).toBeVisible(READY);

	await card.getByRole('button', { name: 'See it flat' }).click();
	await expect(card.locator('[data-sphere]')).toHaveCount(0);
	await expect(card.getByRole('button', { name: 'Enlarge', exact: true }).first()).toBeVisible();

	// Kept by the browser.
	await page.reload();
	await expect(card.getByRole('button', { name: 'See it as a 360° photo' })).toBeVisible();
	await expect(card.locator('[data-sphere]')).toHaveCount(0);
	await card.getByRole('button', { name: 'See it as a 360° photo' }).click();
	await expect(card.locator('[data-sphere="ready"]')).toBeVisible(READY);

	// The full screen is a sphere too.
	await page.keyboard.press('z');
	await expect(page.locator('dialog [data-sphere="ready"]')).toBeVisible(READY);
});
