// SPDX-License-Identifier: AGPL-3.0-or-later
// The title of the tab follows the page: after About, the gallery's title again.
import { expect, test } from '@playwright/test';
import { fakeCore } from './fake-api.js';

test('the title of the tab follows the page', async ({ page }) => {
	await fakeCore(page);
	await page.goto('/about');
	await expect(page).toHaveTitle(/^About/);
	await page.getByRole('link', { name: 'Gallery' }).first().click();
	await expect(page).toHaveTitle(/^Gallery · /);
});
