// SPDX-License-Identifier: AGPL-3.0-or-later
// What is new in a version, before and after an update (D-339).
import { expect, test, type Page } from '@playwright/test';
import { fakeCore } from './fake-api.js';

const entry = (version: string, seen: boolean) => ({
	version,
	seen,
	items: {
		en: [`First point of ${version}`, '<b>Second</b> point, a little longer than the first'],
		de: [`Erster Punkt von ${version}`]
	}
});

const known = {
	enabled: true,
	current: '0.22.0',
	latest: '0.22.0',
	newer: false,
	url: 'https://github.com/Ivamic/immich-steward/releases/tag/v0.22.0',
	checked_at: '2024-06-01T10:00:00Z',
	error: null,
	news: [] as object[],
	installed_news: [entry('0.22.0', true), entry('0.21.0', true)]
};

async function serve(page: Page, change: Partial<typeof known>) {
	const state = { ...known, ...change, marked: 0 };
	await fakeCore(page);
	await page.route('**/api/updates**', (route) => {
		if (route.request().url().endsWith('/seen')) {
			state.marked++;
			state.installed_news = state.installed_news.map((n) => ({ ...n, seen: true }));
		}
		return route.fulfill({ json: state });
	});
	return state;
}

test('after an update the header offers what is new, once', async ({ page }) => {
	const state = await serve(page, {
		installed_news: [entry('0.22.0', false), entry('0.21.0', false), entry('0.20.9', true)]
	});
	await page.goto('/settings');
	const header = page.locator('header').first();
	const dialog = page.getByRole('dialog', { name: 'What is new' });
	const badge = header.getByRole('button', { name: 'What is new in 0.22.0' });
	await expect(badge).toBeVisible();
	await expect(dialog).toHaveCount(0); // never by itself

	await badge.click();
	await expect(dialog.getByRole('heading', { level: 3 })).toHaveText([
		'Version 0.22.0',
		'Version 0.21.0'
	]);
	// Shown as text, whatever it holds.
	await expect(dialog).toContainText('<b>Second</b> point');
	await expect(dialog.getByRole('link', { name: 'Details on GitHub' }).first()).toHaveAttribute(
		'href',
		'https://github.com/Ivamic/immich-steward/releases/tag/v0.22.0'
	);
	await expect(dialog.getByRole('link', { name: 'How to update' })).toHaveCount(0);
	await dialog.getByRole('button', { name: 'Close' }).last().click();
	await expect(dialog).toHaveCount(0);
	await expect(badge).toHaveCount(0);
	expect(state.marked).toBe(1);

	await page.reload();
	// Still there to read in Settings.
	await page.getByRole('button', { name: 'What is new in the installed version' }).click();
	await expect(dialog).toContainText('First point of 0.20.9');
	await expect(badge).toHaveCount(0);
});

test('a newer release tells what is new in it before the update', async ({ page }) => {
	await serve(page, { newer: true, latest: '0.23.0', news: [entry('0.23.0', false)] });
	await page.goto('/settings');
	await page
		.locator('header')
		.first()
		.getByRole('button', { name: 'Version 0.23.0 is out' })
		.click();
	const dialog = page.getByRole('dialog', { name: 'What is new' });
	await expect(dialog).toContainText('First point of 0.23.0');
	await expect(dialog.getByRole('link', { name: 'How to update' })).toBeVisible();
});

test('without the points the release is a link, as before', async ({ page }) => {
	await serve(page, { newer: true, latest: '0.23.0' });
	await page.goto('/settings');
	const link = page.locator('header').first().getByRole('link', { name: 'Version 0.23.0 is out' });
	await expect(link).toHaveAttribute('href', known.url);
});
