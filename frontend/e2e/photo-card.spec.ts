// SPDX-License-Identifier: AGPL-3.0-or-later
// The photo card on a medium screen (800 to 1280 px): one side column with tabs, the photo on top
// of the place, above the coordinates, not hidden in the other tab.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

const photos = library();
const photo = photos.find((p) => p.type === 'IMAGE' && !p.spherical && !p.live)!;

test('on a medium screen the photo is above the coordinates', async ({ page }) => {
	await page.setViewportSize({ width: 1000, height: 800 });
	await fakeCore(page, photos);
	await page.goto(`/photo/${photo.id}`);
	const preview = page.locator('figure.preview');
	const coordinates = page.getByRole('textbox', { name: 'Coordinates' });
	await expect(preview).toHaveCount(1);
	await expect(preview).toBeVisible();
	await expect(coordinates).toBeVisible();
	const [above, below] = [await preview.boundingBox(), await coordinates.boundingBox()];
	expect(above!.y + above!.height).toBeLessThanOrEqual(below!.y);

	// The other tab has the details without the photo; on a wide screen it is back there.
	await page.getByRole('tab', { name: 'Details' }).click();
	await expect(preview).toBeHidden();
	await page.setViewportSize({ width: 1400, height: 800 });
	await expect(preview).toHaveCount(1);
	await expect(page.locator('aside.info figure.preview')).toBeVisible();
});
