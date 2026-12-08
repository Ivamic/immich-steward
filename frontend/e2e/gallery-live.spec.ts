// SPDX-License-Identifier: AGPL-3.0-or-later
// A Live Photo moves (D-311): once in the quick look of a long press, and from its button in the
// card; a still photo has neither.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();
const live = photos.find((p) => p.live && p.type === 'IMAGE' && !p.spherical)!;
const still = photos.find((p) => !p.live && p.type === 'IMAGE' && !p.spherical)!;

test.beforeEach(async ({ page }) => {
	await fakeCore(page, photos);
});

test('the quick look plays a Live Photo once', async ({ page }) => {
	await page.goto('/');
	const tile = page.locator(`[data-asset="${live.id}"]`);
	await tile.scrollIntoViewIfNeeded();
	const box = (await tile.boundingBox())!;
	const asked = page.waitForRequest((r) => r.url().endsWith(`/api/assets/${live.id}/video`));
	await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
	await page.mouse.down();
	await asked;
	const motion = page.getByRole('dialog').locator('video.motion');
	await expect(motion).toHaveAttribute('autoplay', '');
	await expect(motion).not.toHaveAttribute('loop');
	await page.mouse.up();
});

test('the card plays a Live Photo from its button', async ({ page }) => {
	await page.goto(`/photo/${live.id}`);
	const card = page.locator('figure.preview');
	const play = card.getByRole('button', { name: 'Play the Live Photo' });
	await expect(play).toBeVisible();
	const asked = page.waitForRequest((r) => r.url().endsWith(`/api/assets/${live.id}/video`));
	await play.click();
	await asked;

	await page.goto(`/photo/${still.id}`);
	await expect(page.locator('figure.preview img').first()).toBeVisible();
	await expect(page.getByRole('button', { name: 'Play the Live Photo' })).toHaveCount(0);
});
