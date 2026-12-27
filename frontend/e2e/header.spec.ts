// SPDX-License-Identifier: AGPL-3.0-or-later
// The header at 1280 px (a common laptop): every page and the switches fit, in each language.
import { expect, test } from '@playwright/test';
import { fakeCore } from './fake-api.js';

test.use({ viewport: { width: 1280, height: 720 } });

for (const language of ['en', 'de', 'fr', 'it', 'ru'])
	test(`every page and the switches fit: ${language}`, async ({ page }) => {
		await fakeCore(page, []);
		await page.addInitScript((l) => localStorage.setItem('PARAGLIDE_LOCALE', l), language);
		await page
			.context()
			.addCookies([{ name: 'PARAGLIDE_LOCALE', value: language, url: 'http://127.0.0.1:4317' }]);
		await page.goto('/');
		await expect(page.locator('html')).toHaveAttribute('lang', language);
		const nav = page.locator('.st-header__nav');
		await expect(nav.locator('a')).toHaveCount(9);
		// The pages still being tried out are marked: the Day, Tracks, Checks.
		await expect(nav.locator('.st-navbeta')).toHaveCount(3);
		await expect(nav.locator('.st-navbeta').first()).toBeVisible();
		await expect(page.locator('.st-header .st-seg').first()).toBeVisible();
		await expect(page.locator('.account')).toBeVisible();
		const over = () => nav.evaluate((el) => el.scrollWidth - el.clientWidth);
		expect(await over()).toBeLessThanOrEqual(0);
		// The narrowest window with the switches still in the header.
		await page.setViewportSize({ width: 1249, height: 720 });
		await expect(page.locator('.account')).toBeVisible();
		expect(await over()).toBeLessThanOrEqual(0);
	});
