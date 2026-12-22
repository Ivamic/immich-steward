// SPDX-License-Identifier: AGPL-3.0-or-later
// What a page leaves in memory once it is gone: nothing that grows with each visit.
import { expect, test } from '@playwright/test';
import { fakeCore, library } from './fake-api.js';

// The recording of a trace keeps parts of the pages by itself.
test.use({ trace: 'off' });

test('the gallery leaves no tiles behind after it is closed', async ({ page }) => {
	await fakeCore(page, library());
	// Some thumbnails are still on their way when the gallery is left.
	let asked = 0;
	await page.route('**/thumbnail*', (route) => (asked++ % 5 ? route.fallback() : undefined));
	const cdp = await page.context().newCDPSession(page);
	const menu = page.locator('header nav');
	async function visits(count: number) {
		for (let i = 0; i < count; i++) {
			await menu.getByRole('link', { name: 'Gallery' }).click();
			await expect(page.locator('[data-asset]').first()).toBeVisible();
			await menu.getByRole('link', { name: 'Albums' }).click();
			await expect(page.locator('[data-asset]')).toHaveCount(0);
		}
		await page.waitForTimeout(500);
		for (let i = 0; i < 3; i++) await cdp.send('HeapProfiler.collectGarbage');
		return (await cdp.send('Memory.getDOMCounters')).nodes;
	}
	await page.goto('/albums');
	const before = await visits(3);
	const after = await visits(6);
	// One gallery is well over a thousand nodes.
	expect(after - before).toBeLessThan(800);
});
