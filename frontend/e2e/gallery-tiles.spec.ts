// SPDX-License-Identifier: AGPL-3.0-or-later
// The tile of the gallery (D-299): the kind of media is told by its edge and by the mark of a Live
// Photo or a 360° photo (D-307), and the markers along the bottom stand above the strip of a video.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();

test.beforeEach(async ({ page }) => {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();
});

test('a video, a Live Photo, a panorama and a 360° photo are told apart', async ({ page }) => {
	const kinds = {
		video: photos.findIndex((p) => p.type === 'VIDEO'),
		live: photos.findIndex((p) => p.live),
		panorama: photos.findIndex((p) => !p.spherical && p.width / p.height >= 2),
		spherical: photos.findIndex((p) => p.spherical)
	};
	const label = {
		video: 'Video, 0:42',
		live: 'Live Photo',
		panorama: 'Panorama',
		spherical: '360° photo'
	};
	for (const [kind, index] of Object.entries(kinds) as [keyof typeof kinds, number][]) {
		const tile = page.locator(`[data-asset="${photos[index].id}"]`);
		await tile.scrollIntoViewIfNeeded();
		await expect(tile).toHaveAttribute('data-media', kind);
		await expect(tile.getByRole('img', { name: label[kind], exact: true })).toBeVisible();
	}
	// A Live Photo and a 360° photo are marked top right, as in Immich (D-307).
	for (const kind of ['live', 'spherical'] as const) {
		const tile = page.locator(`[data-asset="${photos[kinds[kind]].id}"]`);
		await tile.scrollIntoViewIfNeeded();
		const [outer, mark] = [
			await tile.boundingBox(),
			await tile.getByRole('img', { name: label[kind], exact: true }).boundingBox()
		];
		expect(mark!.y - outer!.y).toBeLessThan(16);
		expect(outer!.x + outer!.width - (mark!.x + mark!.width)).toBeLessThan(16);
	}
	const plain = photos.findIndex((p) => p.type === 'IMAGE' && !p.live && p.width / p.height < 2);
	const tile = page.locator(`[data-asset="${photos[plain].id}"]`);
	await expect(tile).toHaveAttribute('data-media', 'photo');
	await expect(tile.getByRole('img')).toHaveCount(1);
});

test('the strip of a video takes the bottom of the tile, the time on it', async ({ page }) => {
	const video = photos.find((p) => p.type === 'VIDEO')!;
	const tile = page.locator(`[data-asset="${video.id}"]`);
	await tile.scrollIntoViewIfNeeded();
	const strip = tile.getByRole('img', { name: 'Video, 0:42' });
	await expect(strip).toHaveText('0:42');
	const [outer, inner] = [await tile.boundingBox(), await strip.boundingBox()];
	expect(Math.round(inner!.y + inner!.height)).toBe(Math.round(outer!.y + outer!.height));
	expect(Math.round(inner!.width)).toBe(Math.round(outer!.width));
});
