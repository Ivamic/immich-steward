// SPDX-License-Identifier: AGPL-3.0-or-later
// A 360 degree street-level panorama matched with the photo: shown as from the photo (a view cut
// where the photo looks, with the lines of the points), the whole panorama, or a sphere.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();
const photo = photos.find((p) => p.type === 'IMAGE' && !p.spherical && !p.live)!;
photo.location = { lat: 48.8584, lon: 2.2945 };

const pano = {
	source: 'mapillary',
	id: '1001',
	latitude: 48.8585,
	longitude: 2.2946,
	distance_m: 12,
	heading: 90,
	pano: true,
	taken_at: '2024-05-01T10:00:00Z',
	author: 'someone',
	license: 'CC BY-SA 4.0',
	license_url: null,
	page_url: 'https://www.mapillary.com/app/?pKey=1001'
};

// The points: around the middle of the photo, 40 degrees right of the middle of the panorama
// (x 0.61), and one far behind it that the view leaves out.
const lines = [
	...Array.from({ length: 30 }, (_, i) => [
		0.3 + i * 0.013,
		0.5,
		0.5 + (40 + (i - 15) * 0.8) / 360,
		0.5
	]),
	[0.5, 0.5, 0.02, 0.5]
];

const comparison = {
	status: 'done',
	error_code: null,
	workers: 1,
	results: [
		{
			key: 'mapillary:1001',
			similarity: 0.7,
			checked: true,
			matches: 200,
			inliers: 150,
			lines,
			view: 1,
			offset: 40,
			spread: 2,
			fov: 65
		}
	]
};

test('a matched panorama opens as from the photo, whole, or as a sphere', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, photos, { street: { images: [pano], comparison } });
	await page.goto(`/photo/${photo.id}`);
	await page.locator('[id="street-mapillary:1001"]').click();

	const ways = page.getByRole('radiogroup', { name: 'How to show the panorama' });
	const asPhoto = ways.getByRole('radio', { name: 'As from the photo' });
	await expect(asPhoto).toHaveAttribute('aria-checked', 'true');
	const dialog = page.getByRole('dialog');
	// The view is cut in the browser: a picture of its own, with the lines it shows.
	const cut = dialog.locator('img[src^="blob:"]');
	await expect(cut).toBeVisible();
	await expect(dialog.locator('svg g:not(.top) line.shown')).toHaveCount(30);
	const ratio = await cut.evaluate((img: HTMLImageElement) => img.naturalWidth / img.naturalHeight);
	expect(ratio).toBeCloseTo(2, 1);

	await ways.getByRole('radio', { name: 'Whole panorama' }).click();
	await expect(dialog.locator('img[src*="/api/street/image/"]')).toBeVisible();
	await expect(dialog.locator('svg g:not(.top) line.shown')).toHaveCount(31);

	await ways.getByRole('radio', { name: 'Look around' }).click();
	await expect(
		dialog.getByRole('img', { name: 'Street-level image near the point' }).last()
	).toBeVisible();
});

test('a panorama not matched yet shows whole, without the cut view', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, photos, {
		street: {
			images: [pano],
			comparison: { status: 'none', error_code: null, workers: 1, results: [] }
		}
	});
	await page.goto(`/photo/${photo.id}`);
	await page.locator('[id="street-mapillary:1001"]').click();
	const ways = page.getByRole('radiogroup', { name: 'How to show the panorama' });
	await expect(ways.getByRole('radio', { name: 'As from the photo' })).toHaveCount(0);
	await expect(ways.getByRole('radio', { name: 'Whole panorama' })).toHaveAttribute(
		'aria-checked',
		'true'
	);
});
