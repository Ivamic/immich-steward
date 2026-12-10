// SPDX-License-Identifier: AGPL-3.0-or-later
// The account's own photos near the point of the card (D-318): a tab beside the street-level
// images, compared point by point on a worker, the one showing the very place first.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();
const [photo, alike, other, next] = photos.filter(
	(p) => p.type === 'IMAGE' && !p.spherical && !p.live
);
photo.location = { lat: 48.8584, lon: 2.2945 };

const near = (id: string, file: string, distance: number, similarity: number) => ({
	asset_id: id,
	file_name: file,
	latitude: 48.8584 + distance / 111_000,
	longitude: 2.2945,
	distance_m: distance,
	similarity,
	local_taken_at: '2024-05-01T10:00:00',
	version: null,
	estimated: false,
	partner: null,
	details: null,
	masked: false,
	confirmed: false,
	recheck: false,
	alike: true,
	lines: []
});

const found = {
	status: 'none',
	error_code: null,
	workers: 1,
	radius_m: 250,
	total: 3,
	left: 1,
	photos: [near(other.id, 'other.jpg', 40, 0.6), near(alike.id, 'alike.jpg', 120, 0.4)]
};
const compared = {
	...found,
	status: 'done',
	left: 0,
	photos: [
		{ ...found.photos[0], details: 12, masked: null },
		{
			...found.photos[1],
			details: 180,
			masked: true,
			confirmed: true,
			lines: [[0.4, 0.5, 0.6, 0.5]]
		},
		// The next batch: not alike by the look, after the alike.
		{ ...near(next.id, 'next.jpg', 200, 0.04), alike: false }
	]
};

test('own photos near the point are compared and the same place comes first', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, photos, { nearby: { found, compared } });
	await page.goto(`/photo/${photo.id}`);

	await expect(page.getByRole('button', { name: 'Your photos nearby' })).toHaveAttribute(
		'aria-pressed',
		'true'
	);
	await expect(page.getByRole('button', { name: 'Street-level images' })).toHaveAttribute(
		'aria-pressed',
		'false'
	);
	await expect(page.getByText('3 photos within 250 m')).toBeVisible();
	await expect(page.getByText('1 more after these')).toBeVisible();
	const shots = page.locator('.st-strip-shot');
	await expect(shots.first()).toHaveAttribute('id', `nearby-own:${other.id}`);

	await page.getByRole('button', { name: 'Compare details' }).click();
	await expect(page.getByText('Compared: the same scene in 1, maybe in 0')).toBeVisible();
	await expect(shots.first()).toHaveAttribute('id', `nearby-own:${alike.id}`);
	await expect(shots.first()).toHaveClass(/sure/);
	await expect(shots).toHaveCount(3);
	await expect(page.locator('.st-strip-divider')).toHaveText('less alike');
	await expect(page.locator('.st-strip > li').nth(2)).toHaveClass('st-strip-divider');
	await expect(page.getByRole('button', { name: 'Compare 1 more' })).toBeEnabled();

	await shots.first().click();
	const dialog = page.getByRole('dialog');
	await expect(dialog.getByText('180 points of one scene in both')).toBeVisible();
	// Compared with masks: they are drawn over both, as for the similar photos.
	await expect(
		dialog.getByText('Points on people and animals (colored) were not counted.')
	).toBeVisible();
	await expect(dialog.locator(`img.mask[src="/api/assets/${alike.id}/mask.png"]`)).toHaveCount(1);
	await expect(dialog.locator(`img.mask[src="/api/assets/${photo.id}/mask.png"]`)).toHaveCount(1);
	// A pair compared without masks shows where the people are too, and says how it was compared.
	await page.keyboard.press('ArrowRight');
	await expect(
		dialog.getByText('Compared without masks: points on people may count.')
	).toBeVisible();
	await expect(dialog.locator(`img.mask[src="/api/assets/${other.id}/mask.png"]`)).toBeVisible();
	await page.keyboard.press('ArrowLeft');
	await expect(dialog.getByText('1 / 3')).toBeVisible();
	await dialog.getByRole('button', { name: 'Put the point here' }).click();
	await expect(dialog).toHaveCount(0);
});

test('switching to the street-level images turns the own photos off', async ({ page }) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, photos, { nearby: { found, compared } });
	await page.goto(`/photo/${photo.id}`);
	await expect(page.locator('.st-strip-shot')).toHaveCount(2);

	await page.getByRole('button', { name: 'Street-level images' }).click();
	await expect(page.getByRole('button', { name: 'Your photos nearby' })).toHaveAttribute(
		'aria-pressed',
		'false'
	);
	await expect(page.locator('[id^="nearby-"]')).toHaveCount(0);
});

test('a comparison of the photo queued in the background does not hold the button', async ({
	page
}) => {
	await page.setViewportSize({ width: 1400, height: 900 });
	await fakeCore(page, photos, {
		nearby: { found: { ...found, status: 'queued', workers: 0 }, compared }
	});
	await page.goto(`/photo/${photo.id}`);

	await expect(page.getByRole('button', { name: 'Compare details' })).toBeEnabled();
	await expect(page.getByText('Waiting for a worker')).toHaveCount(0);
});
