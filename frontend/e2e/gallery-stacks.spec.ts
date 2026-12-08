// SPDX-License-Identifier: AGPL-3.0-or-later
// Immich stacks (D-312): in View a stack is one tile with the count of its photos, as in Immich,
// or every photo of it; in Work every photo is there, marked. The card shows the photos of the
// stack and offers its own place to those without one.
import { expect, test, type Page } from '@playwright/test';
import { fakeCore, library, type FakePhoto } from './fake-api.js';

// The count and its word do not part: a no-break space between them.
const STACK_OF_TWO = 'Immich stack · 2 photos';

function stackOf(photos: FakePhoto[]) {
	const primary = photos.find((p) => p.primary)!;
	const other = photos.find((p) => p.stack === primary.stack && !p.primary)!;
	return { primary, other };
}

async function open(page: Page, photos: FakePhoto[]) {
	await fakeCore(page, photos);
	await page.goto('/');
	await expect(page.locator('[data-asset]').first()).toBeVisible();
}

test('Work shows every photo of a stack, each marked', async ({ page }) => {
	const photos = library();
	const { primary, other } = stackOf(photos);
	await open(page, photos);
	for (const p of [primary, other]) {
		const tile = page.locator(`[data-asset="${p.id}"]`);
		await tile.scrollIntoViewIfNeeded();
		await expect(tile.getByRole('img', { name: 'In an Immich stack' })).toBeVisible();
	}
	await expect(page.getByRole('checkbox', { name: 'Stack as one photo' })).toHaveCount(0);
});

test('View shows a stack as one photo with its count, or every photo', async ({ page }) => {
	const photos = library();
	const { primary, other } = stackOf(photos);
	await open(page, photos);
	await page.getByRole('radio', { name: 'View' }).click();

	const tile = page.locator(`[data-asset="${primary.id}"]`);
	await tile.scrollIntoViewIfNeeded();
	await expect(tile.getByRole('img', { name: 'Immich stack of 2 photos' })).toBeVisible();
	await expect(page.locator(`[data-asset="${other.id}"]`)).toHaveCount(0);

	// The check box under the filter of the stacks, on by default; off, a filter like any other.
	const panel = page.getByRole('complementary', { name: 'Filters' });
	const unfold = page.getByRole('button', { name: 'Unfold the filters' });
	if (await unfold.isVisible()) await unfold.click();
	const which = panel.getByRole('button', { name: 'Which photos' }).first();
	if ((await which.getAttribute('aria-expanded')) === 'false') await which.click();
	const one = panel.getByRole('checkbox', { name: 'Stack as one photo' });
	await expect(one).toBeChecked();
	await one.uncheck();
	await expect(page.locator(`[data-asset="${other.id}"]`)).toHaveCount(1);
	await expect(tile.getByRole('img', { name: 'In an Immich stack' })).toBeVisible();
	await expect(page).toHaveURL(/stacks=all/);
	const chip = page.getByRole('button', { name: 'Remove this filter: Immich stacks: every photo' });
	await expect(chip).toBeVisible();

	// The address keeps the choice; the chip takes it away.
	await page.reload();
	await expect(page.locator(`[data-asset="${other.id}"]`)).toHaveCount(1);
	await chip.click();
	await expect(page.locator(`[data-asset="${other.id}"]`)).toHaveCount(0);
	await expect(page).not.toHaveURL(/stacks=/);
});

test('the card shows the photos of its stack and opens them', async ({ page }) => {
	const photos = library();
	const { primary, other } = stackOf(photos);
	await fakeCore(page, photos);
	await page.goto(`/photo/${other.id}`);

	const stack = page.getByRole('region', { name: STACK_OF_TWO });
	await expect(stack.getByRole('link')).toHaveCount(2);
	await expect(stack.locator('a[aria-current="page"]')).toHaveAttribute(
		'href',
		new RegExp(other.id)
	);
	await stack.locator(`a[href*="${primary.id}"]`).click();
	await expect(page).toHaveURL(new RegExp(`/photo/${primary.id}`));
	await expect(stack.locator('a[aria-current="page"]')).toHaveAttribute(
		'href',
		new RegExp(primary.id)
	);
});

test('the card offers its place to the photos of the stack without one', async ({ page }) => {
	const photos = library();
	const { primary, other } = stackOf(photos);
	primary.location = { lat: 48.85, lon: 2.35 };
	await fakeCore(page, photos);
	await page.goto(`/photo/${primary.id}`);

	const save = page.getByRole('button', { name: 'Save this place for 1 more photos of the stack' });
	const sent = page.waitForRequest((r) => r.url().endsWith('/api/selection/location'));
	await save.click();
	const body = (await sent).postDataJSON();
	expect(body).toMatchObject({
		ids: [other.id],
		latitude: 48.85,
		longitude: 2.35,
		overwrite: false
	});
	await expect(page.getByRole('status').filter({ hasText: 'Saved for 1 photos' })).toBeVisible();
	await expect(save).toHaveCount(0);
	// Now both photos of the stack have a location, and their thumbnails say so.
	await expect(
		page.getByRole('region', { name: STACK_OF_TWO }).getByRole('img', {
			name: 'Has a location'
		})
	).toHaveCount(2);

	// A photo without a place has nothing to offer.
	await page.goto(`/photo/${other.id}`);
	await expect(page.getByRole('region', { name: STACK_OF_TWO })).toBeVisible();
	await page.goto(`/photo/${photos.find((p) => p.stack && !p.location && p !== other)!.id}`);
	await expect(page.getByRole('region', { name: /Immich stack/ })).toBeVisible();
	await expect(page.getByRole('button', { name: /Save this place/ })).toHaveCount(0);
});

test('in View the stack is shown, but its place is not offered: that is the work', async ({
	page
}) => {
	const photos = library();
	const { primary } = stackOf(photos);
	primary.location = { lat: 48.85, lon: 2.35 };
	await fakeCore(page, photos);
	await page.goto(`/photo/${primary.id}`);
	const save = page.getByRole('button', { name: /Save this place/ });
	await expect(save).toBeVisible();
	await page.getByRole('radio', { name: 'View' }).click();
	await expect(page.getByRole('region', { name: STACK_OF_TWO })).toBeVisible();
	await expect(save).toHaveCount(0);
});
